"""Per-key rate limit on the analysis routes (RATE_LIMIT_ANALYSES, empty disables)."""

from __future__ import annotations

import hashlib

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

from cv_agent.errors import AppError
from cv_agent.logging import request_id_var

_DISABLED_LIMIT = "1000000/minute"
_LIMITS: dict[str, str] = {"analyses": _DISABLED_LIMIT, "login": _DISABLED_LIMIT}


def _client_key(request: Request) -> str:
    key = request.headers.get("x-api-key") or request.headers.get("authorization") or ""
    if key:
        return hashlib.sha256(key.encode()).hexdigest()[:16]
    return request.client.host if request.client else "anonymous"


def client_address(request: Request) -> str:
    """Key for sign-in limits. Headers are ignored here: the caller could change them each time."""
    return request.client.host if request.client else "anonymous"


def analyses_limit() -> str:
    """Limit provider; slowapi calls it with no arguments on every request."""
    return _LIMITS["analyses"]


def login_limit() -> str:
    return _LIMITS["login"]


limiter = Limiter(key_func=_client_key, headers_enabled=True)


def configure(rate_limit_analyses: str, rate_limit_login: str = "") -> None:
    value = rate_limit_analyses.strip()
    login = rate_limit_login.strip()
    _LIMITS["analyses"] = value or _DISABLED_LIMIT
    _LIMITS["login"] = login or _DISABLED_LIMIT
    limiter.enabled = bool(value or login)


async def rate_limit_handler(request: Request, exc: Exception) -> Response:
    detail = getattr(exc, "detail", "rate limit exceeded")
    err = AppError(
        f"Too many requests: {detail}",
        status_code=429,
        code="rate_limited",
        details={"limit": str(detail)},
    )
    response: Response = JSONResponse(status_code=429, content=err.envelope(request_id_var.get()))
    if isinstance(exc, RateLimitExceeded) and hasattr(request.state, "view_rate_limit"):
        response = limiter._inject_headers(response, request.state.view_rate_limit)
    return response
