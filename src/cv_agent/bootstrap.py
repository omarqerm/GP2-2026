"""Startup and shutdown of long-lived resources (database, checkpointer, graph, jobs)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI

from cv_agent.config import Settings
from cv_agent.db.engine import Database, create_engine

log = logging.getLogger(__name__)


@dataclass
class Resources:
    closers: list[Any] = field(default_factory=list)


async def startup(app: FastAPI, settings: Settings) -> Resources:
    res = Resources()

    db = Database(create_engine(settings))
    app.state.db = db
    app.state.db_ping = db.ping
    res.closers.append(db.dispose)
    log.info("database engine ready")

    return res


async def shutdown(app: FastAPI, resources: Resources) -> None:
    for closer in reversed(resources.closers):
        try:
            await closer()
        except Exception:
            log.exception("error during shutdown")
