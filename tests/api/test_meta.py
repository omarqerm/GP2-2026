from __future__ import annotations

from httpx import AsyncClient

from cv_agent.config import SECTIONS


async def test_meta_reports_provider_and_sections(client: AsyncClient) -> None:
    r = await client.get("/v1/meta")
    assert r.status_code == 200
    body = r.json()
    assert body["provider"] == "fake" and body["model"] == "fake-v1"
    assert body["sections"] == list(SECTIONS) and body["max_upload_mb"] == 1


async def test_openapi_declares_api_key_scheme(anon_client: AsyncClient) -> None:
    r = await anon_client.get("/openapi.json")
    assert r.status_code == 200
    schemes = r.json()["components"]["securitySchemes"]
    assert schemes["ApiKey"] == {"type": "apiKey", "in": "header", "name": "X-API-Key"}
    paths = r.json()["paths"]
    assert "/v1/analyses/{analysis_id}/stream" in paths and "/v1/analyses" in paths
