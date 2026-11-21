"""Aggregates the versioned API routers."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from cv_agent.api.deps import require_api_key
from cv_agent.api.routes import analyses, cvs, health, meta

api_v1 = APIRouter(prefix="/v1", dependencies=[Depends(require_api_key)])
api_v1.include_router(cvs.router)
api_v1.include_router(analyses.router)
api_v1.include_router(meta.router)

root_router = APIRouter()
root_router.include_router(health.router)
