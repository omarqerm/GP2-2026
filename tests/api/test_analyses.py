from __future__ import annotations

import asyncio
import json
from pathlib import Path

from httpx import AsyncClient

from cv_agent.config import SECTIONS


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
    assert body["token_usage"]["totals"]["total_tokens"] == 200 * 9
    assert body["progress"] == {"completed": 8, "failed": 0, "total": 8}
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

    # second analysis on the stored CV through the cv-scoped route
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


async def test_stream_emits_progress_then_terminal(client: AsyncClient, fixture_path: Path) -> None:
    text = (fixture_path / "cv_en.txt").read_text(encoding="utf-8")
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

    # streaming a finished analysis replays snapshot + terminal immediately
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
    r = await client.post("/v1/analyses/text", json={"text": text, "provider": "anthropic"})
    assert r.status_code == 503  # no key configured in the test settings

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
