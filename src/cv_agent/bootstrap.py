"""Startup and shutdown of long-lived resources: database, LLM callers and graphs (per
provider/model), checkpointer, background job manager, and crash recovery."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI

from cv_agent.agent.graph import build_graph
from cv_agent.agent.runner import AnalysisRunner
from cv_agent.config import Provider, Settings
from cv_agent.db.engine import Database, create_engine
from cv_agent.jobs.manager import JobManager
from cv_agent.llm.factory import ModelSpec, build_chat_model, provider_ping
from cv_agent.llm.structured_call import StructuredCaller

log = logging.getLogger(__name__)


@dataclass
class Resources:
    closers: list[Any] = field(default_factory=list)


class GraphRegistry:
    """Compiled graphs keyed by (provider, model), sharing one checkpointer. Built lazily so a
    request can pick a different provider or model without a restart."""

    def __init__(self, settings: Settings, saver: Any) -> None:
        self.settings = settings
        self.saver = saver
        self._specs: dict[tuple[str, str | None], ModelSpec] = {}
        self._graphs: dict[tuple[str, str | None], Any] = {}

    def _key(self, provider: str | None, model: str | None) -> tuple[str, str | None]:
        prov = Provider(provider) if provider else self.settings.llm_provider
        return prov.value, model or None

    def spec_for(self, provider: str | None = None, model: str | None = None) -> ModelSpec:
        key = self._key(provider, model)
        if key not in self._specs:
            self._specs[key] = build_chat_model(self.settings, provider=key[0], model=key[1])
        return self._specs[key]

    def model_name_for(self, provider: str | None = None, model: str | None = None) -> str:
        return self.spec_for(provider, model).model_name

    def graph_for(self, provider: str | None = None, model: str | None = None) -> Any:
        key = self._key(provider, model)
        if key not in self._graphs:
            spec = self.spec_for(provider, model)
            concurrency = (
                self.settings.llm_max_concurrency
                or {
                    Provider.anthropic: 8,
                    Provider.ollama: 2,
                    Provider.fake: 16,
                }[spec.provider]
            )
            caller = StructuredCaller(
                spec, max_concurrency=concurrency, timeout_s=self.settings.llm_timeout_s
            )
            self._graphs[key] = build_graph(caller, checkpointer=self.saver)
            log.info("graph compiled", extra={"provider": key[0], "model": spec.model_name})
        return self._graphs[key]


async def startup(app: FastAPI, settings: Settings) -> Resources:
    res = Resources()

    # database
    db = Database(create_engine(settings))
    app.state.db = db
    app.state.db_ping = db.ping
    res.closers.append(db.dispose)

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

    # graphs (default one built eagerly so misconfiguration fails at startup)
    registry = GraphRegistry(settings, saver)
    app.state.graphs = registry
    app.state.graph_for = registry.graph_for
    app.state.model_name_for = registry.model_name_for
    app.state.graph = registry.graph_for()

    # jobs
    jobs = JobManager(grace_s=settings.job_shutdown_grace_s, max_attempts=settings.job_max_attempts)
    runner = AnalysisRunner(
        db=db,
        graph_for=registry.graph_for,
        settings=settings,
        on_event=jobs.publish,
        delete_checkpoints=delete_checkpoints,
    )
    jobs.run_fn = runner.run
    app.state.jobs = jobs
    app.state.runner = runner
    res.closers.append(jobs.shutdown)  # registered last so it runs first on shutdown

    recovered = await jobs.recover(db)
    log.info(
        "resources ready",
        extra={
            "checkpointer": settings.checkpointer,
            "provider": settings.llm_provider.value,
            "model": settings.active_model,
            **recovered,
        },
    )
    return res


async def shutdown(app: FastAPI, resources: Resources) -> None:
    for closer in reversed(resources.closers):
        try:
            await closer()
        except Exception:
            log.exception("error during shutdown")
