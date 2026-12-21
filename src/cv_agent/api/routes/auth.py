from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Request, Response, status
from sqlalchemy.exc import IntegrityError

from cv_agent.accounts import Accounts
from cv_agent.api.deps import PrincipalDep, SessionDep, SettingsDep
from cv_agent.api.ratelimit import limiter, login_limit
from cv_agent.api.schemas.accounts import LoginIn, MeOut, RegisterIn, TokenOut, UserOut
from cv_agent.api.schemas.common import ERROR_RESPONSES
from cv_agent.config import Settings, default_sections_for, sections_for
from cv_agent.db.models import Role, User
from cv_agent.errors import ConflictError, ForbiddenError, UnauthorizedError

router = APIRouter(prefix="/auth", tags=["auth"], responses=ERROR_RESPONSES)


def _lifetimes(settings: Settings, remember: bool) -> tuple[timedelta, timedelta]:
    if remember:
        days = timedelta(days=settings.session_remember_days)
        return days, days
    return (
        timedelta(minutes=settings.session_idle_minutes),
        timedelta(hours=settings.session_max_hours),
    )


async def _issue(accounts: Accounts, settings: Settings, user: User, remember: bool) -> TokenOut:
    idle, max_age = _lifetimes(settings, remember)
    token, _ = await accounts.open_session(user, idle_timeout=idle, max_age=max_age)
    return TokenOut(
        access_token=token,
        role=user.role,
        expires_in=int(idle.total_seconds()),
        user=UserOut.model_validate(user),
    )


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=TokenOut,
    summary="Create an account (job seeker, HR manager or integrator) and sign in",
)
@limiter.limit(login_limit)
async def register(
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    body: RegisterIn,
) -> TokenOut:
    accounts = Accounts(session)
    if await accounts.by_email(body.email) is not None:
        raise ConflictError("An account with this email already exists", code="email_taken")
    try:
        user = await accounts.create_user(
            email=body.email,
            password=body.password,
            first_name=body.first_name,
            last_name=body.last_name,
            role=Role(body.role),
            company_name=body.company_name,
        )
        out = await _issue(accounts, settings, user, body.remember)
        await session.commit()
    except IntegrityError as exc:
        raise ConflictError(
            "An account with this email already exists", code="email_taken"
        ) from exc
    return out


@router.post("/login", response_model=TokenOut, summary="Sign in with email and password")
@limiter.limit(login_limit)
async def login(
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    body: LoginIn,
) -> TokenOut:
    accounts = Accounts(session)
    user = await accounts.authenticate(body.email, body.password)
    if user is None:
        raise UnauthorizedError("Wrong email or password", code="invalid_credentials")
    if not user.is_active:
        raise ForbiddenError("This account has been disabled", code="account_disabled")
    out = await _issue(accounts, settings, user, body.remember)
    await session.commit()
    return out


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="End the current session")
async def logout(session: SessionDep, principal: PrincipalDep) -> Response:
    if principal.session_id is not None:
        await Accounts(session).revoke_session(principal.session_id)
        await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeOut, summary="Who is signed in")
async def me(session: SessionDep, principal: PrincipalDep) -> MeOut:
    user = await Accounts(session).get(principal.user_id) if principal.user_id else None
    return MeOut(
        user=UserOut.model_validate(user) if user else None,
        role=principal.role.value,
        auth=principal.kind,
        sections=list(sections_for(principal.role.value)),
        default_sections=list(default_sections_for(principal.role.value)),
    )
