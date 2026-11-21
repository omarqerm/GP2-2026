"""Liveness and readiness probes (unauthenticated)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request, Response

router = APIRouter(tags=["health"])
log = logging.getLogger(__name__)


@router.get("/healthz", summary="Liveness")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz", summary="Readiness (database, optional provider)")
async def readyz(request: Request, response: Response) -> dict[str, object]:
    checks: dict[str, str] = {}
    ok = True

    ping = getattr(request.app.state, "db_ping", None)
    if ping is None:
        checks["database"] = "not_configured"
    else:
        try:
            await ping()
            checks["database"] = "ok"
        except Exception as exc:
            ok = False
            checks["database"] = f"error: {type(exc).__name__}"
            log.warning("readiness: database check failed", extra={"error": str(exc)[:200]})

    provider_check = getattr(request.app.state, "provider_ping", None)
    if provider_check is not None:
        try:
            await provider_check()
            checks["provider"] = "ok"
        except Exception as exc:
            ok = False
            checks["provider"] = f"error: {type(exc).__name__}"

    if not ok:
        response.status_code = 503
    return {"status": "ok" if ok else "degraded", "checks": checks}
