from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient

from cv_agent.config import Settings
from cv_agent.ingestion.extractors import find_soffice


def _upload(path: Path, content_type: str | None = None) -> dict:
    return {"file": (path.name, path.read_bytes(), content_type or "application/octet-stream")}


async def test_upload_pdf_then_get_and_delete(client: AsyncClient, fixture_path: Path) -> None:
    r = await client.post("/v1/cvs", files=_upload(fixture_path / "cv_en.pdf", "application/pdf"))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["content_type"] == "application/pdf"
    assert body["detected_script"] == "latin" and body["extraction_quality"] == "good"
    assert body["page_count"] == 1 and body["deduplicated"] is False and body["text"] is None
    cv_id = body["id"]

    r = await client.get(f"/v1/cvs/{cv_id}")
    assert r.status_code == 200 and r.json()["text"] is None
    r = await client.get(f"/v1/cvs/{cv_id}", params={"include_text": "true"})
    assert "Nimbus HR Systems" in r.json()["text"]

    r = await client.delete(f"/v1/cvs/{cv_id}")
    assert r.status_code == 204
    assert (await client.get(f"/v1/cvs/{cv_id}")).status_code == 404
    assert (await client.delete(f"/v1/cvs/{cv_id}")).status_code == 404


async def test_upload_is_deduplicated_by_text(client: AsyncClient, fixture_path: Path) -> None:
    first = await client.post("/v1/cvs", files=_upload(fixture_path / "cv_en.docx"))
    second = await client.post("/v1/cvs", files=_upload(fixture_path / "cv_en.docx"))
    assert first.status_code == 201 and second.status_code == 201
    assert second.json()["id"] == first.json()["id"] and second.json()["deduplicated"] is True


async def test_arabic_docx_and_text(client: AsyncClient, fixture_path: Path) -> None:
    r = await client.post("/v1/cvs", files=_upload(fixture_path / "cv_ar.docx"))
    assert r.status_code == 201 and r.json()["detected_script"] == "arabic"
    text = (fixture_path / "cv_ar.txt").read_text(encoding="utf-8")
    r = await client.post("/v1/cvs/text", json={"text": text, "filename": "cv_ar.txt"})
    assert r.status_code == 201
    assert r.json()["detected_script"] == "arabic" and r.json()["content_type"] == "text/plain"


async def test_rejections(client: AsyncClient, fixture_path: Path) -> None:
    r = await client.post("/v1/cvs", files=_upload(fixture_path / "legacy.doc"))
    assert r.status_code in (415, 422)

    r = await client.post("/v1/cvs", files=_upload(fixture_path / "binary.bin"))
    assert r.status_code == 415

    r = await client.post("/v1/cvs", files=_upload(fixture_path / "blank.pdf", "application/pdf"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "no_text"

    big = {"file": ("big.txt", b"a" * (1024 * 1024 + 10), "text/plain")}
    r = await client.post("/v1/cvs", files=big)
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"

    r = await client.post("/v1/cvs", files={"file": ("empty.txt", b"", "text/plain")})
    assert r.status_code in (415, 422)


async def test_short_text_is_flagged_low_quality(client: AsyncClient) -> None:
    r = await client.post("/v1/cvs/text", json={"text": "Jane Doe, engineer. " * 3})
    assert r.status_code == 201
    assert r.json()["extraction_quality"] == "low"
    assert "short" in (r.json()["extraction_notes"] or "")


def _leftovers(folder: Path) -> list[Path] | None:
    return list(folder.iterdir()) if folder.is_dir() else None


async def test_uploaded_file_is_deleted_after_reading(
    client: AsyncClient, fixture_path: Path, settings: Settings
) -> None:
    r = await client.post("/v1/cvs", files=_upload(fixture_path / "cv_en.pdf", "application/pdf"))
    assert r.status_code == 201
    upload_dir = Path(settings.upload_tmp_dir or "")
    assert _leftovers(upload_dir) == []

    r = await client.post("/v1/cvs", files=_upload(fixture_path / "blank.pdf", "application/pdf"))
    assert r.status_code == 422
    assert _leftovers(upload_dir) == []


@pytest.mark.skipif(find_soffice() is None, reason="LibreOffice not installed")
async def test_doc_upload_is_converted(client: AsyncClient, fixture_path: Path) -> None:
    r = await client.post("/v1/cvs", files=_upload(fixture_path / "cv_en.doc"))
    assert r.status_code == 201, r.text
    assert r.json()["content_type"] == "application/msword"
