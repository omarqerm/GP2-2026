"""Everything the database does for accounts: users, sign-in, two-factor, sessions, API keys."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from cv_agent.db.models import ApiKey, Role, User, UserSession
from cv_agent.security import (
    check_password_rules,
    clean_code,
    hash_backup_code,
    hash_password,
    hash_token,
    match_totp,
    new_backup_codes,
    new_token,
    new_totp_secret,
)

# The start of a token shows what kind it is.
SESSION_PREFIX = "sess_"
API_KEY_PREFIX = "cvk_"

MAX_FAILED_LOGINS = 5
LOCK_TIME = timedelta(minutes=15)

# "Last used" times are saved at most this often, to avoid a database write on every request.
SAVE_LAST_USED_EVERY = timedelta(seconds=30)


@dataclass(frozen=True)
class Principal:
    """Who is making the current request, and what role they have."""

    role: Role
    kind: str  # how they proved it: "session", "api_key" or "static_key"
    user_id: uuid.UUID | None = None  # None for the server's own key
    email: str | None = None
    session_id: uuid.UUID | None = None

    @property
    def is_admin(self) -> bool:
        return self.role == Role.admin

    @property
    def owner_filter(self) -> uuid.UUID | None:
        """Whose CVs and reports they may see. None means everyone's, for admins only."""
        if self.is_admin:
            return None
        return self.user_id


def static_principal() -> Principal:
    """For the keys in API_KEYS (.env). They belong to the server's owner, so they are admin."""
    return Principal(role=Role.admin, kind="static_key")


def now() -> datetime:
    return datetime.now(UTC)


def clean_email(email: str) -> str:
    return email.strip().lower()


