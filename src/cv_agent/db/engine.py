"""Async SQLAlchemy engine and session management."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from cv_agent.config import Settings


def create_engine(settings: Settings, *, url: str | None = None) -> AsyncEngine:
    """Engine tuned for a PgBouncer-style pooler (Neon): no server-side prepared statements."""
    return create_async_engine(
        url or settings.sqlalchemy_url,
        pool_size=settings.db_pool_max,
        max_overflow=5,
        pool_pre_ping=True,
        pool_recycle=600,
        pool_timeout=30,
        connect_args={
            "prepare_threshold": None,
            "connect_timeout": settings.db_connect_timeout_s,
        },
    )


class Database:
    """Owns the engine and hands out committed-on-success sessions."""

    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine
        self.session_factory = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.session_factory() as session:
            try:
                yield session
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    async def ping(self) -> None:
        async with self.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    async def dispose(self) -> None:
        await self.engine.dispose()
