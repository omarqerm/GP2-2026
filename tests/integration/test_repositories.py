from __future__ import annotations

import uuid

from cv_agent.db.engine import Database
from cv_agent.db.models import AnalysisStatus
from cv_agent.db.repositories import AnalysisRepository, CvRepository


async def _make_cv(db: Database, sha: str = "a" * 64) -> uuid.UUID:
    async with db.session() as s:
        cv = await CvRepository(s).create(
            text_sha256=sha,
            original_filename="cv.pdf",
            content_type="application/pdf",
            size_bytes=1234,
            file_data=b"%PDF-1.4 fake",
            raw_text="Jane Doe, software engineer",
            char_count=27,
            page_count=1,
            detected_script="latin",
            extraction_quality="good",
        )
        return cv.id


async def test_cv_create_lookup_and_soft_delete(db: Database) -> None:
    cv_id = await _make_cv(db)
    async with db.session() as s:
        repo = CvRepository(s)
        assert (await repo.get(cv_id)) is not None
        assert (await repo.get_by_hash("a" * 64)).id == cv_id
        with_file = await repo.get_with_file(cv_id)
        assert with_file is not None and with_file.file_data == b"%PDF-1.4 fake"
        assert await repo.soft_delete(cv_id) is True
    async with db.session() as s:
        repo = CvRepository(s)
        assert await repo.get(cv_id) is None
        assert await repo.get_by_hash("a" * 64) is None
        hidden = await repo.get(cv_id, include_deleted=True)
        assert hidden is not None and hidden.raw_text == ""


async def test_analysis_lifecycle_is_atomic_and_idempotent(db: Database) -> None:
    cv_id = await _make_cv(db, sha="b" * 64)
    async with db.session() as s:
        a = await AnalysisRepository(s).create(
            cv_id=cv_id,
            requested_sections=["professional_summary", "career_fields"],
            provider="fake",
            model="fake-v1",
            output_language="en",
            pipeline_version="1",
            prompt_version="1",
        )
        aid = a.id

    async with db.session() as s:
        repo = AnalysisRepository(s)
        await repo.mark_running(aid)
        await repo.set_profile(aid, {"headline": "Engineer"})
        await repo.add_section_failure(aid, "career_fields", "timeout")
        await repo.add_section(aid, "professional_summary", {"summary": "x"})
        await repo.add_section(aid, "professional_summary", {"summary": "y"})  # resume: overwrite
        await repo.add_section(aid, "career_fields", {"best_fit": "Data"})  # clears failure

    async with db.session() as s:
        repo = AnalysisRepository(s)
        row = await repo.get(aid)
        assert row is not None
        assert row.status == AnalysisStatus.running
        assert row.attempts == 1 and row.started_at is not None
        assert row.profile == {"headline": "Engineer"}
        assert row.result == {
            "professional_summary": {"summary": "y"},
            "career_fields": {"best_fit": "Data"},
        }
        assert row.sections_completed == ["professional_summary", "career_fields"]
        assert row.sections_failed == {}
        assert [x.id for x in await repo.find_unfinished()] == [aid]
        await repo.finish(
            aid, status=AnalysisStatus.completed, token_usage={"total": 10}, duration_ms=50
        )

    async with db.session() as s:
        repo = AnalysisRepository(s)
        row = await repo.get(aid)
        assert row is not None and row.status == "completed" and row.finished_at is not None
        assert row.token_usage == {"total": 10} and row.duration_ms == 50
        assert await repo.find_unfinished() == []
        listed = await repo.list_page(cv_id=cv_id)
        assert [x.id for x in listed] == [aid]
        assert await repo.delete(aid) is True
        assert await repo.get(aid) is None


async def test_deleting_cv_cascades_to_analyses(db: Database) -> None:
    cv_id = await _make_cv(db, sha="c" * 64)
    async with db.session() as s:
        a = await AnalysisRepository(s).create(
            cv_id=cv_id,
            requested_sections=["professional_summary"],
            provider="fake",
            model="fake-v1",
            output_language="en",
            pipeline_version="1",
            prompt_version="1",
        )
        aid = a.id
    async with db.session() as s:
        assert await CvRepository(s).hard_delete(cv_id) is True
    async with db.session() as s:
        assert await AnalysisRepository(s).get(aid) is None
