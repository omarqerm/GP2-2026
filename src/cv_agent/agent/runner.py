"""Runs one analysis through the graph. The only place that writes progress during a run."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from cv_agent import PIPELINE_VERSION
from cv_agent.agent.graph import initial_state
from cv_agent.config import SECTIONS, Settings
from cv_agent.db.engine import Database
from cv_agent.db.models import AnalysisStatus
from cv_agent.db.repositories import AnalysisRepository, CvRepository
from cv_agent.llm.prompts.base import PROMPT_VERSION
from cv_agent.logging import analysis_id_var

log = logging.getLogger(__name__)

EventHandler = Callable[["ProgressEvent"], Awaitable[None]]
CheckpointCleaner = Callable[[list[str]], Awaitable[None]]
GraphResolver = Callable[[str | None, str | None], Any]

STREAMING_NODES = (*SECTIONS, "extract_profile")
STREAM_FLUSH_CHARS = 48  # coalesce LLM tokens into deltas of at least this size ...
STREAM_FLUSH_S = 0.12  # ... or this often, whichever comes first


@dataclass
class _NodeStream:
    """Accumulated LLM output for one node during a run (one JSON document per LLM call)."""

    attempt: int = 1
    text: str = ""
    pending: str = ""
    last_flush: float = 0.0


@dataclass
class ProgressEvent:
    analysis_id: str
    # started | profile_started | profile_delta | profile_ready | section_started | section_delta
    # | section_completed | section_failed | completed | partial | failed
    type: str
    section: str | None = None
    data: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"analysis_id": self.analysis_id, "type": self.type}
        if self.section:
            out["section"] = self.section
        if self.data:
            out["data"] = self.data
        return out


class AnalysisRunner:
    def __init__(
        self,
        *,
        db: Database,
        graph_for: GraphResolver,
        settings: Settings,
        on_event: EventHandler | None = None,
        delete_checkpoints: CheckpointCleaner | None = None,
    ) -> None:
        self.db = db
        self.graph_for = graph_for
        self.settings = settings
        self.on_event = on_event
        self.delete_checkpoints = delete_checkpoints
        self._profile_errors: dict[str, str] = {}

    async def _emit(self, event: ProgressEvent) -> None:
        if self.on_event is None:
            return
        try:
            await self.on_event(event)
        except Exception:
            log.exception("event handler failed")

    async def run(self, analysis_id: uuid.UUID, *, resume: bool = False) -> AnalysisStatus:
        aid = str(analysis_id)
        token = analysis_id_var.set(aid)
        started = time.perf_counter()
        try:
            return await self._run(analysis_id, aid, started, resume)
        finally:
            analysis_id_var.reset(token)

    async def _run(
        self, analysis_id: uuid.UUID, aid: str, started: float, resume: bool
    ) -> AnalysisStatus:
        async with self.db.session() as s:
            analysis = await AnalysisRepository(s).get(analysis_id)
            if analysis is None:
                raise LookupError(f"analysis {aid} not found")
            cv = await CvRepository(s).get(analysis.cv_id)
            if cv is None:
                await AnalysisRepository(s).finish(
                    analysis_id, status=AnalysisStatus.failed, error="CV was deleted"
                )
                return AnalysisStatus.failed
            await AnalysisRepository(s).mark_running(analysis_id)
            provider, model_name = analysis.provider, analysis.model
            requested = list(analysis.requested_sections or SECTIONS)
            fresh_state = initial_state(
                analysis_id=aid,
                cv_id=str(cv.id),
                cv_text=cv.raw_text,
                cv_script=cv.detected_script,
                output_language=analysis.output_language,
                requested_sections=requested,
                job_description=analysis.job_description,
            )

        config: dict[str, Any] = {
            "configurable": {"thread_id": aid},
            "run_id": analysis_id,
            "metadata": {
                "analysis_id": aid,
                "cv_id": str(cv.id),
                "pipeline_version": PIPELINE_VERSION,
                "prompt_version": PROMPT_VERSION,
            },
            "recursion_limit": 50,
        }

        final_status = AnalysisStatus.failed
        usage_summary: dict[str, Any] = {}
        error_text: str | None = None
        try:
            graph = self.graph_for(provider, model_name)
            graph_input: Any = fresh_state
            if resume:
                try:
                    snapshot = await graph.aget_state(config)
                    if snapshot.next:
                        graph_input = None
                        log.info("resuming from checkpoint", extra={"next": list(snapshot.next)})
                except Exception:
                    log.exception("could not read checkpoint; starting fresh")
            await self._emit(ProgressEvent(aid, "started", data={"resumed": graph_input is None}))

            streams: dict[str, _NodeStream] = {}
            async for mode, chunk in graph.astream(
                graph_input, config=config, stream_mode=["updates", "messages", "custom"]
            ):
                if mode == "messages":
                    await self._handle_token(aid, chunk, streams)
                    continue
                if mode == "custom":
                    await self._handle_marker(aid, chunk)
                    continue
                for node_name, update in (chunk or {}).items():
                    await self._flush_stream(aid, node_name, streams)
                    await self._handle_update(analysis_id, aid, node_name, update or {})
                    if node_name == "aggregate":
                        final_status = AnalysisStatus(update.get("status", "failed"))
                        usage_summary = update.get("usage_summary") or {}
        except asyncio.CancelledError:
            log.warning("analysis cancelled; leaving status=running for recovery")
            raise
        except Exception as exc:
            log.exception("analysis run crashed")
            error_text = f"{type(exc).__name__}: {str(exc)[:500]}"
            final_status = AnalysisStatus.failed

        profile_error = self._profile_errors.pop(aid, None)
        if final_status is AnalysisStatus.failed and error_text is None:
            error_text = await self._collect_errors(analysis_id, profile_error)

        duration_ms = int((time.perf_counter() - started) * 1000)
        async with self.db.session() as s:
            await AnalysisRepository(s).finish(
                analysis_id,
                status=final_status,
                token_usage=usage_summary,
                duration_ms=duration_ms,
                error=error_text,
            )
        await self._emit(
            ProgressEvent(
                aid,
                final_status.value,
                data={"duration_ms": duration_ms, "tokens": usage_summary.get("totals", {})},
            )
        )

        keep_failed = final_status is AnalysisStatus.failed
        if (
            self.delete_checkpoints is not None
            and self.settings.checkpoint_retention == "on_completion"
            and not keep_failed
        ):
            try:
                await self.delete_checkpoints([aid])
            except Exception:
                log.exception("checkpoint cleanup failed")
        log.info("analysis finished", extra={"status": final_status.value, "ms": duration_ms})
        return final_status

    async def _handle_marker(self, aid: str, chunk: Any) -> None:
        """Lifecycle markers written by nodes: profile_started, section_started (with worker)."""
        if not isinstance(chunk, dict) or chunk.get("type") not in (
            "profile_started",
            "section_started",
        ):
            return
        data = {k: v for k, v in chunk.items() if k in ("worker", "at")}
        await self._emit(ProgressEvent(aid, chunk["type"], section=chunk.get("section"), data=data))

    async def _handle_token(self, aid: str, chunk: Any, streams: dict[str, _NodeStream]) -> None:
        """Forward LLM tokens from `stream_mode="messages"` as coalesced text deltas."""
        try:
            message, meta = chunk
        except (TypeError, ValueError):
            return
        node = (meta or {}).get("langgraph_node")
        if node not in STREAMING_NODES:
            return
        text = _chunk_text(message)
        if not text:
            return
        st = streams.setdefault(node, _NodeStream())
        attempt = int((meta or {}).get("llm_attempt") or 1)
        reset = False
        if attempt != st.attempt:  # a repair round: the model starts a new document
            st.attempt, st.text, st.pending, reset = attempt, "", "", True
        st.text += text
        st.pending += text
        now = time.monotonic()
        if reset or len(st.pending) >= STREAM_FLUSH_CHARS or now - st.last_flush >= STREAM_FLUSH_S:
            await self._flush_stream(aid, node, streams, reset=reset)

    async def _flush_stream(
        self, aid: str, node: str, streams: dict[str, _NodeStream], *, reset: bool = False
    ) -> None:
        st = streams.get(node)
        if st is None or not st.pending:
            return
        delta, st.pending = st.pending, ""
        st.last_flush = time.monotonic()
        is_profile = node == "extract_profile"
        await self._emit(
            ProgressEvent(
                aid,
                "profile_delta" if is_profile else "section_delta",
                section=None if is_profile else node,
                data={"delta": delta, "chars": len(st.text), "reset": reset},
            )
        )

    async def _handle_update(
        self, analysis_id: uuid.UUID, aid: str, node_name: str, update: dict[str, Any]
    ) -> None:
        if node_name == "extract_profile":
            profile = update.get("profile")
            if profile is not None:
                async with self.db.session() as s:
                    await AnalysisRepository(s).set_profile(analysis_id, profile)
                await self._emit(ProgressEvent(aid, "profile_ready"))
            else:
                errors = update.get("errors") or []
                if errors:
                    self._profile_errors[aid] = f"{errors[-1]['code']}: {errors[-1]['message']}"
            return
        if node_name in SECTIONS:
            payload = update.get(node_name)
            if payload is not None:
                async with self.db.session() as s:
                    await AnalysisRepository(s).add_section(analysis_id, node_name, payload)
                await self._emit(
                    ProgressEvent(
                        aid, "section_completed", section=node_name, data={"payload": payload}
                    )
                )
            else:
                errors = update.get("errors") or []
                message = errors[-1]["message"] if errors else "unknown error"
                code = errors[-1]["code"] if errors else "unknown"
                async with self.db.session() as s:
                    await AnalysisRepository(s).add_section_failure(
                        analysis_id, node_name, f"{code}: {message}"
                    )
                await self._emit(
                    ProgressEvent(aid, "section_failed", section=node_name, data={"code": code})
                )

    async def _collect_errors(
        self, analysis_id: uuid.UUID, profile_error: str | None = None
    ) -> str | None:
        async with self.db.session() as s:
            row = await AnalysisRepository(s).get(analysis_id)
        if row is None:
            return None
        if row.profile is None:
            return f"reading the CV failed: {profile_error or 'unknown error'}"
        return "all requested sections failed" if row.sections_failed else None


def _chunk_text(message: Any) -> str:
    """Text carried by one streamed message chunk, whatever the provider's content shape."""
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for block in content or ():
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict):
            if block.get("type") == "text":
                parts.append(str(block.get("text") or ""))
            elif "partial_json" in block:
                parts.append(str(block.get("partial_json") or ""))
    if not parts:
        for tc in getattr(message, "tool_call_chunks", None) or ():
            parts.append(str(tc.get("args") or ""))
    return "".join(parts)
