"""Alembic environment: async engine, URL from application settings."""

from __future__ import annotations

import os

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from cv_agent import eventloop
from cv_agent.config import get_settings
from cv_agent.db.models import Base

config = context.config
target_metadata = Base.metadata


def get_url() -> str:
    # ALEMBIC_DATABASE_URL lets tests and CI point at a different database.
    override = os.environ.get("ALEMBIC_DATABASE_URL")
    if override:
        from cv_agent.config import _sqlalchemy_url

        return _sqlalchemy_url(override)
    return get_settings().sqlalchemy_migration_url


def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def _run_async() -> None:
    engine = create_async_engine(
        get_url(), poolclass=pool.NullPool, connect_args={"prepare_threshold": None}
    )
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


def run_migrations_online() -> None:
    eventloop.run(_run_async())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
