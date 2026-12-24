from __future__ import annotations

import asyncio
import json
from pathlib import Path

from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from cv_agent.agent.scoring import anchor
from cv_agent.config import SECTIONS, Settings
from cv_agent.db.engine import Database
from cv_agent.main import create_app
from tests.conftest import TEST_API_KEY


async def _wait_terminal(client: AsyncClient, analysis_id: str, max_wait: float = 60) -> dict:
    deadline = asyncio.get_event_loop().time() + max_wait
    while True:
        r = await client.get(f"/v1/analyses/{analysis_id}")
        assert r.status_code == 200, r.text
        body = r.json()
        if body["status"] in ("completed", "partial", "failed"):
            return body
        assert asyncio.get_event_loop().time() < deadline, f"timed out in {body['status']}"
        await asyncio.sleep(0.2)


async def test_one_shot_upload_runs_to_completion(client: AsyncClient, fixture_path: Path) -> None:
    files = {"file": ("cv_en.pdf", (fixture_path / "cv_en.pdf").read_bytes(), "application/pdf")}
    r = await client.post("/v1/analyses", files=files)
    assert r.status_code == 202, r.text
    acc = r.json()
    assert acc["status"] == "pending" and r.headers["location"] == acc["poll_url"]

    body = await _wait_terminal(client, acc["analysis_id"])
    assert body["status"] == "completed", body.get("error")
    assert body["provider"] == "fake" and body["model"] == "fake-v1"
    assert sorted(body["sections_completed"]) == sorted(SECTIONS)
    assert set(body["result"]) == set(SECTIONS) and body["sections_failed"] == {}
    assert body["profile"]["headline"]
    assert body["token_usage"]["totals"]["total_tokens"] == 200 * (len(SECTIONS) + 1)
    n = len(SECTIONS)
    assert body["progress"] == {"completed": n, "failed": 0, "total": n}
    assert body["duration_ms"] is not None and body["finished_at"]
    assert body["result"]["cognitive_style"]["disclaimer"]


async def test_subset_text_and_list(client: AsyncClient, fixture_path: Path) -> None:
    text = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")
    r = await client.post(
        "/v1/analyses/text",
        json={"text": text, "sections": ["professional_summary", "interview_questions"]},
    )
    assert r.status_code == 202, r.text
    acc = r.json()
    body = await _wait_terminal(client, acc["analysis_id"])
    assert body["status"] == "completed"
    assert sorted(body["sections_completed"]) == ["interview_questions", "professional_summary"]
    assert set(body["result"]) == {"professional_summary", "interview_questions"}

    r = await client.post(f"/v1/cvs/{acc['cv_id']}/analyses", json={"output_language": "ar"})
    assert r.status_code == 202
    second = await _wait_terminal(client, r.json()["analysis_id"])
    assert second["output_language"] == "ar" and second["status"] == "completed"

    r = await client.get("/v1/analyses", params={"cv_id": acc["cv_id"], "limit": 1})
    page = r.json()
    assert len(page["items"]) == 1 and page["next_cursor"]
    r = await client.get(
        "/v1/analyses", params={"cv_id": acc["cv_id"], "limit": 1, "cursor": page["next_cursor"]}
    )
    assert len(r.json()["items"]) == 1 and r.json()["next_cursor"] is None
    ids = {page["items"][0]["id"], r.json()["items"][0]["id"]}
    assert ids == {acc["analysis_id"], second["id"]}


async def test_same_cv_and_settings_reuse_the_stored_result(
    client: AsyncClient, fixture_path: Path
) -> None:
    text = (fixture_path / "cv_ar.txt").read_text(encoding="utf-8")
    job = "Backend developer: Python, SQL, Docker"
    request = {"text": text, "sections": ["ats_score"], "job_description": job}
    first = (await client.post("/v1/analyses/text", json=request)).json()
    assert not first["reused"]
    done = await _wait_terminal(client, first["analysis_id"])
    assert done["status"] == "completed"

    again = (await client.post("/v1/analyses/text", json=request)).json()
    assert again["reused"] and again["analysis_id"] != first["analysis_id"]
    copy = (await client.get(again["poll_url"])).json()
    assert copy["status"] == "completed" and copy["result"] == done["result"]
    assert copy["token_usage"]["reused_from"] == first["analysis_id"]

    other_job = {**request, "job_description": job + ", Kubernetes"}
    assert not (await client.post("/v1/analyses/text", json=other_job)).json()["reused"]
    forced = (await client.post("/v1/analyses/text", json={**request, "fresh": True})).json()
    assert not forced["reused"]
    await _wait_terminal(client, forced["analysis_id"])


