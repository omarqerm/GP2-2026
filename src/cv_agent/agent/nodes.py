"""Graph node implementations. Nodes are pure: they call the LLM and return state updates;
persistence and progress events live in the runner."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from langgraph.config import get_stream_writer

from cv_agent.agent.schemas import SECTION_DISCLAIMERS, SECTION_SCHEMAS, CandidateProfile
from cv_agent.agent.state import AgentState, NodeError, NodeUsage
from cv_agent.config import SECTIONS
from cv_agent.errors import LLMCallError
from cv_agent.llm.prompts.base import system_prompt, user_prompt
from cv_agent.llm.prompts.sections import PROFILE_PROMPT, SECTION_PROMPTS
from cv_agent.llm.structured_call import CallResult, StructuredCaller, wrap_cv

log = logging.getLogger(__name__)

# Fixed worker identity per section: worker 1 always writes the professional summary, worker 8
# the cognitive style. The eight run as concurrent tasks in one LangGraph superstep.
WORKER_OF: dict[str, int] = {name: i + 1 for i, name in enumerate(SECTIONS)}
SECTION_WORKERS = len(SECTIONS)


def _announce(event: dict[str, Any]) -> None:
    """Publish a lifecycle marker on LangGraph's custom stream (a no-op outside streaming)."""
    try:
        get_stream_writer()({**event, "at": time.time()})
    except Exception:  # never let telemetry break a node
        log.debug("stream writer unavailable", exc_info=True)


PROMPT_CV_CHARS = 20_000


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

    # ------------------------------------------------------------------ validate_input
    async def validate_input(self, state: AgentState) -> dict[str, Any]:
        text = (state.get("cv_text") or "").strip()
        if len(text) < 30:
            raise ValueError("CV text is empty or too short to analyse")
        language = state.get("output_language") or "en"
        if language == "auto":
            language = "ar" if state.get("cv_script") == "arabic" else "en"
        requested = [s for s in (state.get("requested_sections") or SECTIONS) if s in SECTIONS]
        if not requested:
            requested = list(SECTIONS)
        excerpt = text[:PROMPT_CV_CHARS]
        return {
            "output_language": language,
            "requested_sections": requested,
            "cv_block": wrap_cv(excerpt),
            "errors": [],
            "usage": [],
        }

    # ------------------------------------------------------------------ extract_profile
    async def extract_profile(self, state: AgentState) -> dict[str, Any]:
        node = "extract_profile"
        _announce({"type": "profile_started"})
        try:
            res = await self.caller.call(
                CandidateProfile,
                system=system_prompt(PROFILE_PROMPT.role, state["output_language"]),
                user=user_prompt(
                    task=PROFILE_PROMPT.task, profile_json=None, cv_block=state["cv_block"]
                ),
                node=node,
            )
        except LLMCallError as exc:
            log.warning("profile extraction failed", extra={"code": exc.code})
            return {"profile": None, "errors": [_error(node, exc)]}
        return {"profile": res.value.model_dump(mode="json"), "usage": [_usage(node, res)]}

    # ------------------------------------------------------------------ sections
    def section_node(self, name: str) -> Callable[[AgentState], Awaitable[dict[str, Any]]]:
        schema = SECTION_SCHEMAS[name]
        prompt = SECTION_PROMPTS[name]
        disclaimer = SECTION_DISCLAIMERS.get(name)

        worker = WORKER_OF[name]

        async def _node(state: AgentState) -> dict[str, Any]:
            _announce({"type": "section_started", "section": name, "worker": worker})
            log.info("section worker started", extra={"section": name, "worker": worker})
            profile_json = json.dumps(state.get("profile") or {}, ensure_ascii=False)
            try:
                res = await self.caller.call(
                    schema,
                    system=system_prompt(prompt.role, state["output_language"]),
                    user=user_prompt(
                        task=prompt.task, profile_json=profile_json, cv_block=state["cv_block"]
                    ),
                    node=name,
                )
            except LLMCallError as exc:
                log.warning("section failed", extra={"section": name, "code": exc.code})
                return {name: None, "errors": [_error(name, exc)]}
            payload = res.value.model_dump(mode="json")
            if disclaimer:
                payload["disclaimer"] = disclaimer
            return {name: payload, "usage": [_usage(name, res)]}

        _node.__name__ = name
        return _node

    # ------------------------------------------------------------------ aggregate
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


def route_sections(state: AgentState) -> list[str]:
    """After profile extraction: fan out to the requested sections, or straight to aggregate."""
    if state.get("profile") is None:
        return ["aggregate"]
    return list(state.get("requested_sections") or SECTIONS)
