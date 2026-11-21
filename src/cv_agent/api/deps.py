"""FastAPI dependencies: settings, database session, and API-key authentication."""

from __future__ import annotations

import secrets
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from cv_agent.config import Settings
from cv_agent.errors import ServiceUnavailableError, UnauthorizedError

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False, scheme_name="ApiKey")
_bearer = HTTPBearer(auto_error=False, scheme_name="BearerApiKey")


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings  # type: ignore[no-any-return]


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.db.session() as session:
        yield session


async def require_api_key(
    settings: Annotated[Settings, Depends(get_app_settings)],
    header_key: Annotated[str | None, Security(_api_key_header)] = None,
    bearer: Annotated[HTTPAuthorizationCredentials | None, Security(_bearer)] = None,
) -> str:
    """Static-key auth. Swap this single function for JWT or per-user keys later."""
    configured = settings.api_key_list
    if not configured:
        raise ServiceUnavailableError("API_KEYS is not configured", code="auth_not_configured")
    presented = header_key or (bearer.credentials if bearer else None)
    if not presented:
        raise UnauthorizedError("Missing API key (X-API-Key header)")
    for key in configured:
        if secrets.compare_digest(presented.encode(), key.encode()):
            return "static"
    raise UnauthorizedError("Invalid API key")


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_db_session)]
AuthDep = Annotated[str, Depends(require_api_key)]
