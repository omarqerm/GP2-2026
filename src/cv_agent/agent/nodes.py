"""Graph steps only call the model and return state updates; the runner saves progress."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from langgraph.config import get_stream_writer
from langgraph.types import Send

from cv_agent.agent.cv_text import add_check_tips, cv_char_limit, cv_excerpt, is_academic
from cv_agent.agent.schemas import SECTION_DISCLAIMERS, SECTION_SCHEMAS, CandidateProfile
from cv_agent.agent.scoring import anchor, without_stray_letters, without_tools
from cv_agent.agent.state import AgentState, NodeError, NodeUsage
from cv_agent.config import SECTIONS
from cv_agent.errors import LLMCallError
from cv_agent.ingestion.normalize import main_language
from cv_agent.llm.prompts.base import language_note, system_prompt, user_prompt
from cv_agent.llm.prompts.sections import ACADEMIC_GUIDES, PROFILE_PROMPT, SECTION_PROMPTS
from cv_agent.llm.structured_call import CallResult, StructuredCaller, wrap_cv, wrap_job
from cv_agent.salary_reference import reference_block, sources_for

log = logging.getLogger(__name__)

# Fixed worker identity per section, in SECTIONS order. All section workers run as concurrent
# tasks in one LangGraph superstep.
WORKER_OF: dict[str, int] = {name: i + 1 for i, name in enumerate(SECTIONS)}
SECTION_WORKERS = len(SECTIONS)


def _announce(event: dict[str, Any]) -> None:
    """Publish a lifecycle marker on LangGraph's custom stream (a no-op outside streaming)."""
    try:
        get_stream_writer()({**event, "at": time.time()})
    except Exception:
        log.debug("stream writer unavailable", exc_info=True)


_FACT_KEYS = ("headline", "seniority", "total_years_experience", "primary_domain", "education")
_ROLE_KEYS = ("title", "company", "start", "end", "is_current")


def profile_facts(profile: dict[str, Any] | None) -> str:
    if not profile:
        return "{}"
    facts: dict[str, Any] = {k: profile.get(k) for k in _FACT_KEYS if profile.get(k)}
    roles = [
        {k: r.get(k) for k in _ROLE_KEYS if r.get(k) not in (None, "", False)}
        for r in profile.get("experience") or []
    ]
    if roles:
        facts["experience"] = roles
    skills = [sk.get("name") for sk in profile.get("skills") or [] if sk.get("name")]
    if skills:
        facts["skills"] = skills
    return json.dumps(facts, ensure_ascii=False, separators=(",", ":"))


JOB_DESCRIPTION_CHARS = 4_000


def job_block(section: str, state: AgentState) -> str | None:
    text = (state.get("job_description") or "").strip()
    if section != "ats_score" or not text:
        return None
    return wrap_job(text[:JOB_DESCRIPTION_CHARS])


def salary_block(section: str, state: AgentState) -> str | None:
    if section != "salary_estimate":
        return None
    return reference_block(state.get("profile"))


def academic_guide(section: str, state: AgentState) -> str | None:
    """A job description decides what counts, so the academic standards apply only without one."""
    if job_block(section, state) or not is_academic(state.get("profile")):
        return None
    return ACADEMIC_GUIDES.get(section)


def section_task(section: str, state: AgentState) -> str:
    task = SECTION_PROMPTS[section].task
    guide = academic_guide(section, state)
    return f"{task}\n\n{guide}" if guide else task


def _usage(node: str, res: CallResult[Any]) -> NodeUsage:
    return NodeUsage(
        node=node,
        input_tokens=res.usage.input_tokens,
        output_tokens=res.usage.output_tokens,
        total_tokens=res.usage.total_tokens,
        elapsed_ms=res.elapsed_ms,
        attempts=res.attempts,
    )


def _error(node: str, exc: LLMCallError) -> NodeError:
    return NodeError(node=node, code=exc.code, message=exc.message[:500])