async def test_stream_emits_progress_then_terminal(
    settings: Settings, db: Database, fixture_path: Path
) -> None:
    # a slower fake so the subscription is in place before the first tokens are produced
    slow = create_app(settings.model_copy(update={"fake_delay_s": 0.6}))
    text = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")
    async with (
        LifespanManager(slow, startup_timeout=60, shutdown_timeout=30),
        AsyncClient(
            transport=ASGITransport(app=slow),
            base_url="http://test",
            headers={"X-API-Key": TEST_API_KEY},
        ) as client,
    ):
        await _stream_scenario(client, text)


async def _stream_scenario(client: AsyncClient, text: str) -> None:
    r = await client.post("/v1/analyses/text", json={"text": text})
    acc = r.json()
    events: list[tuple[str, dict]] = []
    async with client.stream("GET", acc["stream_url"], timeout=60) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        current_event = None
        async for line in resp.aiter_lines():
            if line.startswith("event:"):
                current_event = line.split(":", 1)[1].strip()
            elif line.startswith("data:") and current_event:
                events.append((current_event, json.loads(line.split(":", 1)[1].strip())))
                if current_event in ("completed", "partial", "failed"):
                    break
    names = [e for e, _ in events]
    assert names[0] == "snapshot" and names[-1] == "completed"
    completed = [d for e, d in events if e == "section_completed"]
    assert {d["section"] for d in completed} <= set(SECTIONS)
    assert completed and "payload" in completed[0]["data"]

    # LLM tokens arrive as coalesced deltas before each section completes, and the deltas
    # for a section concatenate to the exact JSON document the model produced
    deltas = [d for e, d in events if e == "section_delta"]
    assert deltas, "expected section_delta events from token streaming"
    assert any(e == "profile_delta" for e, _ in events)
    streamed: dict[str, str] = {}
    for d in deltas:
        sec = d["section"]
        streamed[sec] = ("" if d["data"]["reset"] else streamed.get(sec, "")) + d["data"]["delta"]
        assert d["data"]["chars"] == len(streamed[sec])
    order = [e for e, _ in events]
    for d in completed:
        sec = d["section"]
        document = anchor(sec, json.loads(streamed[sec]))
        payload = d["data"]["payload"]
        assert set(document) <= set(payload)
        assert all(payload[k] == v for k, v in document.items())
        first_delta = next(
            i for i, (e, x) in enumerate(events) if e == "section_delta" and x["section"] == sec
        )
        done = next(
            i for i, (e, x) in enumerate(events) if e == "section_completed" and x["section"] == sec
        )
        assert first_delta < done
    assert order.index("profile_delta") < order.index("profile_ready")

    started = [d for e, d in events if e == "section_started"]
    assert {d["section"] for d in started} == set(SECTIONS)
    assert sorted(d["data"]["worker"] for d in started) == list(range(1, len(SECTIONS) + 1))
    last_start = max(i for i, e in enumerate(order) if e == "section_started")
    first_done = min(i for i, e in enumerate(order) if e == "section_completed")
    assert last_start < first_done
    # profile_started fires the instant the run begins, which can be before this client
    # subscribed; when it is seen it must precede the first profile token
    if "profile_started" in order:
        assert order.index("profile_started") < order.index("profile_delta")

    async with client.stream("GET", acc["stream_url"], timeout=30) as resp:
        got = [line async for line in resp.aiter_lines() if line.startswith("event:")]
    assert [g.split(":", 1)[1].strip() for g in got] == ["snapshot", "completed"]


async def test_validation_and_errors(client: AsyncClient, fixture_path: Path) -> None:
    text = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")
    r = await client.post("/v1/analyses/text", json={"text": text, "sections": ["nope"]})
    assert r.status_code == 422
    files = {"file": ("cv.txt", text.encode(), "text/plain")}
    r = await client.post(
        "/v1/analyses", files=files, data={"sections": "professional_summary,bogus"}
    )
    assert r.status_code == 422 and r.json()["error"]["details"]["unknown"] == ["bogus"]
    r = await client.post("/v1/analyses/text", json={"text": text, "provider": "openai"})
    assert r.status_code == 422

    missing = "00000000-0000-0000-0000-000000000000"
    assert (await client.get(f"/v1/analyses/{missing}")).status_code == 404
    assert (await client.get(f"/v1/analyses/{missing}/stream")).status_code == 404
    assert (await client.delete(f"/v1/analyses/{missing}")).status_code == 404
    assert (await client.post(f"/v1/cvs/{missing}/analyses")).status_code == 404


