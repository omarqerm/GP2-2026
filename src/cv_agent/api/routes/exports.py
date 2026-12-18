from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from sqlalchemy import select

from cv_agent.api.deps import HrDep, PrincipalDep, SessionDep
from cv_agent.api.schemas.analyses import AnalysisOut
from cv_agent.api.schemas.common import ERROR_RESPONSES
from cv_agent.db.models import Cv
from cv_agent.db.repositories import AnalysisRepository
from cv_agent.errors import NotFoundError
from cv_agent.exporting import CANDIDATE_COLUMNS, analysis_csv, candidate_row, to_csv

router = APIRouter(tags=["export"], responses=ERROR_RESPONSES)

ExportFormat = Literal["csv", "json"]


def _download(body: bytes, filename: str, media_type: str) -> Response:
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/analyses/export",
    summary="Export candidates as CSV or JSON (HR managers and admins)",
    response_class=Response,
)
async def export_candidates(
    session: SessionDep,
    principal: HrDep,
    format: Annotated[ExportFormat, Query()] = "csv",
    status: Annotated[str | None, Query()] = None,
    days: Annotated[int | None, Query(ge=1, le=3650)] = None,
    limit: Annotated[int, Query(ge=1, le=5000)] = 1000,
) -> Response:
    since = datetime.now(UTC) - timedelta(days=days) if days else None
    rows = await AnalysisRepository(session).list_page(
        status=status, limit=limit, owner=principal.owner_filter, since=since
    )
    cv_ids = {r.cv_id for r in rows}
    names: dict[uuid.UUID, str | None] = {}
    if cv_ids:
        found = await session.execute(select(Cv.id, Cv.original_filename).where(Cv.id.in_(cv_ids)))
        names = {cv_id: name for cv_id, name in found.all()}
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    if format == "json":
        payload = [
            {
                "candidate": candidate_row(r, names.get(r.cv_id)),
                "analysis": AnalysisOut.model_validate(r).model_dump(mode="json"),
            }
            for r in rows
        ]
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        return _download(body, f"candidates-{stamp}.json", "application/json")
    table = [candidate_row(r, names.get(r.cv_id)) for r in rows]
    return _download(
        to_csv(table, CANDIDATE_COLUMNS), f"candidates-{stamp}.csv", "text/csv; charset=utf-8"
    )


@router.get(
    "/analyses/{analysis_id}/export",
    summary="Download one analysis as JSON or CSV",
    response_class=Response,
)
async def export_analysis(
    session: SessionDep,
    principal: PrincipalDep,
    analysis_id: uuid.UUID,
    format: Annotated[ExportFormat, Query()] = "json",
) -> Response:
    row = await AnalysisRepository(session).get(analysis_id, owner=principal.owner_filter)
    if row is None:
        raise NotFoundError("Analysis not found")
    name = f"analysis-{str(row.id)[:8]}"
    if format == "csv":
        return _download(analysis_csv(row), f"{name}.csv", "text/csv; charset=utf-8")
    body = json.dumps(
        AnalysisOut.model_validate(row).model_dump(mode="json"), ensure_ascii=False, indent=2
    ).encode("utf-8")
    return _download(body, f"{name}.json", "application/json")