class Accounts:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session  # the database connection, not a signed-in session

    # Finding and changing users

    async def by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == clean_email(email))
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    # The next two also lock the user's row until the request is done. Two sign-in attempts at
    # the same moment then wait for each other, and both are counted.

    async def by_email_for_update(self, email: str) -> User | None:
        stmt = select(User).where(User.email == clean_email(email)).with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_for_update(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id, with_for_update=True)

    async def create_user(
        self,
        *,
        email: str,
        password: str,
        first_name: str,
        last_name: str,
        role: Role,
        company_name: str | None = None,
    ) -> User:
        user = User(
            email=clean_email(email),
            password_hash=hash_password(check_password_rules(password)),
            first_name=first_name.strip(),
            last_name=last_name.strip(),
            role=role.value,
            company_name=(company_name or "").strip() or None,
            is_active=True,
        )
        self.session.add(user)
        await self.session.flush()
        return user

    def set_password(self, user: User, password: str) -> None:
        user.password_hash = hash_password(check_password_rules(password))

    async def delete_user(self, user_id: uuid.UUID) -> None:
        """The database deletes everything that belongs to the user too."""
        await self.session.execute(delete(User).where(User.id == user_id))

    async def list_users(
        self, *, role: str | None = None, query: str | None = None, limit: int = 100
    ) -> list[User]:
        stmt = select(User).order_by(User.created_at.desc()).limit(limit)
        if role:
            stmt = stmt.where(User.role == role)
        if query:
            like = f"%{query.strip().lower()}%"
            stmt = stmt.where(
                func.lower(User.email).like(like)
                | func.lower(User.first_name + " " + User.last_name).like(like)
            )
        return list((await self.session.execute(stmt)).scalars().all())

    async def count_admins(self) -> int:
        stmt = (
            select(func.count())
            .select_from(User)
            .where(User.role == Role.admin.value, User.is_active.is_(True))
        )
        return int((await self.session.execute(stmt)).scalar_one())

    # Locking an account after too many wrong tries

    def is_locked(self, user: User) -> bool:
        if user.locked_until is None:
            return False
        return now() < user.locked_until

    def record_failure(self, user: User) -> None:
        user.failed_logins += 1
        if user.failed_logins >= MAX_FAILED_LOGINS:
            user.failed_logins = 0
            user.locked_until = now() + LOCK_TIME

    def clear_failures(self, user: User) -> None:
        user.failed_logins = 0
        user.locked_until = None

    # Two-factor login

    def start_two_factor(self, user: User) -> str:
        """Makes the secret for the QR code. Two-factor stays off until a code is confirmed."""
        user.totp_secret = new_totp_secret()
        user.totp_last_step = None
        return user.totp_secret

    def enable_two_factor(self, user: User, code: str) -> list[str] | None:
        """Turns two-factor on if the code from the phone is right, which proves that the phone
        is set up. Returns the backup codes, or None if the code is wrong."""
        if not user.totp_secret:
            return None
        step = match_totp(user.totp_secret, clean_code(code))
        if step is None:
            return None
        backup_codes = new_backup_codes()
        user.two_factor_enabled = True
        user.totp_last_step = step
        user.backup_code_hashes = [hash_backup_code(c) for c in backup_codes]
        return backup_codes

    def disable_two_factor(self, user: User) -> None:
        user.two_factor_enabled = False
        user.totp_secret = None
        user.totp_last_step = None
        user.backup_code_hashes = []

    def check_second_factor(self, user: User, code: str) -> bool:
        """Accepts the code from the phone or a backup code. Each works only once."""
        if not user.totp_secret:
            return False

        step = match_totp(user.totp_secret, clean_code(code), user.totp_last_step)
        if step is not None:
            user.totp_last_step = step  # this code cannot be used again
            return True

        typed_hash = hash_backup_code(code)
        if typed_hash in user.backup_code_hashes:
            # A new list, because SQLAlchemy does not notice changes inside the old one.
            user.backup_code_hashes = [h for h in user.backup_code_hashes if h != typed_hash]
            return True

        return False

    # Sessions (someone signed in on the website)

    async def open_session(self, user: User, *, idle_timeout: timedelta, max_age: timedelta) -> str:
        """Signs the user in and returns the token that their browser sends from now on."""
        token = new_token(SESSION_PREFIX)
        user_session = UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            idle_timeout_s=int(idle_timeout.total_seconds()),
            last_seen_at=now(),
            expires_at=now() + max_age,
        )
        self.session.add(user_session)
        user.last_login_at = now()
        await self.session.flush()
        return token

    async def find_by_session_token(self, token: str) -> Principal | None:
        """Returns who the token belongs to, or None if the session is over."""
        stmt = (
            select(UserSession, User)
            .join(User, User.id == UserSession.user_id)
            .where(UserSession.token_hash == hash_token(token), UserSession.revoked_at.is_(None))
        )
        found = (await self.session.execute(stmt)).first()
        if found is None:
            return None
        user_session, user = found

        current = now()
        idle_time = current - user_session.last_seen_at
        if not user.is_active:
            return None
        if current >= user_session.expires_at:
            return None
        if idle_time >= timedelta(seconds=user_session.idle_timeout_s):
            return None

        if idle_time >= SAVE_LAST_USED_EVERY:
            user_session.last_seen_at = current
        return Principal(
            role=Role(user.role),
            kind="session",
            user_id=user.id,
            email=user.email,
            session_id=user_session.id,
        )

    # "Revoked" means cancelled: the row stays, but the token stops working.

    async def revoke_session(self, session_id: uuid.UUID) -> None:
        await self.session.execute(
            update(UserSession).where(UserSession.id == session_id).values(revoked_at=func.now())
        )

    async def revoke_all_sessions(
        self, user_id: uuid.UUID, *, keep: uuid.UUID | None = None
    ) -> None:
        """Signs the user out everywhere, except in the session given as `keep`."""
        stmt = update(UserSession).where(
            UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
        )
        if keep is not None:
            stmt = stmt.where(UserSession.id != keep)
        await self.session.execute(stmt.values(revoked_at=func.now()))

    # API keys (for developers whose own programs call the API)

    async def create_api_key(self, user: User, name: str) -> tuple[str, ApiKey]:
        """Returns the key itself, which is never stored, and its database row."""
        key = new_token(API_KEY_PREFIX)
        row = ApiKey(user_id=user.id, name=name.strip(), prefix=key[:12], key_hash=hash_token(key))
        self.session.add(row)
        await self.session.flush()
        return key, row

    async def list_api_keys(self, user_id: uuid.UUID) -> list[ApiKey]:
        stmt = (
            select(ApiKey)
            .where(ApiKey.user_id == user_id, ApiKey.revoked_at.is_(None))
            .order_by(ApiKey.created_at.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def revoke_api_key(self, user_id: uuid.UUID, key_id: uuid.UUID) -> bool:
        """Users can only revoke their own keys. Returns False if there is no such key."""
        result = await self.session.execute(
            update(ApiKey)
            .where(ApiKey.id == key_id, ApiKey.user_id == user_id, ApiKey.revoked_at.is_(None))
            .values(revoked_at=func.now())
            .returning(ApiKey.id)
        )
        return result.first() is not None

    async def find_by_api_key(self, key: str) -> Principal | None:
        """Returns who the key belongs to, or None if it is wrong or revoked."""
        stmt = (
            select(ApiKey, User)
            .join(User, User.id == ApiKey.user_id)
            .where(ApiKey.key_hash == hash_token(key), ApiKey.revoked_at.is_(None))
        )
        found = (await self.session.execute(stmt)).first()
        if found is None:
            return None
        api_key, user = found
        if not user.is_active:
            return None

        current = now()
        if api_key.last_used_at is None or current - api_key.last_used_at >= SAVE_LAST_USED_EVERY:
            api_key.last_used_at = current
        return Principal(role=Role(user.role), kind="api_key", user_id=user.id, email=user.email)
