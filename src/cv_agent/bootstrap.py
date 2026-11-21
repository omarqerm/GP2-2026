"""Startup and shutdown of long-lived resources (database, checkpointer, graph, jobs).

Filled in by later phases; Phase 1 only establishes the shape.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI

from cv_agent.config import Settings


@dataclass
class Resources:
    closers: list[Any] = field(default_factory=list)


async def startup(app: FastAPI, settings: Settings) -> Resources:
    return Resources()


async def shutdown(app: FastAPI, resources: Resources) -> None:
    for closer in reversed(resources.closers):
        await closer()
