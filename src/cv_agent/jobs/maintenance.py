from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from cv_agent.config import Settings
from cv_agent.db.engine import Database, create_engine
from cv_agent.db.repositories import AnalysisRepository, CvRepository
from cv_agent.llm.factory import provider_ping

log = logging.getLogger(__name__)


async def doctor(settings: Settings) -> int:
    ok = True
    print(f"provider: {settings.llm_provider} / model: {settings.active_model}")
    db = Database(create_engine(settings))
    try:
        await db.ping()
        print("database: ok")
    except Exception as exc:
        ok = False
        print(f"database: FAILED ({type(exc).__name__}: {str(exc)[:200]})")
    finally:
        await db.dispose()
    try:
        print(f"provider: {await provider_ping(settings)}")
    except Exception as exc:
        ok = False
        print(f"provider: FAILED ({type(exc).__name__}: {str(exc)[:200]})")
    if settings.checkpointer == "postgres":
        try:
            from cv_agent.agent.checkpointer import checkpointer_tables_exist

            exists = await checkpointer_tables_exist(settings)
            state = "ok" if exists else "MISSING (run cv-agent setup-checkpointer)"
            print(f"checkpointer tables: {state}")
            ok = ok and exists
        except Exception as exc:
            print(f"checkpointer: check skipped ({type(exc).__name__})")
    print("status:", "ok" if ok else "problems found")
    return 0 if ok else 1


async def prune_checkpoints(settings: Settings, *, older_than_days: int | None = None) -> int:
    from cv_agent.agent.checkpointer import delete_threads

    days = settings.checkpoint_retention_days if older_than_days is None else older_than_days
    cutoff = datetime.now(UTC) - timedelta(days=days)
    db = Database(create_engine(settings))
    ids: list[uuid.UUID] = []
    try:
        async with db.session() as s:
            ids = await AnalysisRepository(s).finished_before(cutoff)
        if ids:
            await delete_threads(settings, [str(i) for i in ids])
        return len(ids)
    finally:
        await db.dispose()


async def purge_cvs(settings: Settings, *, older_than_days: int | None = None) -> int:
    days = settings.cv_retention_days if older_than_days is None else older_than_days
    if days <= 0:
        print("CV_RETENTION_DAYS is 0 (keep forever); pass --days to purge explicitly")
        return 0
    db = Database(create_engine(settings))
    try:
        async with db.session() as s:
            return await CvRepository(s).purge(older_than_days=days)
    finally:
        await db.dispose()


async def create_user(
    settings: Settings,
    *,
    email: str,
    password: str,
    first_name: str,
    last_name: str,
    role: str,
) -> str:
    from cv_agent.accounts import Accounts
    from cv_agent.db.models import Role

    db = Database(create_engine(settings))
    try:
        async with db.session() as session:
            accounts = Accounts(session)
            existing = await accounts.by_email(email)
            if existing is not None:
                return f"{existing.email} already exists (role {existing.role})"
            user = await accounts.create_user(
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                role=Role(role),
            )
            await session.commit()
            return f"created {user.email} with role {user.role}"
    finally:
        await db.dispose()


async def unlock_user(settings: Settings, *, email: str) -> str:
    from cv_agent.accounts import Accounts

    db = Database(create_engine(settings))
    try:
        async with db.session() as session:
            accounts = Accounts(session)
            user = await accounts.by_email(email)
            if user is None:
                return f"no account with the email {email}"
            accounts.disable_two_factor(user)
            accounts.clear_failures(user)
            await session.commit()
            return f"{user.email} is unlocked and two-factor is off"
    finally:
        await db.dispose()
