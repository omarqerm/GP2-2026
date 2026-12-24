from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cv_agent.accounts import Accounts, Principal, verify_nothing, verify_password
from cv_agent.api.deps import PrincipalDep, SessionDep, SettingsDep, SignedInDep
from cv_agent.api.ratelimit import client_address, limiter, login_limit
from cv_agent.api.schemas.accounts import (
    BackupCodesOut,
    LoginIn,
    MeOut,
    PasswordChangeIn,
    PasswordConfirmIn,
    RegisterIn,
    TokenOut,
    TwoFactorCodeIn,
    TwoFactorSetupOut,
    UserOut,
)
from cv_agent.api.schemas.common import ERROR_RESPONSES
from cv_agent.config import Settings, default_sections_for, sections_for
from cv_agent.db.models import Role, User
from cv_agent.db.repositories import AnalysisRepository
from cv_agent.errors import (
    AccountLockedError,
    ConflictError,
    ForbiddenError,
    UnauthorizedError,
    ValidationFailedError,
)
from cv_agent.security import totp_uri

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


async def _check_password(
    session: AsyncSession, accounts: Accounts, user: User, password: str
) -> None:
    """Stop if the account is locked or the password is wrong. Wrong ones are counted."""
    if accounts.is_locked(user):
        raise AccountLockedError("Too many wrong attempts. Wait 15 minutes and try again")
    if not verify_password(password, user.password_hash):
        accounts.record_failure(user)
        await session.commit()
        raise UnauthorizedError("Wrong email or password", code="invalid_credentials")


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=TokenOut,
    summary="Create an account (job seeker, HR manager or integrator) and sign in",
)
@limiter.limit(login_limit, key_func=client_address)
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
@limiter.limit(login_limit, key_func=client_address)
async def login(
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    body: LoginIn,
) -> TokenOut:
    accounts = Accounts(session)
    user = await accounts.for_sign_in(body.email)
    if user is None:
        verify_nothing(body.password)
        raise UnauthorizedError("Wrong email or password", code="invalid_credentials")
    await _check_password(session, accounts, user, body.password)
    if not user.is_active:
        raise ForbiddenError("This account has been disabled", code="account_disabled")
    if user.two_factor_enabled:
        if not body.code:
            raise UnauthorizedError("Enter your two-factor code", code="two_factor_required")
        if not accounts.check_second_factor(user, body.code):
            accounts.record_failure(user)
            await session.commit()
            raise UnauthorizedError("Wrong two-factor code", code="invalid_two_factor_code")
    accounts.clear_failures(user)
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


# ---------- My account: password, two-factor and deleting the account ----------


async def _signed_in_user(accounts: Accounts, principal: Principal) -> User:
    user = await accounts.get_for_update(principal.user_id) if principal.user_id else None
    if user is None:
        raise UnauthorizedError("Sign in again")
    return user


async def _confirm_password(
    session: AsyncSession, accounts: Accounts, user: User, password: str
) -> None:
    """Same check as sign-in, but answers 403: the website treats 401 as "session ended"."""
    try:
        await _check_password(session, accounts, user, password)
    except UnauthorizedError as exc:
        raise ForbiddenError("Your current password is not correct", code="wrong_password") from exc


@router.post(
    "/password", status_code=status.HTTP_204_NO_CONTENT, summary="Change your own password"
)
async def change_password(
    session: SessionDep, principal: SignedInDep, body: PasswordChangeIn
) -> Response:
    accounts = Accounts(session)
    user = await _signed_in_user(accounts, principal)
    await _confirm_password(session, accounts, user, body.current_password)
    accounts.set_password(user, body.new_password)
    accounts.clear_failures(user)
    await accounts.revoke_all_sessions(user.id, keep=principal.session_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/2fa/setup", response_model=TwoFactorSetupOut, summary="Two-factor, step 1: get the QR code"
)
async def two_factor_setup(session: SessionDep, principal: SignedInDep) -> TwoFactorSetupOut:
    accounts = Accounts(session)
    user = await _signed_in_user(accounts, principal)
    if user.two_factor_enabled:
        raise ConflictError("Two-factor login is already on", code="two_factor_already_on")
    secret = accounts.start_two_factor(user)
    await session.commit()
    return TwoFactorSetupOut(secret=secret, uri=totp_uri(secret, user.email))


@router.post(
    "/2fa/enable",
    response_model=BackupCodesOut,
    summary="Two-factor, step 2: confirm a code from the phone to turn it on",
)
async def two_factor_enable(
    session: SessionDep, principal: SignedInDep, body: TwoFactorCodeIn
) -> BackupCodesOut:
    accounts = Accounts(session)
    user = await _signed_in_user(accounts, principal)
    if user.two_factor_enabled:
        raise ConflictError("Two-factor login is already on", code="two_factor_already_on")
    codes = accounts.enable_two_factor(user, body.code)
    if codes is None:
        raise ValidationFailedError(
            "That code is not right. Check the app and try the newest code",
            code="invalid_two_factor_code",
        )
    await session.commit()
    return BackupCodesOut(backup_codes=codes)


@router.post(
    "/2fa/disable",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Turn two-factor off (asks for the password again)",
)
async def two_factor_disable(
    session: SessionDep, principal: SignedInDep, body: PasswordConfirmIn
) -> Response:
    accounts = Accounts(session)
    user = await _signed_in_user(accounts, principal)
    await _confirm_password(session, accounts, user, body.password)
    accounts.disable_two_factor(user)
    accounts.clear_failures(user)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/delete-account",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete your account with all its CVs and reports (asks for the password again)",
)
async def delete_account(
    request: Request, session: SessionDep, principal: SignedInDep, body: PasswordConfirmIn
) -> Response:
    accounts = Accounts(session)
    user = await _signed_in_user(accounts, principal)
    await _confirm_password(session, accounts, user, body.password)
    if principal.is_admin and await accounts.count_admins() <= 1:
        raise ForbiddenError("Keep at least one active admin")
    analysis_ids = await AnalysisRepository(session).ids_of_user(user.id)
    for analysis_id in analysis_ids:
        await request.app.state.jobs.cancel(analysis_id)
    await accounts.delete_user(user.id)
    await session.commit()
    await request.app.state.delete_checkpoints([str(i) for i in analysis_ids])
    return Response(status_code=status.HTTP_204_NO_CONTENT)
