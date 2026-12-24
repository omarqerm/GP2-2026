from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status
from sqlalchemy import select

from cv_agent.api.deps import AdminDep, SessionDep, SignedInDep
from cv_agent.api.ratelimit import limiter
from cv_agent.api.schemas.common import ERROR_RESPONSES
from cv_agent.api.schemas.problem_reports import (
    ProblemReportAdminOut,
    ProblemReportIn,
    ProblemReportOut,
    ProblemReportUpdateIn,
)
from cv_agent.db.models import ProblemReport
from cv_agent.errors import NotFoundError

router = APIRouter(tags=["problem reports"], responses=ERROR_RESPONSES)


@router.post(
    "/problem-reports",
    status_code=status.HTTP_201_CREATED,
    response_model=ProblemReportOut,
    summary="Tell the CV Insight team about a problem",
)
@limiter.limit("20/hour")
async def send_report(
    request: Request,
    response: Response,
    session: SessionDep,
    principal: SignedInDep,
    body: ProblemReportIn,
) -> ProblemReportOut:
    row = ProblemReport(user_id=principal.user_id, topic=body.topic, message=body.message)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return ProblemReportOut.model_validate(row)


@router.get(
    "/problem-reports",
    response_model=list[ProblemReportOut],
    summary="The problem reports you sent",
)
async def my_reports(session: SessionDep, principal: SignedInDep) -> list[ProblemReportOut]:
    rows = await session.scalars(
        select(ProblemReport)
        .where(ProblemReport.user_id == principal.user_id)
        .order_by(ProblemReport.created_at.desc())
        .limit(20)
    )
    return [ProblemReportOut.model_validate(r) for r in rows]


@router.get(
    "/admin/problem-reports",
    response_model=list[ProblemReportAdminOut],
    summary="Every problem report, unresolved ones first",
)
async def all_reports(
    session: SessionDep, _: AdminDep, limit: Annotated[int, Query(ge=1, le=500)] = 100
) -> list[ProblemReportAdminOut]:
    rows = await session.scalars(
        select(ProblemReport)
        .order_by(ProblemReport.resolved_at.is_not(None), ProblemReport.created_at.desc())
        .limit(limit)
    )
    return [ProblemReportAdminOut.model_validate(r) for r in rows]


@router.patch(
    "/admin/problem-reports/{report_id}",
    response_model=ProblemReportAdminOut,
    summary="Mark a problem report as resolved, or open it again",
)
async def update_report(
    session: SessionDep, _: AdminDep, report_id: uuid.UUID, body: ProblemReportUpdateIn
) -> ProblemReportAdminOut:
    row = await session.get(ProblemReport, report_id)
    if row is None:
        raise NotFoundError("Report not found")
    row.resolved_at = datetime.now(UTC) if body.resolved else None
    await session.commit()
    await session.refresh(row)
    return ProblemReportAdminOut.model_validate(row)