async def test_delete_analysis_and_cv_cascade(client: AsyncClient, fixture_path: Path) -> None:
    text = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")
    acc = (
        await client.post(
            "/v1/analyses/text", json={"text": text, "sections": ["professional_summary"]}
        )
    ).json()
    await _wait_terminal(client, acc["analysis_id"])
    assert (await client.delete(f"/v1/analyses/{acc['analysis_id']}")).status_code == 204
    assert (await client.get(f"/v1/analyses/{acc['analysis_id']}")).status_code == 404

    acc2 = (
        await client.post(
            "/v1/analyses/text",
            json={"text": text + "\nextra", "sections": ["professional_summary"]},
        )
    ).json()
    await _wait_terminal(client, acc2["analysis_id"])
    assert (await client.delete(f"/v1/cvs/{acc2['cv_id']}")).status_code == 204
    assert (await client.get(f"/v1/analyses/{acc2['analysis_id']}")).status_code == 404


async def test_running_analysis_can_be_stopped_or_deleted(
    settings: Settings, db: Database, fixture_path: Path
) -> None:
    slow = create_app(settings.model_copy(update={"fake_delay_s": 2.0}))
    text = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")
    async with (
        LifespanManager(slow, startup_timeout=60, shutdown_timeout=30),
        AsyncClient(
            transport=ASGITransport(app=slow),
            base_url="http://test",
            headers={"X-API-Key": TEST_API_KEY},
        ) as client,
    ):
        first = (await client.post("/v1/analyses/text", json={"text": text})).json()
        r = await client.post(f"/v1/analyses/{first['analysis_id']}/cancel")
        assert r.status_code == 200
        assert r.json()["status"] == "failed" and r.json()["error"] == "Stopped by the user"
        assert not slow.state.jobs.is_running(first["analysis_id"])

        second = (await client.post("/v1/analyses/text", json={"text": text + "\nmore"})).json()
        assert (await client.delete(f"/v1/analyses/{second['analysis_id']}")).status_code == 204
        assert not slow.state.jobs.is_running(second["analysis_id"])
        assert (await client.get(f"/v1/analyses/{second['analysis_id']}")).status_code == 404

        missing = await client.post("/v1/analyses/00000000-0000-0000-0000-000000000000/cancel")
        assert missing.status_code == 404


async def test_job_description_is_stored_with_the_analysis(
    client: AsyncClient, fixture_path: Path
) -> None:
    text = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")
    r = await client.post(
        "/v1/analyses/text",
        json={"text": text, "sections": ["ats_score"], "job_description": "Senior Python dev"},
    )
    assert r.status_code == 202, r.text
    body = await _wait_terminal(client, r.json()["analysis_id"])
    assert body["status"] == "completed" and body["job_description"] == "Senior Python dev"
    assert body["result"]["ats_score"]["overall_score"] >= 0

    r = await client.post("/v1/analyses/text", json={"text": text, "job_description": "x" * 8001})
    assert r.status_code == 422


async def test_failed_profile_says_why(
    settings: Settings, db: Database, fixture_path: Path, monkeypatch
) -> None:
    from cv_agent.llm import fake

    real = fake.FakeChatModel
    monkeypatch.setattr(
        fake, "FakeChatModel", lambda **kw: real(fail_schemas={"CandidateProfile"}, **kw)
    )
    app = create_app(settings)
    text = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")
    async with (
        LifespanManager(app, startup_timeout=60, shutdown_timeout=30),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            headers={"X-API-Key": TEST_API_KEY},
        ) as client,
    ):
        acc = (await client.post("/v1/analyses/text", json={"text": text})).json()
        body = await _wait_terminal(client, acc["analysis_id"])
    assert body["status"] == "failed"
    assert body["error"].startswith("reading the CV failed: llm_provider_error")


async def test_auto_language_is_stored_as_the_cv_language(
    client: AsyncClient, fixture_path: Path
) -> None:
    text = (fixture_path / "cv_ar.txt").read_text(encoding="utf-8")
    r = await client.post("/v1/analyses/text", json={"text": text, "output_language": "auto"})
    assert r.status_code == 202, r.text
    row = (await client.get(f"/v1/analyses/{r.json()['analysis_id']}")).json()
    assert row["output_language"] == "ar"
