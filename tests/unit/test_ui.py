"""The web front end is served as static files at "/" without shadowing the API."""

from __future__ import annotations

from fastapi.testclient import TestClient

from cv_agent.config import Settings
from cv_agent.main import create_app


def _settings(**overrides: object) -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        app_env="test",
        log_level="WARNING",
        api_keys="test-key-1",
        database_url="postgresql://unused:unused@localhost:5432/unused",
        llm_provider="fake",
        **overrides,
    )


def test_ui_served_at_root_and_api_still_routed() -> None:
    client = TestClient(create_app(_settings()))  # no context manager: lifespan (DB) not run
    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert 'src="js/app.js"' in page.text
    for asset in ("/app.css", "/js/app.js", "/js/api.js", "/js/partial-json.js"):
        assert client.get(asset).status_code == 200, asset
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/v1/meta").status_code == 401  # auth still applies to the API


def test_ui_can_be_disabled() -> None:
    client = TestClient(create_app(_settings(serve_ui=False)))
    assert client.get("/").status_code == 404
