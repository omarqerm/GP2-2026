"""Startup recovery: analyses left running by a dead process are resumed or abandoned."""

from __future__ import annotations

import asyncio
import uuid

from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update

from cv_agent.config import Settings
from cv_agent.db.engine import Database
from cv_agent.db.models import Analysis
from cv_agent.db.repositories import AnalysisRepository, CvRepository
from cv_agent.main import create_app
from tests.conftest import TEST_API_KEY


async def _seed(db: Database, *, attempts: int) -> uuid.UUID:
    async with db.session() as s:
        cv = await CvRepository(s).create(
            text_sha256=uuid.uuid4().hex * 2,
            original_filename="cv.txt",
            content_type="text/plain",
            size_bytes=100,
            raw_text="Jane Doe, senior software engineer with seven years of Python experience "
            * 5,
            char_count=400,
            detected_script="latin",
            extraction_quality="good",
        )
        a = await AnalysisRepository(s).create(
            cv_id=cv.id,
            requested_sections=["professional_summary"],
            provider="fake",
            model="fake-v1",
            output_language="en",
            pipeline_version="1",
            prompt_version="1",
        )
        await s.execute(
            update(Analysis).where(Analysis.id == a.id).values(status="running", attempts=attempts)
        )
        return a.id


async def test_recovery_resumes_and_abandons(settings: Settings, db: Database) -> None:
    resumable = await _seed(db, attempts=1)
    abandoned = await _seed(db, attempts=settings.job_max_attempts)

    app = create_app(settings.model_copy(update={"resume_unfinished": True}))
    async with (
        LifespanManager(app, startup_timeout=60, shutdown_timeout=30),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            headers={"X-API-Key": TEST_API_KEY},
        ) as client,
    ):
        for _ in range(100):
            r = await client.get(f"/v1/analyses/{resumable}")
            if r.json()["status"] in ("completed", "partial", "failed"):
                break
            await asyncio.sleep(0.2)
        body = r.json()
        assert body["status"] == "completed" and body["attempts"] == 2
        gone = (await client.get(f"/v1/analyses/{abandoned}")).json()
        assert gone["status"] == "failed" and "abandoned" in gone["error"]


async def test_unfinished_runs_are_marked_interrupted_by_default(
    settings: Settings, db: Database
) -> None:
    stuck = await _seed(db, attempts=1)
    app = create_app(settings)
    async with (
        LifespanManager(app, startup_timeout=60, shutdown_timeout=30),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            headers={"X-API-Key": TEST_API_KEY},
        ) as client,
    ):
        body = (await client.get(f"/v1/analyses/{stuck}")).json()
        assert body["status"] == "failed" and "Interrupted" in body["error"]
        assert (await client.delete(f"/v1/analyses/{stuck}")).status_code == 204
