from __future__ import annotations

from httpx import AsyncClient

from cv_agent.db.engine import Database
from tests.api.test_accounts import _bearer, _make_admin, _register

REPORT = {"topic": "upload", "message": "  My PDF stays at 0% and nothing happens.  "}


async def test_report_reaches_the_admin(anon_client: AsyncClient, db: Database) -> None:
    user = _bearer((await _register(anon_client, "user@example.com"))["access_token"])
    other = _bearer((await _register(anon_client, "other@example.com"))["access_token"])
    admin = _bearer((await _register(anon_client, "boss@example.com"))["access_token"])
    await _make_admin(db, "boss@example.com")

    r = await anon_client.post("/v1/problem-reports", json=REPORT, headers=user)
    assert r.status_code == 201, r.text
    assert r.json()["message"] == REPORT["message"].strip() and r.json()["resolved_at"] is None
    report_id = r.json()["id"]

    mine = (await anon_client.get("/v1/problem-reports", headers=user)).json()
    assert [m["id"] for m in mine] == [report_id]
    assert (await anon_client.get("/v1/problem-reports", headers=other)).json() == []

    path = f"/v1/admin/problem-reports/{report_id}"
    assert (await anon_client.get("/v1/admin/problem-reports", headers=user)).status_code == 403
    r = await anon_client.patch(path, json={"resolved": True}, headers=user)
    assert r.status_code == 403

    inbox = (await anon_client.get("/v1/admin/problem-reports", headers=admin)).json()
    assert [i["user"]["email"] for i in inbox] == ["user@example.com"]
    r = await anon_client.patch(path, json={"resolved": True}, headers=admin)
    assert r.status_code == 200 and r.json()["resolved_at"]
    assert (await anon_client.get("/v1/problem-reports", headers=user)).json()[0]["resolved_at"]


async def test_report_needs_an_account_and_a_message(
    anon_client: AsyncClient, client: AsyncClient
) -> None:
    assert (await anon_client.post("/v1/problem-reports", json=REPORT)).status_code == 401
    # The server-wide key belongs to nobody, so there is no one to answer.
    assert (await client.post("/v1/problem-reports", json=REPORT)).status_code == 403
    user = _bearer((await _register(anon_client, "user@example.com"))["access_token"])
    for bad in ({"message": "          "}, {"message": "x" * 4001}, {**REPORT, "topic": "?"}):
        r = await anon_client.post("/v1/problem-reports", json=bad, headers=user)
        assert r.status_code == 422, bad
