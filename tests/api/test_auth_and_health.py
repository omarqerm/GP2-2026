from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import TEST_API_KEY


async def test_health_is_public(anon_client: AsyncClient) -> None:
    r = await anon_client.get("/healthz")
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    assert r.headers["x-request-id"]
    r = await anon_client.get("/readyz")
    assert r.status_code == 200 and r.json()["checks"]["database"] == "ok"


async def test_request_id_is_echoed(anon_client: AsyncClient) -> None:
    r = await anon_client.get("/healthz", headers={"X-Request-ID": "abc-123"})
    assert r.headers["x-request-id"] == "abc-123"


async def test_missing_and_wrong_key(anon_client: AsyncClient) -> None:
    r = await anon_client.post("/v1/cvs/text", json={"text": "x"})
    assert r.status_code == 401
    body = r.json()["error"]
    assert body["code"] == "unauthorized" and body["request_id"]
    r = await anon_client.post("/v1/cvs/text", json={"text": "x"}, headers={"X-API-Key": "nope"})
    assert r.status_code == 401 and r.json()["error"]["message"] == "Invalid API key"


async def test_bearer_and_second_key_work(anon_client: AsyncClient) -> None:
    r = await anon_client.get(
        "/v1/cvs/00000000-0000-0000-0000-000000000000",
        headers={"Authorization": f"Bearer {TEST_API_KEY}"},
    )
    assert r.status_code == 404
    r = await anon_client.get(
        "/v1/cvs/00000000-0000-0000-0000-000000000000", headers={"X-API-Key": "test-key-2"}
    )
    assert r.status_code == 404


async def test_validation_error_uses_envelope(client: AsyncClient) -> None:
    r = await client.post("/v1/cvs/text", json={"text": ""})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
