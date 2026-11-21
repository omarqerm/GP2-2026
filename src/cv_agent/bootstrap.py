"""Startup and shutdown of long-lived resources (database, LLM caller, checkpointer, graph, jobs)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI

from cv_agent.agent.graph import build_graph
from cv_agent.config import Settings
from cv_agent.db.engine import Database, create_engine
from cv_agent.llm.factory import build_chat_model, provider_ping
from cv_agent.llm.structured_call import StructuredCaller

log = logging.getLogger(__name__)


@dataclass
class Resources:
    closers: list[Any] = field(default_factory=list)


async def startup(app: FastAPI, settings: Settings) -> Resources:
    res = Resources()

    # database
    db = Database(create_engine(settings))
    app.state.db = db
    app.state.db_ping = db.ping
    res.closers.append(db.dispose)

    # llm
    spec = build_chat_model(settings)  # fails fast on misconfiguration
    caller = StructuredCaller(
        spec,
        max_concurrency=settings.effective_llm_concurrency,
        timeout_s=settings.llm_timeout_s,
    )
    app.state.caller = caller
    if settings.ready_check_provider:

        async def _ping() -> None:
            await provider_ping(settings)

        app.state.provider_ping = _ping

    # checkpointer
    if settings.checkpointer == "postgres":
        from cv_agent.agent.checkpointer import make_saver, open_pool

        pool = await open_pool(settings)
        res.closers.append(pool.close)
        saver = make_saver(pool)
        if settings.app_env == "dev":
            await saver.setup()
    else:
        from langgraph.checkpoint.memory import InMemorySaver

        saver = InMemorySaver()

    async def delete_checkpoints(thread_ids: list[str]) -> None:
        for tid in thread_ids:
            await saver.adelete_thread(str(tid))

    app.state.saver = saver
    app.state.delete_checkpoints = delete_checkpoints

    # graph
    app.state.graph = build_graph(caller, checkpointer=saver)
    log.info(
        "resources ready",
        extra={"checkpointer": settings.checkpointer, "provider": spec.provider.value},
    )
    return res


async def shutdown(app: FastAPI, resources: Resources) -> None:
    for closer in reversed(resources.closers):
        try:
            await closer()
        except Exception:
            log.exception("error during shutdown")