class Nodes:
    def __init__(self, caller: StructuredCaller) -> None:
        self.caller = caller

    @staticmethod
    def _language_note(node: str, state: AgentState) -> str | None:
        return language_note(state["output_language"], main_language(state["cv_text"]), node)

    async def validate_input(self, state: AgentState) -> dict[str, Any]:
        text = (state.get("cv_text") or "").strip()
        if len(text) < 30:
            raise ValueError("CV text is empty or too short to analyse")
        language = state.get("output_language") or "en"
        if language == "auto":
            language = main_language(text)
        requested = [s for s in (state.get("requested_sections") or SECTIONS) if s in SECTIONS]
        if not requested:
            requested = list(SECTIONS)
        limit = cv_char_limit(self.caller.spec.context_tokens, state.get("cv_script"))
        excerpt = cv_excerpt(text, limit)
        return {
            "output_language": language,
            "requested_sections": requested,
            "cv_block": wrap_cv(excerpt),
            "errors": [],
            "usage": [],
        }

    async def extract_profile(self, state: AgentState) -> dict[str, Any]:
        node = "extract_profile"
        try:
            res = await self.caller.call(
                CandidateProfile,
                system=system_prompt(state["output_language"]),
                user=user_prompt(
                    role=PROFILE_PROMPT.role,
                    task=PROFILE_PROMPT.task,
                    profile_json=None,
                    cv_block=state["cv_block"],
                ),
                closing=self._language_note(node, state),
                node=node,
                on_start=lambda: _announce({"type": "profile_started"}),
            )
        except LLMCallError as exc:
            log.warning(
                "profile extraction failed", extra={"code": exc.code, "error": exc.message[:300]}
            )
            return {"profile": None, "errors": [_error(node, exc)]}
        return {
            "profile": without_stray_letters(res.value.model_dump(mode="json")),
            "usage": [_usage(node, res)],
        }

    def section_node(self, name: str) -> Callable[[AgentState], Awaitable[dict[str, Any]]]:
        schema = SECTION_SCHEMAS[name]
        prompt = SECTION_PROMPTS[name]

        worker = WORKER_OF[name]

        def _started() -> None:
            _announce({"type": "section_started", "section": name, "worker": worker})
            log.info("section worker started", extra={"section": name, "worker": worker})

        async def _node(state: AgentState) -> dict[str, Any]:
            try:
                res = await self.caller.call(
                    schema,
                    system=system_prompt(state["output_language"]),
                    user=user_prompt(
                        role=prompt.role,
                        task=section_task(name, state),
                        profile_json=profile_facts(state.get("profile")),
                        cv_block=state["cv_block"],
                        job_block=job_block(name, state),
                        reference_block=salary_block(name, state),
                    ),
                    closing=self._language_note(name, state),
                    node=name,
                    on_start=_started,
                )
            except LLMCallError as exc:
                log.warning("section failed", extra={"section": name, "code": exc.code})
                return {name: None, "errors": [_error(name, exc)]}
            payload = without_stray_letters(res.value.model_dump(mode="json"))
            if name == "ats_score":
                payload["mode"] = "job_match" if job_block(name, state) else "general"
            cv_text, profile = state.get("cv_text") or "", state.get("profile")
            if academic_guide(name, state):
                payload = without_tools(payload, cv_text)
            if name == "improvement_tips":
                payload["tips"] = add_check_tips(
                    payload["tips"], cv_text, profile, state["output_language"]
                )
            payload = anchor(name, payload, cv_text)
            disclaimer = SECTION_DISCLAIMERS[state["output_language"]].get(name)
            if disclaimer:
                payload["disclaimer"] = disclaimer
            if name == "salary_estimate":
                payload["sources"] = sources_for(state.get("profile"))
            return {name: payload, "usage": [_usage(name, res)]}

        _node.__name__ = name
        return _node

    async def aggregate(self, state: AgentState) -> dict[str, Any]:
        requested = state.get("requested_sections") or list(SECTIONS)
        done = [s for s in requested if state.get(s) is not None]
        if state.get("profile") is None:
            status = "failed"
        elif len(done) == len(requested):
            status = "completed"
        elif done:
            status = "partial"
        else:
            status = "failed"

        per_node: dict[str, Any] = {}
        totals = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        for u in state.get("usage") or []:
            entry: dict[str, Any] = dict(u)
            per_node[str(entry.pop("node"))] = entry
            for key in totals:
                totals[key] += int(entry.get(key) or 0)
        return {"status": status, "usage_summary": {"per_node": per_node, "totals": totals}}


def route_sections(state: AgentState) -> list[Send] | str:
    """After profile extraction: fan out to the requested sections, or straight to aggregate.
    Send keeps the requested order; plain node names would be started alphabetically."""
    if state.get("profile") is None:
        return "aggregate"
    return [Send(name, state) for name in state.get("requested_sections") or SECTIONS]
