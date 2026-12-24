from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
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
    match_totp,
    new_backup_codes,
    new_totp_secret,
)

SESSION_PREFIX = "sess_"
API_KEY_PREFIX = "cvk_"
_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1
_TOUCH_EVERY = timedelta(seconds=30)
MAX_FAILED_LOGINS = 5
LOCK_TIME = timedelta(minutes=15)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32
    )
    return "$".join(
        [
            "scrypt",
            str(_SCRYPT_N),
            str(_SCRYPT_R),
            str(_SCRYPT_P),
            base64.b64encode(salt).decode(),
            base64.b64encode(digest).decode(),
        ]
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if algo != "scrypt":
            return False
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(
            password.encode(),
            salt=base64.b64decode(salt_b64),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


_DUMMY_HASH = hash_password(secrets.token_hex(8))


def verify_nothing(password: str) -> None:
    """Take as long as a real check, so timing does not reveal which emails have an account."""
    verify_password(password, _DUMMY_HASH)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class Principal:
    role: Role
    kind: str
    user_id: uuid.UUID | None = None
    email: str | None = None
    session_id: uuid.UUID | None = None

    @property
    def is_admin(self) -> bool:
        return self.role == Role.admin

    @property
    def sees_everything(self) -> bool:
        return self.is_admin

    @property
    def owner_filter(self) -> uuid.UUID | None:
        return None if self.sees_everything else self.user_id


def static_principal() -> Principal:
    return Principal(role=Role.admin, kind="static_key")


def now() -> datetime:
    return datetime.now(UTC)


class Accounts:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.strip().lower())
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self.s.get(User, user_id)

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
            email=email.strip().lower(),
            password_hash=hash_password(check_password_rules(password)),
            first_name=first_name.strip(),
            last_name=last_name.strip(),
            role=role.value,
            company_name=(company_name or "").strip() or None,
            is_active=True,
        )
        self.s.add(user)
        await self.s.flush()
        return user

    async def for_sign_in(self, email: str) -> User | None:
        """Load the user and hold the row, so two attempts at once are counted one by one."""
        stmt = select(User).where(User.email == email.strip().lower()).with_for_update()
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def get_for_update(self, user_id: uuid.UUID) -> User | None:
        return await self.s.get(User, user_id, with_for_update=True)

    def is_locked(self, user: User) -> bool:
        return user.locked_until is not None and now() < user.locked_until

    def record_failure(self, user: User) -> None:
        """Count a wrong password or code. Too many in a row lock the account for a while."""
        user.failed_logins += 1
        if user.failed_logins >= MAX_FAILED_LOGINS:
            user.failed_logins = 0
            user.locked_until = now() + LOCK_TIME

    def clear_failures(self, user: User) -> None:
        user.failed_logins = 0
        user.locked_until = None

    def set_password(self, user: User, password: str) -> None:
        user.password_hash = hash_password(check_password_rules(password))

    async def delete_user(self, user_id: uuid.UUID) -> None:
        """The database removes the user's CVs, analyses, sessions, keys and reports with it."""
        await self.s.execute(delete(User).where(User.id == user_id))

    def start_two_factor(self, user: User) -> str:
        user.totp_secret = new_totp_secret()
        user.totp_last_step = None
        return user.totp_secret

    def enable_two_factor(self, user: User, code: str) -> list[str] | None:
        """Turn it on if the first code is right. Returns the backup codes, shown only once."""
        step = match_totp(user.totp_secret, clean_code(code)) if user.totp_secret else None
        if step is None:
            return None
        codes = new_backup_codes()
        user.two_factor_enabled = True
        user.totp_last_step = step
        user.backup_code_hashes = [hash_backup_code(c) for c in codes]
        return codes

    def disable_two_factor(self, user: User) -> None:
        user.two_factor_enabled = False
        user.totp_secret = None
        user.totp_last_step = None
        user.backup_code_hashes = []

    def check_second_factor(self, user: User, code: str) -> bool:
        """Accept the 6-digit code from the phone, or a backup code. Each works only once."""
        if not user.totp_secret:
            return False
        step = match_totp(user.totp_secret, clean_code(code), user.totp_last_step)
        if step is not None:
            user.totp_last_step = step
            return True
        used = hash_backup_code(code)
        if used in user.backup_code_hashes:
            user.backup_code_hashes = [h for h in user.backup_code_hashes if h != used]
            return True
        return False

    async def open_session(
        self, user: User, *, idle_timeout: timedelta, max_age: timedelta
    ) -> tuple[str, UserSession]:
        token = SESSION_PREFIX + secrets.token_urlsafe(32)
        row = UserSession(
            user_id=user.id,
            token_hash=token_digest(token),
            idle_timeout_s=int(idle_timeout.total_seconds()),
            last_seen_at=now(),
            expires_at=now() + max_age,
        )
        self.s.add(row)
        user.last_login_at = now()
        await self.s.flush()
        return token, row

    async def resolve_session(self, token: str) -> Principal | None:
        stmt = (
            select(UserSession, User)
            .join(User, User.id == UserSession.user_id)
            .where(UserSession.token_hash == token_digest(token), UserSession.revoked_at.is_(None))
        )
        found = (await self.s.execute(stmt)).first()
        if found is None:
            return None
        row, user = found
        current = now()
        idle_deadline = row.last_seen_at + timedelta(seconds=row.idle_timeout_s)
        if not user.is_active or current >= row.expires_at or current >= idle_deadline:
            return None
        if current - row.last_seen_at >= _TOUCH_EVERY:
            row.last_seen_at = current
        return Principal(
            role=Role(user.role),
            kind="session",
            user_id=user.id,
            email=user.email,
            session_id=row.id,
        )

    async def revoke_session(self, session_id: uuid.UUID) -> None:
        await self.s.execute(
            update(UserSession).where(UserSession.id == session_id).values(revoked_at=func.now())
        )

    async def revoke_all_sessions(
        self, user_id: uuid.UUID, *, keep: uuid.UUID | None = None
    ) -> None:
        stmt = update(UserSession).where(
            UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
        )
        if keep is not None:
            stmt = stmt.where(UserSession.id != keep)
        await self.s.execute(stmt.values(revoked_at=func.now()))

    async def create_api_key(self, user: User, name: str) -> tuple[str, ApiKey]:
        key = API_KEY_PREFIX + secrets.token_urlsafe(32)
        row = ApiKey(
            user_id=user.id, name=name.strip(), prefix=key[:12], key_hash=token_digest(key)
        )
        self.s.add(row)
        await self.s.flush()
        return key, row

    async def list_api_keys(self, user_id: uuid.UUID) -> list[ApiKey]:
        stmt = (
            select(ApiKey)
            .where(ApiKey.user_id == user_id, ApiKey.revoked_at.is_(None))
            .order_by(ApiKey.created_at.desc())
        )
        return list((await self.s.execute(stmt)).scalars().all())

    async def revoke_api_key(self, user_id: uuid.UUID, key_id: uuid.UUID) -> bool:
        res = await self.s.execute(
            update(ApiKey)
            .where(ApiKey.id == key_id, ApiKey.user_id == user_id, ApiKey.revoked_at.is_(None))
            .values(revoked_at=func.now())
            .returning(ApiKey.id)
        )
        return res.first() is not None

    async def resolve_api_key(self, key: str) -> Principal | None:
        stmt = (
            select(ApiKey, User)
            .join(User, User.id == ApiKey.user_id)
            .where(ApiKey.key_hash == token_digest(key), ApiKey.revoked_at.is_(None))
        )
        found = (await self.s.execute(stmt)).first()
        if found is None:
            return None
        row, user = found
        if not user.is_active:
            return None
        current = now()
        if row.last_used_at is None or current - row.last_used_at >= _TOUCH_EVERY:
            row.last_used_at = current
        return Principal(role=Role(user.role), kind="api_key", user_id=user.id, email=user.email)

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
        return list((await self.s.execute(stmt)).scalars().all())

    async def count_admins(self) -> int:
        stmt = (
            select(func.count())
            .select_from(User)
            .where(User.role == Role.admin.value, User.is_active.is_(True))
        )
        return int((await self.s.execute(stmt)).scalar_one())
