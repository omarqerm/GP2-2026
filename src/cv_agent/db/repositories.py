from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from typing import cast as typed

from sqlalchemy import cast, delete, func, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from cv_agent.db.models import Analysis, AnalysisStatus, Cv


class CvRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def get(
        self,
        cv_id: uuid.UUID,
        *,
        include_deleted: bool = False,
        owner: uuid.UUID | None = None,
    ) -> Cv | None:
        stmt = select(Cv).where(Cv.id == cv_id)
        if owner is not None:
            stmt = stmt.where(Cv.user_id == owner)
        if not include_deleted:
            stmt = stmt.where(Cv.deleted_at.is_(None))
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def get_by_hash(self, text_sha256: str, user_id: uuid.UUID | None = None) -> Cv | None:
        stmt = select(Cv).where(
            Cv.text_sha256 == text_sha256,
            Cv.user_id.is_(None) if user_id is None else Cv.user_id == user_id,
            Cv.deleted_at.is_(None),
        )
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def file_names(self, cv_ids: set[uuid.UUID]) -> dict[uuid.UUID, str | None]:
        stmt = select(Cv.id, Cv.original_filename).where(Cv.id.in_(cv_ids))
        return {cv_id: name for cv_id, name in (await self.s.execute(stmt)).all()}

    async def create(self, **fields: Any) -> Cv:
        cv = Cv(**fields)
        self.s.add(cv)
        await self.s.flush()
        return cv

    async def soft_delete(self, cv_id: uuid.UUID) -> bool:
        res = await self.s.execute(
            update(Cv)
            .where(Cv.id == cv_id, Cv.deleted_at.is_(None))
            .values(deleted_at=func.now(), raw_text="")
        )
        return bool(_rowcount(res))

    async def hard_delete(self, cv_id: uuid.UUID) -> bool:
        res = await self.s.execute(delete(Cv).where(Cv.id == cv_id))
        return bool(_rowcount(res))

    async def delete_if_unused(self, cv_id: uuid.UUID) -> None:
        """Delete the CV text once no analysis uses it any more."""
        used = select(Analysis.id).where(Analysis.cv_id == cv_id).exists()
        await self.s.execute(delete(Cv).where(Cv.id == cv_id, ~used))

    async def purge(self, *, older_than_days: int) -> int:
        """Hard-delete soft-deleted CVs and CVs older than the retention window."""
        cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
        res = await self.s.execute(
            delete(Cv).where((Cv.deleted_at.is_not(None)) | (Cv.created_at < cutoff))
        )
        return _rowcount(res)


class AnalysisRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def create(
        self,
        *,
        cv_id: uuid.UUID,
        requested_sections: list[str],
        provider: str,
        model: str,
        output_language: str,
        pipeline_version: str,
        prompt_version: str,
        job_description: str | None = None,
        user_id: uuid.UUID | None = None,
    ) -> Analysis:
        a = Analysis(
            user_id=user_id,
            job_description=job_description,
            cv_id=cv_id,
            requested_sections=list(requested_sections),
            provider=provider,
            model=model,
            output_language=output_language,
            pipeline_version=pipeline_version,
            prompt_version=prompt_version,
        )
        self.s.add(a)
        await self.s.flush()
        return a

    async def find_reusable(
        self,
        *,
        cv_id: uuid.UUID,
        requested_sections: list[str],
        provider: str,
        model: str,
        output_language: str,
        pipeline_version: str,
        prompt_version: str,
        job_description: str | None,
        user_id: uuid.UUID | None,
    ) -> Analysis | None:
        """The latest completed analysis of the same CV text with the same settings."""
        stmt = (
            select(Analysis)
            .where(
                Analysis.cv_id == cv_id,
                Analysis.status == AnalysisStatus.completed.value,
                Analysis.provider == provider,
                Analysis.model == model,
                Analysis.output_language == output_language,
                Analysis.pipeline_version == pipeline_version,
                Analysis.prompt_version == prompt_version,
                Analysis.job_description.is_not_distinct_from(job_description),
                Analysis.user_id.is_not_distinct_from(user_id),
            )
            .order_by(Analysis.created_at.desc())
            .limit(20)
        )
        wanted = sorted(requested_sections)
        for row in (await self.s.execute(stmt)).scalars():
            if sorted(row.requested_sections or []) == wanted:
                return row
        return None

    async def copy_finished(self, source: Analysis, *, requested_sections: list[str]) -> Analysis:
        """A new completed analysis that repeats a stored one, without calling the model."""
        a = Analysis(
            user_id=source.user_id,
            cv_id=source.cv_id,
            job_description=source.job_description,
            requested_sections=list(requested_sections),
            sections_completed=list(source.sections_completed or []),
            sections_failed={},
            provider=source.provider,
            model=source.model,
            output_language=source.output_language,
            pipeline_version=source.pipeline_version,
            prompt_version=source.prompt_version,
            profile=source.profile,
            result=source.result,
            token_usage={**(source.token_usage or {}), "reused_from": str(source.id)},
            duration_ms=0,
            status=AnalysisStatus.completed.value,
            started_at=func.now(),
            finished_at=func.now(),
        )
        self.s.add(a)
        await self.s.flush()
        await self.s.refresh(a)
        return a

    async def get(
        self, analysis_id: uuid.UUID, *, owner: uuid.UUID | None = None
    ) -> Analysis | None:
        stmt = select(Analysis).where(Analysis.id == analysis_id)
        if owner is not None:
            stmt = stmt.where(Analysis.user_id == owner)
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def list_page(
        self,
        *,
        cv_id: uuid.UUID | None = None,
        status: str | None = None,
        limit: int = 20,
        before: datetime | None = None,
        owner: uuid.UUID | None = None,
        since: datetime | None = None,
    ) -> list[Analysis]:
        stmt = select(Analysis).order_by(Analysis.created_at.desc(), Analysis.id.desc())
        if owner is not None:
            stmt = stmt.where(Analysis.user_id == owner)
        if since is not None:
            stmt = stmt.where(Analysis.created_at >= since)
        if cv_id is not None:
            stmt = stmt.where(Analysis.cv_id == cv_id)
        if status is not None:
            stmt = stmt.where(Analysis.status == status)
        if before is not None:
            stmt = stmt.where(Analysis.created_at < before)
        return list((await self.s.execute(stmt.limit(limit))).scalars().all())

    async def mark_running(self, analysis_id: uuid.UUID) -> None:
        await self.s.execute(
            update(Analysis)
            .where(Analysis.id == analysis_id)
            .values(
                status=AnalysisStatus.running.value,
                started_at=func.coalesce(Analysis.started_at, func.now()),
                attempts=Analysis.attempts + 1,
                error=None,
            )
        )

    async def set_profile(self, analysis_id: uuid.UUID, profile: dict[str, Any]) -> None:
        await self.s.execute(
            update(Analysis).where(Analysis.id == analysis_id).values(profile=profile)
        )

    async def add_section(self, analysis_id: uuid.UUID, name: str, payload: dict[str, Any]) -> None:
        """Atomic JSONB merge; idempotent on resume (array_remove then array_append)."""
        await self.s.execute(
            update(Analysis)
            .where(Analysis.id == analysis_id)
            .values(
                result=Analysis.result.op("||")(cast({name: payload}, JSONB)),
                sections_completed=func.array_append(
                    func.array_remove(Analysis.sections_completed, name), name
                ),
                sections_failed=Analysis.sections_failed.op("-")(name),
            )
        )

    async def add_section_failure(self, analysis_id: uuid.UUID, name: str, error: str) -> None:
        await self.s.execute(
            update(Analysis)
            .where(Analysis.id == analysis_id)
            .values(sections_failed=Analysis.sections_failed.op("||")(cast({name: error}, JSONB)))
        )

    async def finish(
        self,
        analysis_id: uuid.UUID,
        *,
        status: AnalysisStatus,
        token_usage: dict[str, Any] | None = None,
        duration_ms: int | None = None,
        error: str | None = None,
    ) -> None:
        values: dict[str, Any] = {
            "status": status.value,
            "finished_at": func.now(),
            "error": error,
        }
        if token_usage is not None:
            values["token_usage"] = token_usage
        if duration_ms is not None:
            values["duration_ms"] = duration_ms
        await self.s.execute(update(Analysis).where(Analysis.id == analysis_id).values(**values))

    async def find_unfinished(self) -> list[Analysis]:
        """Analyses left pending or running by a previous process."""
        stmt = select(Analysis).where(
            Analysis.status.in_([AnalysisStatus.pending.value, AnalysisStatus.running.value])
        )
        return list((await self.s.execute(stmt)).scalars().all())

    async def finished_before(self, cutoff: datetime, *, limit: int = 1000) -> list[uuid.UUID]:
        stmt = (
            select(Analysis.id)
            .where(Analysis.finished_at.is_not(None), Analysis.finished_at < cutoff)
            .limit(limit)
        )
        return list((await self.s.execute(stmt)).scalars().all())

    async def delete(self, analysis_id: uuid.UUID) -> bool:
        res = await self.s.execute(delete(Analysis).where(Analysis.id == analysis_id))
        return bool(_rowcount(res))

    async def ids_of_user(self, user_id: uuid.UUID) -> list[uuid.UUID]:
        stmt = select(Analysis.id).where(Analysis.user_id == user_id)
        return list((await self.s.execute(stmt)).scalars().all())


def _rowcount(res: Any) -> int:
    """Rows touched by an UPDATE/DELETE (a CursorResult; the async stubs type it as Result)."""
    return int(typed("CursorResult[Any]", res).rowcount or 0)
