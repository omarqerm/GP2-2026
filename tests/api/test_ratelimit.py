from __future__ import annotations

from pathlib import Path

from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from cv_agent.config import Settings
from cv_agent.db.engine import Database
from cv_agent.main import create_app
from tests.conftest import TEST_API_KEY


async def test_rate_limit_applies_per_key(
    settings: Settings, db: Database, fixture_path: Path
) -> None:
    limited = settings.model_copy(update={"rate_limit_analyses": "2/minute"})
    app = create_app(limited)
    text = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")
    async with (
        LifespanManager(app, startup_timeout=60, shutdown_timeout=30),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        hdr = {"X-API-Key": TEST_API_KEY}
        body = {"text": text, "sections": ["professional_summary"]}
        assert (await client.post("/v1/analyses/text", json=body, headers=hdr)).status_code == 202
        assert (await client.post("/v1/analyses/text", json=body, headers=hdr)).status_code == 202
        third = await client.post("/v1/analyses/text", json=body, headers=hdr)
        assert third.status_code == 429
        assert third.json()["error"]["code"] == "rate_limited"
        # a different key has its own budget; GET routes are not limited
        other = await client.post(
            "/v1/analyses/text", json=body, headers={"X-API-Key": "test-key-2"}
        )
        assert other.status_code == 202
        assert (await client.get("/v1/meta", headers=hdr)).status_code == 200


async def test_login_is_rate_limited(settings: Settings, db: Database) -> None:
    limited = settings.model_copy(update={"rate_limit_login": "3/minute"})
    app = create_app(limited)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        body = {"email": "nobody@example.com", "password": "whatever1"}
        codes = [(await c.post("/auth/login", json=body)).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]
