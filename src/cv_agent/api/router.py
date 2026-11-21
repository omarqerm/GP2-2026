"""Aggregates the versioned API routers."""

from __future__ import annotations

from fastapi import APIRouter

from cv_agent.api.routes import health

api_v1 = APIRouter(prefix="/v1")

root_router = APIRouter()
root_router.include_router(health.router)
