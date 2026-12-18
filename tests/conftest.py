"""Shared fixtures.

- Unit tests need nothing external.
- Tests under tests/integration and tests/api need TEST_DATABASE_URL (a dedicated Postgres
  database); they are skipped otherwise.
- Tests marked `live` additionally need LIVE_PROVIDER=ollama.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from cv_agent import eventloop  # noqa: E402
from cv_agent.config import Settings, _sqlalchemy_url  # noqa: E402
from cv_agent.db.engine import Database, create_engine  # noqa: E402
from cv_agent.db.models import Base  # noqa: E402

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
TEST_API_KEY = "test-key-1"
FIXTURES = Path(__file__).parent / "fixtures"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    skip_db = pytest.mark.skip(reason="TEST_DATABASE_URL not set")
    skip_live = pytest.mark.skip(reason="LIVE_PROVIDER not set")
    for item in items:
        parts = Path(str(item.fspath)).parts
        if "integration" in parts or "api" in parts:
            item.add_marker(pytest.mark.integration)
        if "live" in parts:
            item.add_marker(pytest.mark.live)
        if item.get_closest_marker("integration") and not TEST_DB_URL:
            item.add_marker(skip_db)
        if item.get_closest_marker("live") and not os.environ.get("LIVE_PROVIDER"):
            item.add_marker(skip_live)


if eventloop.WINDOWS:

    def pytest_asyncio_loop_factories(
        config: pytest.Config, item: pytest.Item
    ) -> Mapping[str, Callable[[], asyncio.AbstractEventLoop]]:
        return {"selector": asyncio.SelectorEventLoop}


@pytest.fixture(scope="session")
def _schema() -> Iterator[None]:
    """Recreate the schema once per test session (fresh loop, so no fixture-loop conflicts)."""
    if not TEST_DB_URL:
        yield
        return

    async def _recreate() -> None:
        engine = create_async_engine(
            _sqlalchemy_url(TEST_DB_URL), connect_args={"prepare_threshold": None}
        )
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()

    eventloop.run(_recreate())
    yield


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        app_env="test",
        log_level="WARNING",
        api_keys=f"{TEST_API_KEY},test-key-2",
        database_url=TEST_DB_URL or "postgresql://unused:unused@localhost:5432/unused",
        llm_provider="fake",
        rate_limit_analyses="",
        rate_limit_login="",
        checkpointer="memory",
        job_shutdown_grace_s=5,
        max_upload_mb=1,
        upload_tmp_dir=str(tmp_path / "uploads"),
    )


@pytest.fixture
async def db(settings: Settings, _schema: None) -> AsyncIterator[Database]:
    database = Database(create_engine(settings))
    try:
        yield database
    finally:
        async with database.engine.begin() as conn:
            await conn.execute(text("TRUNCATE TABLE analyses, cvs, users CASCADE"))
        await database.dispose()


@pytest.fixture
def fixture_path() -> Path:
    return FIXTURES


@pytest.fixture
async def app(settings: Settings, db: Database):
    from cv_agent.main import create_app

    return create_app(settings)


@pytest.fixture
async def client(app):
    from asgi_lifespan import LifespanManager
    from httpx import ASGITransport, AsyncClient

    async with (
        LifespanManager(app, startup_timeout=60, shutdown_timeout=30),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            headers={"X-API-Key": TEST_API_KEY},
            timeout=60,
        ) as c,
    ):
        yield c


@pytest.fixture
async def anon_client(app):
    from asgi_lifespan import LifespanManager
    from httpx import ASGITransport, AsyncClient

    async with (
        LifespanManager(app, startup_timeout=60, shutdown_timeout=30),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield c
