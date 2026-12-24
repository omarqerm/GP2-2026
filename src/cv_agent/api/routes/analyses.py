from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from cv_agent import PIPELINE_VERSION
from cv_agent.accounts import Principal
from cv_agent.api.deps import PrincipalDep, SessionDep, SettingsDep
from cv_agent.api.ratelimit import analyses_limit, limiter
from cv_agent.api.routes.cvs import read_upload_limited
from cv_agent.api.schemas.analyses import (
    AnalysisAccepted,
    AnalysisList,
    AnalysisOptions,
    AnalysisOut,
    AnalysisTextIn,
)
from cv_agent.api.schemas.common import ERROR_RESPONSES
from cv_agent.config import SECTIONS, Settings, default_sections_for, sections_for
from cv_agent.db.models import TERMINAL_STATUSES, Analysis, Cv
from cv_agent.db.repositories import AnalysisRepository, CvRepository
from cv_agent.errors import NotFoundError, ValidationFailedError
from cv_agent.ingestion.normalize import main_language
from cv_agent.ingestion.service import ingest_bytes, ingest_text
from cv_agent.jobs.manager import STOPPED
from cv_agent.llm.prompts.base import PROMPT_VERSION

router = APIRouter(tags=["analyses"], responses=ERROR_RESPONSES)
log = logging.getLogger(__name__)


