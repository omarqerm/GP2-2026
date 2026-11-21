"""Postgres checkpointer wiring (psycopg pool shared by the saver and the store)."""

from __future__ import annotations

import logging
from typing import Any

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from cv_agent.config import Settings

log = logging.getLogger(__name__)

_CONN_KWARGS: dict[str, Any] = {
    "autocommit": True,
    "row_factory": dict_row,
    "prepare_threshold": None,  # safe behind PgBouncer-style poolers (Neon)
}


async def open_pool(settings: Settings) -> AsyncConnectionPool:
    pool = AsyncConnectionPool(
        conninfo=settings.psycopg_conninfo,
        min_size=settings.db_pool_min,
        max_size=max(2, settings.db_pool_max // 2),
        open=False,
        kwargs=_CONN_KWARGS,
        timeout=settings.db_connect_timeout_s,
    )
    await pool.open(wait=True, timeout=settings.db_connect_timeout_s)
    return pool


def make_saver(pool: AsyncConnectionPool) -> Any:
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    return AsyncPostgresSaver(pool)  # type: ignore[arg-type]


async def setup_postgres_checkpointer(settings: Settings) -> None:
    """Create/migrate checkpoint tables. Uses the direct endpoint; run once per environment."""
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    async with await AsyncConnection.connect(settings.migration_url, **_CONN_KWARGS) as conn:
        saver = AsyncPostgresSaver(conn)  # type: ignore[arg-type]
        await saver.setup()
    log.info("checkpointer tables ready")


async def checkpointer_tables_exist(settings: Settings) -> bool:
    async with await AsyncConnection.connect(settings.psycopg_conninfo, **_CONN_KWARGS) as conn:
        cur = await conn.execute(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = current_schema() AND table_name = 'checkpoints'"
        )
        return (await cur.fetchone()) is not None


async def delete_threads(settings: Settings, thread_ids: list[str]) -> None:
    if not thread_ids:
        return
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    async with await AsyncConnection.connect(settings.psycopg_conninfo, **_CONN_KWARGS) as conn:
        saver = AsyncPostgresSaver(conn)  # type: ignore[arg-type]
        for tid in thread_ids:
            await saver.adelete_thread(tid)
