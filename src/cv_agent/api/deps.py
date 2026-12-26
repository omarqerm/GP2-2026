"""Checks that run before a route: who is calling, and are they allowed to?"""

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


async def _check_session_token(request: Request, token: str) -> Principal:
    async with request.app.state.db.session() as session:
        principal = await Accounts(session).find_by_session_token(token)
        await session.commit()
    if principal is None:
        raise UnauthorizedError("Your session has expired; sign in again", code="session_expired")
    return principal


async def _check_personal_api_key(request: Request, key: str) -> Principal:
    async with request.app.state.db.session() as session:
        principal = await Accounts(session).find_by_api_key(key)
        await session.commit()
    if principal is None:
        raise UnauthorizedError("Invalid or revoked API key")
    return principal


def _check_server_api_key(settings: Settings, key: str) -> Principal:
    """Compares with the keys in API_KEYS (.env)."""
    if not settings.api_key_list:
        raise ServiceUnavailableError("API_KEYS is not configured", code="auth_not_configured")
    for server_key in settings.api_key_list:
        # Takes the same time for every wrong key, so the time gives no hints.
        if secrets.compare_digest(key.encode(), server_key.encode()):
            return static_principal()
    raise UnauthorizedError("Invalid API key")


async def require_auth(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
    header_key: Annotated[str | None, Security(_api_key_header)] = None,
    bearer: Annotated[HTTPAuthorizationCredentials | None, Security(_bearer)] = None,
) -> Principal:
    """Finds out who is calling. Every protected route runs this first."""
    token = header_key
    if not token and bearer:
        token = bearer.credentials
    if not token:
        raise UnauthorizedError("Sign in or send an API key (X-API-Key header)")

    if token.startswith(SESSION_PREFIX):
        principal = await _check_session_token(request, token)
    elif token.startswith(API_KEY_PREFIX):
        principal = await _check_personal_api_key(request, token)
    else:
        principal = _check_server_api_key(settings, token)

    request.state.principal = principal
    return principal


async def require_session(principal: Annotated[Principal, Depends(require_auth)]) -> Principal:
    """Account settings need a real sign-in, not an API key."""
    if principal.kind != "session":
        raise ForbiddenError("Sign in with your email and password to change this")
    return principal


def require_roles(*roles: Role) -> Callable[..., Coroutine[Any, Any, Principal]]:
    """Makes a check that lets in only these roles. Admins are always let in."""
    allowed = {*roles, Role.admin}

    async def check_role(principal: Annotated[Principal, Depends(require_auth)]) -> Principal:
        if principal.role not in allowed:
            raise ForbiddenError("Your account role cannot use this feature")
        return principal

    return check_role


# Short names for routes. A route with an `AdminDep` parameter, for example, runs the admin check
# before its own code.
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_db_session)]
PrincipalDep = Annotated[Principal, Depends(require_auth)]
SignedInDep = Annotated[Principal, Depends(require_session)]
AdminDep = Annotated[Principal, Depends(require_roles(Role.admin))]
HrDep = Annotated[Principal, Depends(require_roles(Role.hr_manager))]
IntegratorDep = Annotated[Principal, Depends(require_roles(Role.integrator))]