def _parse_sections(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    items = [s.strip() for s in raw.split(",") if s.strip()]
    bad = [s for s in items if s not in SECTIONS]
    if bad:
        raise ValidationFailedError(
            "Unknown section name(s)", details={"unknown": bad, "allowed": list(SECTIONS)}
        )
    return items


async def _create_and_start(
    request: Request,
    session: AsyncSession,
    settings: Settings,
    *,
    cv: Cv,
    options: AnalysisOptions,
    principal: Principal,
) -> Analysis:
    provider = options.provider or settings.llm_provider.value
    # resolve the model name through the registry so misconfiguration fails here, not in the job
    graph_for = request.app.state.graph_for
    graph_for(provider, options.model)
    model_name = request.app.state.model_name_for(provider, options.model)

    role = principal.role.value
    sections = list(options.sections or default_sections_for(role))
    blocked = [s for s in sections if s not in sections_for(role)]
    if blocked:
        raise ValidationFailedError(
            "These sections are not available for your account type",
            details={"not_allowed": blocked, "allowed": list(sections_for(role))},
        )

    language = options.output_language or settings.output_language
    if language == "auto":  # stored as the real language, so the page knows how to show it
        language = main_language(cv.raw_text)

    repo = AnalysisRepository(session)
    key: dict[str, Any] = {
        "cv_id": cv.id,
        "requested_sections": sections,
        "provider": provider,
        "model": model_name,
        "output_language": language,
        "pipeline_version": PIPELINE_VERSION,
        "prompt_version": PROMPT_VERSION,
        "job_description": (options.job_description or "").strip() or None,
        "user_id": principal.user_id,
    }
    if settings.reuse_results and not options.fresh:
        previous = await repo.find_reusable(**key)
        if previous is not None:
            copy = await repo.copy_finished(previous, requested_sections=sections)
            await session.commit()
            return copy
    analysis = await repo.create(**key)
    await session.commit()  # the background task reads through its own connection
    request.app.state.jobs.start(analysis.id)
    return analysis


async def _require_owned(
    session: AsyncSession, principal: Principal, analysis_id: uuid.UUID
) -> Analysis:
    row = await AnalysisRepository(session).get(analysis_id, owner=principal.owner_filter)
    if row is None:
        raise NotFoundError("Analysis not found")
    return row


def _accepted(analysis: Analysis, *, deduplicated: bool | None = None) -> AnalysisAccepted:
    return AnalysisAccepted(
        reused="reused_from" in (analysis.token_usage or {}),
        analysis_id=analysis.id,
        cv_id=analysis.cv_id,
        status=analysis.status,
        poll_url=f"/v1/analyses/{analysis.id}",
        stream_url=f"/v1/analyses/{analysis.id}/stream",
        cv_deduplicated=deduplicated,
    )


def _accepted_response(response: Response, analysis: Analysis) -> None:
    response.headers["Location"] = f"/v1/analyses/{analysis.id}"


@router.post(
    "/cvs/{cv_id}/analyses",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=AnalysisAccepted,
    summary="Start an analysis of a stored CV",
)
@limiter.limit(analyses_limit)
async def start_analysis(
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    principal: PrincipalDep,
    cv_id: uuid.UUID,
    options: AnalysisOptions | None = None,
) -> AnalysisAccepted:
    cv = await CvRepository(session).get(cv_id, owner=principal.owner_filter)
    if cv is None:
        raise NotFoundError("CV not found")
    analysis = await _create_and_start(
        request,
        session,
        settings,
        cv=cv,
        options=options or AnalysisOptions(),
        principal=principal,
    )
    _accepted_response(response, analysis)
    return _accepted(analysis)


@router.post(
    "/analyses",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=AnalysisAccepted,
    summary="Upload a CV file and start its analysis in one call",
)
@limiter.limit(analyses_limit)
async def upload_and_analyze(
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    principal: PrincipalDep,
    file: Annotated[UploadFile, File()],
    sections: Annotated[str | None, Form(description="Comma-separated subset of sections")] = None,
    output_language: Annotated[str | None, Form()] = None,
    provider: Annotated[str | None, Form()] = None,
    model: Annotated[str | None, Form()] = None,
    job_description: Annotated[
        str | None, Form(description="Optional job posting for the ATS match score")
    ] = None,
    fresh: Annotated[bool, Form(description="Run again even if a stored result exists")] = False,
) -> AnalysisAccepted:
    options = AnalysisOptions.model_validate(
        {
            "sections": _parse_sections(sections),
            "output_language": output_language or None,
            "provider": provider or None,
            "model": model or None,
            "job_description": job_description or None,
            "fresh": fresh,
        }
    )
    data = await read_upload_limited(file, settings.max_upload_bytes)
    ingested = await ingest_bytes(
        session,
        settings,
        data=data,
        filename=file.filename,
        declared_type=file.content_type,
        user_id=principal.user_id,
    )
    analysis = await _create_and_start(
        request, session, settings, cv=ingested.cv, options=options, principal=principal
    )
    _accepted_response(response, analysis)
    return _accepted(analysis, deduplicated=ingested.deduplicated)


@router.post(
    "/analyses/text",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=AnalysisAccepted,
    summary="Submit CV text and start its analysis in one call",
)
@limiter.limit(analyses_limit)
async def text_and_analyze(
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    principal: PrincipalDep,
    body: AnalysisTextIn,
) -> AnalysisAccepted:
    ingested = await ingest_text(
        session, settings, text=body.text, filename=body.filename, user_id=principal.user_id
    )
    analysis = await _create_and_start(
        request, session, settings, cv=ingested.cv, options=body, principal=principal
    )
    _accepted_response(response, analysis)
    return _accepted(analysis, deduplicated=ingested.deduplicated)


@router.get("/analyses", response_model=AnalysisList, summary="List analyses, newest first")
async def list_analyses(
    session: SessionDep,
    principal: PrincipalDep,
    cv_id: Annotated[uuid.UUID | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: Annotated[str | None, Query(description="created_at of the last item seen")] = None,
) -> AnalysisList:
    before = None
    if cursor:
        try:
            before = datetime.fromisoformat(cursor)
        except ValueError as exc:
            raise ValidationFailedError("cursor must be an ISO-8601 timestamp") from exc
    rows = await AnalysisRepository(session).list_page(
        cv_id=cv_id,
        status=status_filter,
        limit=limit + 1,
        before=before,
        owner=principal.owner_filter,
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    names = await CvRepository(session).file_names({r.cv_id for r in rows})
    items = [AnalysisOut.model_validate(r) for r in rows]
    for item in items:
        item.file_name = names.get(item.cv_id)
    return AnalysisList(
        items=items,
        next_cursor=rows[-1].created_at.isoformat() if has_more and rows else None,
    )


@router.get(
    "/analyses/{analysis_id}", response_model=AnalysisOut, summary="Get analysis status and results"
)
async def get_analysis(
    session: SessionDep, principal: PrincipalDep, analysis_id: uuid.UUID
) -> AnalysisOut:
    row = await AnalysisRepository(session).get(analysis_id, owner=principal.owner_filter)
    if row is None:
        raise NotFoundError("Analysis not found")
    return AnalysisOut.model_validate(row)


@router.delete(
    "/analyses/{analysis_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an analysis, and the CV text when this was its last analysis",
)
async def delete_analysis(
    request: Request, session: SessionDep, principal: PrincipalDep, analysis_id: uuid.UUID
) -> Response:
    row = await _require_owned(session, principal, analysis_id)
    await request.app.state.jobs.cancel(analysis_id)
    deleted = await AnalysisRepository(session).delete(analysis_id)
    if not deleted:
        raise NotFoundError("Analysis not found")
    await CvRepository(session).delete_if_unused(row.cv_id)
    await request.app.state.delete_checkpoints([str(analysis_id)])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/analyses/{analysis_id}/cancel",
    response_model=AnalysisOut,
    summary="Stop a running analysis; sections already written are kept",
)
async def cancel_analysis(
    request: Request, session: SessionDep, principal: PrincipalDep, analysis_id: uuid.UUID
) -> AnalysisOut:
    await _require_owned(session, principal, analysis_id)
    if not await request.app.state.jobs.stop(request.app.state.db, analysis_id, STOPPED):
        raise NotFoundError("Analysis not found")
    session.expire_all()
    row = await AnalysisRepository(session).get(analysis_id)
    if row is None:
        raise NotFoundError("Analysis not found")
    return AnalysisOut.model_validate(row)


@router.get(
    "/analyses/{analysis_id}/stream",
    summary="Server-Sent Events: progress of an analysis",
    response_class=EventSourceResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "SSE stream"}},
)
async def stream_analysis(
    request: Request, session: SessionDep, principal: PrincipalDep, analysis_id: uuid.UUID
) -> EventSourceResponse:
    repo = AnalysisRepository(session)
    row = await repo.get(analysis_id, owner=principal.owner_filter)
    if row is None:
        raise NotFoundError("Analysis not found")
    jobs = request.app.state.jobs
    db = request.app.state.db

    def snapshot(r: Analysis) -> dict[str, Any]:
        return {
            "analysis_id": str(r.id),
            "type": "snapshot",
            "data": {
                "status": r.status,
                "sections_completed": list(r.sections_completed or []),
                "sections_failed": r.sections_failed or {},
                "requested_sections": list(r.requested_sections or []),
                "ahead": jobs.ahead(r.id),
            },
        }

    async def generator():
        yield {"event": "snapshot", "data": json.dumps(snapshot(row), ensure_ascii=False)}
        if row.status in TERMINAL_STATUSES:
            yield {
                "event": row.status,
                "data": json.dumps({"analysis_id": str(row.id), "type": row.status}),
            }
            return

        q = jobs.subscribe(analysis_id)
        try:
            # the run may have finished between the snapshot and the subscription
            async with db.session() as s:
                fresh = await AnalysisRepository(s).get(analysis_id)
            if fresh is not None and fresh.status in TERMINAL_STATUSES:
                yield {
                    "event": fresh.status,
                    "data": json.dumps({"analysis_id": str(fresh.id), "type": fresh.status}),
                }
                return
            while True:
                try:
                    evt = await asyncio.wait_for(q.get(), timeout=120)
                except TimeoutError:
                    # no progress for two minutes: check the row instead of hanging forever
                    async with db.session() as s:
                        current = await AnalysisRepository(s).get(analysis_id)
                    if (
                        current is None
                        or current.status in TERMINAL_STATUSES
                        or not jobs.is_running(analysis_id)
                    ):
                        final = current.status if current else "failed"
                        yield {
                            "event": final,
                            "data": json.dumps({"analysis_id": str(analysis_id), "type": final}),
                        }
                        return
                    continue
                yield {"event": evt["type"], "data": json.dumps(evt, ensure_ascii=False)}
                if evt["type"] in ("completed", "partial", "failed"):
                    return
        finally:
            jobs.unsubscribe(analysis_id, q)

    return EventSourceResponse(generator(), ping=15)
