from __future__ import annotations

import secrets
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from cv_agent.accounts import (
    API_KEY_PREFIX,
    SESSION_PREFIX,
    Accounts,
    Principal,
    static_principal,
)
from cv_agent.config import Settings
from cv_agent.db.models import Role
from cv_agent.errors import ForbiddenError, ServiceUnavailableError, UnauthorizedError

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False, scheme_name="ApiKey")
_bearer = HTTPBearer(auto_error=False, scheme_name="BearerToken")


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.db.session() as session:
        yield session


def _presented(header_key: str | None, bearer: HTTPAuthorizationCredentials | None) -> str | None:
    return header_key or (bearer.credentials if bearer else None)


async def require_auth(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
    header_key: Annotated[str | None, Security(_api_key_header)] = None,
    bearer: Annotated[HTTPAuthorizationCredentials | None, Security(_bearer)] = None,
) -> Principal:
    presented = _presented(header_key, bearer)
    if not presented:
        raise UnauthorizedError("Sign in or send an API key (X-API-Key header)")

    if presented.startswith((SESSION_PREFIX, API_KEY_PREFIX)):
        async with request.app.state.db.session() as session:
            accounts = Accounts(session)
            if presented.startswith(SESSION_PREFIX):
                principal = await accounts.resolve_session(presented)
                message = "Your session has expired; sign in again"
                code = "session_expired"
            else:
                principal = await accounts.resolve_api_key(presented)
                message = "Invalid or revoked API key"
                code = "unauthorized"
            await session.commit()
        if principal is None:
            raise UnauthorizedError(message, code=code)
        request.state.principal = principal
        return principal

    configured = settings.api_key_list
    if not configured:
        raise ServiceUnavailableError("API_KEYS is not configured", code="auth_not_configured")
    for key in configured:
        if secrets.compare_digest(presented.encode(), key.encode()):
            principal = static_principal()
            request.state.principal = principal
            return principal
    raise UnauthorizedError("Invalid API key")


async def require_session(principal: Annotated[Principal, Depends(require_auth)]) -> Principal:
    """Password and two-factor settings need a real sign-in; an API key is not enough."""
    if principal.kind != "session":
        raise ForbiddenError("Sign in with your email and password to change this")
    return principal


def require_roles(*roles: Role) -> Callable[..., Coroutine[Any, Any, Principal]]:
    allowed = set(roles) | {Role.admin}

    async def _check(principal: Annotated[Principal, Depends(require_auth)]) -> Principal:
        if principal.role not in allowed:
            raise ForbiddenError("Your account role cannot use this feature")
        return principal

    return _check


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_db_session)]
PrincipalDep = Annotated[Principal, Depends(require_auth)]
SignedInDep = Annotated[Principal, Depends(require_session)]
AdminDep = Annotated[Principal, Depends(require_roles(Role.admin))]
HrDep = Annotated[Principal, Depends(require_roles(Role.hr_manager))]
IntegratorDep = Annotated[Principal, Depends(require_roles(Role.integrator))]
