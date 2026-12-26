from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status

from cv_agent.accounts import Accounts, Principal
from cv_agent.api.deps import IntegratorDep, SessionDep
from cv_agent.api.schemas.accounts import ApiKeyCreated, ApiKeyIn, ApiKeyOut
from cv_agent.api.schemas.common import ERROR_RESPONSES
from cv_agent.errors import ForbiddenError, NotFoundError

router = APIRouter(prefix="/me/api-keys", tags=["api keys"], responses=ERROR_RESPONSES)
MAX_KEYS = 10


def _owner_id(principal: Principal) -> uuid.UUID:
    if principal.user_id is None:  # the server's own key from .env
        raise ForbiddenError("API keys belong to a user account; sign in to manage them")
    return principal.user_id


@router.get("", response_model=list[ApiKeyOut], summary="List your API keys")
async def list_keys(session: SessionDep, principal: IntegratorDep) -> list[ApiKeyOut]:
    rows = await Accounts(session).list_api_keys(_owner_id(principal))
    return [ApiKeyOut.model_validate(r) for r in rows]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiKeyCreated,
    summary="Create an API key (the key is shown once)",
)
async def create_key(
    session: SessionDep, principal: IntegratorDep, body: ApiKeyIn
) -> ApiKeyCreated:
    accounts = Accounts(session)
    user_id = _owner_id(principal)
    if len(await accounts.list_api_keys(user_id)) >= MAX_KEYS:
        raise ForbiddenError(f"At most {MAX_KEYS} active keys; revoke one first")
    user = await accounts.get(user_id)
    if user is None:
        raise NotFoundError("User not found")
    key, row = await accounts.create_api_key(user, body.name)
    await session.commit()
    return ApiKeyCreated(**ApiKeyOut.model_validate(row).model_dump(), key=key)


@router.delete(
    "/{key_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke one of your API keys"
)
async def revoke_key(session: SessionDep, principal: IntegratorDep, key_id: uuid.UUID) -> Response:
    if not await Accounts(session).revoke_api_key(_owner_id(principal), key_id):
        raise NotFoundError("API key not found")
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
