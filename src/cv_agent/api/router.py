from __future__ import annotations

from fastapi import APIRouter, Depends

from cv_agent.api.deps import require_auth
from cv_agent.api.routes import (
    account_keys,
    admin,
    analyses,
    auth,
    cvs,
    exports,
    health,
    meta,
    problem_reports,
)

api_v1 = APIRouter(prefix="/v1", dependencies=[Depends(require_auth)])
api_v1.include_router(cvs.router)
api_v1.include_router(exports.router)
api_v1.include_router(analyses.router)
api_v1.include_router(meta.router)
api_v1.include_router(account_keys.router)
api_v1.include_router(admin.router)
api_v1.include_router(problem_reports.router)

root_router = APIRouter()
root_router.include_router(health.router)
root_router.include_router(auth.router)
