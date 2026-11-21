"""Run the agent on a local file without the HTTP layer or the database (`cv-agent analyze`)."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from cv_agent.agent.graph import build_graph, initial_state
from cv_agent.config import SECTIONS, get_settings
from cv_agent.ingestion import extractors, normalize
from cv_agent.llm.factory import build_chat_model
from cv_agent.llm.structured_call import StructuredCaller


async def analyze_file(
    path: Path,
    *,
    sections: list[str] | None = None,
    provider: str | None = None,
    output_language: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    data = await asyncio.to_thread(path.read_bytes)
    kind = extractors.sniff_kind(data, path.name, None)
    doc = await asyncio.to_thread(extractors.extract, data, kind)
    text, _ = normalize.truncate(normalize.normalize_text(doc.text), settings.max_cv_chars)

    spec = build_chat_model(settings, provider=provider)
    caller = StructuredCaller(
        spec,
        max_concurrency=settings.effective_llm_concurrency,
        timeout_s=settings.llm_timeout_s,
    )
    graph = build_graph(caller, checkpointer=InMemorySaver())
    state = initial_state(
        analysis_id=str(uuid.uuid4()),
        cv_id="local",
        cv_text=text,
        cv_script=normalize.detect_script(text),
        output_language=output_language or settings.output_language,
        requested_sections=sections or list(SECTIONS),
    )
    final = await graph.ainvoke(state, config={"configurable": {"thread_id": state["analysis_id"]}})
    return {
        "provider": spec.provider.value,
        "model": spec.model_name,
        "status": final.get("status"),
        "output_language": final.get("output_language"),
        "profile": final.get("profile"),
        "sections": {s: final.get(s) for s in (sections or SECTIONS)},
        "errors": final.get("errors") or [],
        "usage": final.get("usage_summary") or {},
    }
