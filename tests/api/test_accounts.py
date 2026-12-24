from __future__ import annotations

import csv
import io
from pathlib import Path

from httpx import AsyncClient
from sqlalchemy import text

from cv_agent.db.engine import Database
from tests.api.test_analyses import _wait_terminal


async def _register(
    client: AsyncClient, email: str, role: str = "job_seeker", **extra: object
) -> dict:
    body = {
        "first_name": "Lina",
        "last_name": "Haddad",
        "email": email,
        "password": "secret-123",
        "role": role,
        **extra,
    }
    r = await client.post("/auth/register", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _make_admin(db: Database, email: str) -> None:
    async with db.engine.begin() as conn:
        await conn.execute(text("UPDATE users SET role = 'admin' WHERE email = :e"), {"e": email})


async def test_register_login_me_logout(anon_client: AsyncClient) -> None:
    out = await _register(anon_client, "Lina@Example.com", company_name=None)
    assert out["token_type"] == "bearer" and out["access_token"].startswith("sess_")
    assert out["user"]["email"] == "lina@example.com" and out["role"] == "job_seeker"
    assert out["expires_in"] == 30 * 60

    r = await anon_client.post("/auth/register", json={**out["user"], "password": "secret-123"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"

    r = await anon_client.post(
        "/auth/login", json={"email": "lina@example.com", "password": "wrong-pass"}
    )
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_credentials"
    r = await anon_client.post(
        "/auth/login", json={"email": "LINA@example.com", "password": "secret-123"}
    )
    assert r.status_code == 200
    token = r.json()["access_token"]

    me = await anon_client.get("/auth/me", headers=_bearer(token))
    assert me.status_code == 200
    assert me.json()["user"]["first_name"] == "Lina" and me.json()["auth"] == "session"

    assert (await anon_client.post("/auth/logout", headers=_bearer(token))).status_code == 204
    r = await anon_client.get("/auth/me", headers=_bearer(token))
    assert r.status_code == 401 and r.json()["error"]["code"] == "session_expired"


async def test_registration_rules(anon_client: AsyncClient) -> None:
    base = {"first_name": "A", "last_name": "B", "email": "a@b.co", "password": "secret-123"}
    assert (
        await anon_client.post("/auth/register", json={**base, "role": "admin"})
    ).status_code == 422
    assert (
        await anon_client.post("/auth/register", json={**base, "password": "short"})
    ).status_code == 422
    assert (
        await anon_client.post("/auth/register", json={**base, "email": "nope"})
    ).status_code == 422
    assert (
        await anon_client.post("/auth/register", json={**base, "first_name": " "})
    ).status_code == 422


async def test_session_expires_after_inactivity(anon_client: AsyncClient, db: Database) -> None:
    token = (await _register(anon_client, "idle@example.com"))["access_token"]
    assert (await anon_client.get("/auth/me", headers=_bearer(token))).status_code == 200
    async with db.engine.begin() as conn:
        await conn.execute(
            text("UPDATE user_sessions SET last_seen_at = now() - interval '31 minutes'")
        )
    r = await anon_client.get("/v1/analyses", headers=_bearer(token))
    assert r.status_code == 401 and r.json()["error"]["code"] == "session_expired"


async def test_users_only_see_their_own_analyses(
    anon_client: AsyncClient, client: AsyncClient, fixture_path: Path
) -> None:
    alice = (await _register(anon_client, "alice@example.com"))["access_token"]
    bob = (await _register(anon_client, "bob@example.com"))["access_token"]
    text_cv = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")

    r = await anon_client.post(
        "/v1/analyses/text",
        json={"text": text_cv, "sections": ["professional_summary"]},
        headers=_bearer(alice),
    )
    assert r.status_code == 202, r.text
    aid, cv_id = r.json()["analysis_id"], r.json()["cv_id"]

    r = await anon_client.post(
        "/v1/analyses/text",
        json={"text": text_cv, "sections": ["professional_summary"]},
        headers=_bearer(bob),
    )
    assert r.json()["cv_id"] != cv_id and r.json()["cv_deduplicated"] is False

    assert (await anon_client.get(f"/v1/analyses/{aid}", headers=_bearer(bob))).status_code == 404
    assert (await anon_client.get(f"/v1/cvs/{cv_id}", headers=_bearer(bob))).status_code == 404
    r = await anon_client.delete(f"/v1/analyses/{aid}", headers=_bearer(bob))
    assert r.status_code == 404
    listed = (await anon_client.get("/v1/analyses", headers=_bearer(bob))).json()["items"]
    assert aid not in {a["id"] for a in listed} and len(listed) == 1

    assert (await anon_client.get(f"/v1/analyses/{aid}", headers=_bearer(alice))).status_code == 200
    everything = (await client.get("/v1/analyses")).json()["items"]
    assert len(everything) == 2


async def test_role_checks(anon_client: AsyncClient) -> None:
    seeker = (await _register(anon_client, "s@example.com"))["access_token"]
    for path in ("/v1/admin/system", "/v1/admin/users", "/v1/analyses/export", "/v1/me/api-keys"):
        r = await anon_client.get(path, headers=_bearer(seeker))
        assert r.status_code == 403, path
    hr = (await _register(anon_client, "hr@example.com", "hr_manager", company_name="Acme"))[
        "access_token"
    ]
    assert (await anon_client.get("/v1/analyses/export", headers=_bearer(hr))).status_code == 200
    assert (await anon_client.get("/v1/admin/users", headers=_bearer(hr))).status_code == 403


async def test_each_role_gets_its_own_sections(
    anon_client: AsyncClient, client: AsyncClient, fixture_path: Path
) -> None:
    text_cv = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")
    seeker = (await _register(anon_client, "seeker@example.com"))["access_token"]
    hr = (await _register(anon_client, "boss@example.com", "hr_manager", company_name="Acme"))[
        "access_token"
    ]

    me = (await anon_client.get("/auth/me", headers=_bearer(seeker))).json()
    assert "improvement_tips" in me["sections"] and "cognitive_style" not in me["sections"]
    assert set(me["default_sections"]) <= set(me["sections"])
    me = (await anon_client.get("/auth/me", headers=_bearer(hr))).json()
    assert me["default_sections"][:2] == ["professional_summary", "ats_score"]
    assert "improvement_tips" not in me["sections"] and "interview_questions" in me["sections"]

    r = await anon_client.post(
        "/v1/analyses/text",
        json={"text": text_cv, "sections": ["improvement_tips"]},
        headers=_bearer(hr),
    )
    assert r.status_code == 422 and r.json()["error"]["details"]["not_allowed"] == [
        "improvement_tips"
    ]

    r = await anon_client.post("/v1/analyses/text", json={"text": text_cv}, headers=_bearer(hr))
    assert r.status_code == 202, r.text
    row = await anon_client.get(f"/v1/analyses/{r.json()['analysis_id']}", headers=_bearer(hr))
    assert row.json()["requested_sections"] == list(me["default_sections"])

    full = (await client.get("/auth/me")).json()
    assert len(full["sections"]) == 10 == len(full["default_sections"])


async def test_integrator_api_keys(anon_client: AsyncClient) -> None:
    token = (await _register(anon_client, "dev@example.com", "integrator"))["access_token"]
    r = await anon_client.post("/v1/me/api-keys", json={"name": "ATS sync"}, headers=_bearer(token))
    assert r.status_code == 201, r.text
    key, key_id = r.json()["key"], r.json()["id"]
    assert key.startswith("cvk_") and r.json()["prefix"] == key[:12]

    r = await anon_client.get("/v1/meta", headers={"X-API-Key": key})
    assert r.status_code == 200
    me = (await anon_client.get("/auth/me", headers={"X-API-Key": key})).json()
    assert me["auth"] == "api_key" and me["role"] == "integrator"

    listed = (await anon_client.get("/v1/me/api-keys", headers=_bearer(token))).json()
    assert [k["id"] for k in listed] == [key_id] and "key" not in listed[0]

    r = await anon_client.delete(f"/v1/me/api-keys/{key_id}", headers=_bearer(token))
    assert r.status_code == 204
    assert (await anon_client.get("/v1/meta", headers={"X-API-Key": key})).status_code == 401


async def test_admin_manages_users(anon_client: AsyncClient, db: Database) -> None:
    await _register(anon_client, "boss@example.com")
    await _make_admin(db, "boss@example.com")
    admin = (
        await anon_client.post(
            "/auth/login", json={"email": "boss@example.com", "password": "secret-123"}
        )
    ).json()["access_token"]
    target = await _register(anon_client, "target@example.com")

    users = (await anon_client.get("/v1/admin/users", headers=_bearer(admin))).json()
    assert {u["email"] for u in users} == {"boss@example.com", "target@example.com"}

    r = await anon_client.patch(
        f"/v1/admin/users/{target['user']['id']}",
        json={"is_active": False},
        headers=_bearer(admin),
    )
    assert r.status_code == 200 and r.json()["is_active"] is False
    r = await anon_client.get("/auth/me", headers=_bearer(target["access_token"]))
    assert r.status_code == 401
    r = await anon_client.post(
        "/auth/login", json={"email": "target@example.com", "password": "secret-123"}
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "account_disabled"

    r = await anon_client.patch(
        f"/v1/admin/users/{target['user']['id']}",
        json={"is_active": True, "password": "new-secret-9"},
        headers=_bearer(admin),
    )
    assert r.status_code == 200
    r = await anon_client.post(
        "/auth/login", json={"email": "target@example.com", "password": "new-secret-9"}
    )
    assert r.status_code == 200

    me = (await anon_client.get("/auth/me", headers=_bearer(admin))).json()["user"]["id"]
    r = await anon_client.patch(
        f"/v1/admin/users/{me}", json={"is_active": False}, headers=_bearer(admin)
    )
    assert r.status_code == 403


async def test_admin_monitoring(client: AsyncClient) -> None:
    await client.get("/v1/meta")
    system = (await client.get("/v1/admin/system")).json()
    assert system["database"]["ok"] is True and system["provider"] == "fake"
    assert {"reachable", "model_pulled", "model_loaded"} <= set(system["ollama"])
    assert system["uploads_waiting_for_deletion"] == 0

    r = await client.get("/v1/meta")
    assert r.headers["server-timing"].startswith("app;dur=")
    metrics = (await client.get("/v1/admin/metrics")).json()
    routes = {(m["method"], m["route"]) for m in metrics["requests"]["by_route"]}
    assert ("GET", "/v1/meta") in routes
    meta = next(m for m in metrics["requests"]["by_route"] if m["route"] == "/v1/meta")
    assert meta["count"] >= 2 and meta["p95_ms"] >= meta["p50_ms"] >= 0


async def test_exports(client: AsyncClient, fixture_path: Path) -> None:
    text_cv = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")
    r = await client.post(
        "/v1/analyses/text",
        json={"text": text_cv, "sections": ["ats_score", "salary_estimate", "improvement_tips"]},
    )
    aid = r.json()["analysis_id"]
    await _wait_terminal(client, aid)

    r = await client.get("/v1/analyses/export")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert len(rows) == 1 and rows[0]["analysis_id"] == aid
    assert rows[0]["ats_score"] and rows[0]["salary_typical_jod"] and rows[0]["cv_score"]

    r = await client.get("/v1/analyses/export", params={"format": "json"})
    assert r.json()[0]["analysis"]["id"] == aid

    r = await client.get(f"/v1/analyses/{aid}/export", params={"format": "csv"})
    lines = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert {"ats_score", "salary_estimate"} <= {line["section"] for line in lines}
    r = await client.get(f"/v1/analyses/{aid}/export")
    assert r.json()["id"] == aid


def test_route_template() -> None:
    from cv_agent.api.middleware import _template

    path = "/v1/analyses/1f0c/export"
    assert _template(path, {"analysis_id": "1f0c"}) == "/v1/analyses/{analysis_id}/export"


async def test_deleting_the_last_report_deletes_the_cv_text(client: AsyncClient) -> None:
    async def analyse(section: str) -> dict:
        body = {"text": "Backend engineer in Amman, Python and SQL. " * 5, "sections": [section]}
        r = await client.post("/v1/analyses/text", json=body)
        return await _wait_terminal(client, r.json()["analysis_id"])

    first, second = await analyse("ats_score"), await analyse("career_fields")
    cv = f"/v1/cvs/{first['cv_id']}"
    assert second["cv_id"] == first["cv_id"]
    assert (await client.delete(f"/v1/analyses/{first['id']}")).status_code == 204
    assert (await client.get(cv)).status_code == 200
    assert (await client.delete(f"/v1/analyses/{second['id']}")).status_code == 204
    assert (await client.get(cv)).status_code == 404


async def test_delete_account_removes_everything(anon_client: AsyncClient, db: Database) -> None:
    out = await _register(anon_client, "leaving@example.com", role="hr_manager")
    await _register(anon_client, "staying@example.com")
    auth = _bearer(out["access_token"])
    files = {"file": ("lina-haddad.txt", b"Backend engineer in Amman, Python and SQL. " * 5)}
    r = await anon_client.post("/v1/analyses", headers=auth, files=files)
    assert r.status_code == 202, r.text
    items = (await anon_client.get("/v1/analyses", headers=auth)).json()["items"]
    assert items[0]["file_name"] == "lina-haddad.txt"

    url = "/auth/delete-account"
    r = await anon_client.post(url, headers=auth, json={"password": "wrong-pass-1"})
    assert r.status_code == 403
    r = await anon_client.post(url, headers=auth, json={"password": "secret-123"})
    assert r.status_code == 204, r.text
    assert (await anon_client.get("/auth/me", headers=auth)).status_code == 401
    async with db.engine.connect() as conn:
        for table, left in (("users", 1), ("cvs", 0), ("analyses", 0)):
            assert await conn.scalar(text(f"SELECT count(*) FROM {table}")) == left


async def test_last_admin_cannot_delete_the_account(anon_client: AsyncClient, db: Database) -> None:
    out = await _register(anon_client, "boss@example.com")
    await _make_admin(db, "boss@example.com")
    r = await anon_client.post(
        "/auth/delete-account",
        headers=_bearer(out["access_token"]),
        json={"password": "secret-123"},
    )
    assert r.status_code == 403
