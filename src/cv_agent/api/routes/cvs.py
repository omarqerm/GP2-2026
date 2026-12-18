from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Query, Request, UploadFile, status
from fastapi.responses import Response

from cv_agent.api.deps import PrincipalDep, SessionDep, SettingsDep
from cv_agent.api.schemas.common import ERROR_RESPONSES
from cv_agent.api.schemas.cvs import CvCreated, CvOut, CvTextIn
from cv_agent.db.models import Cv
from cv_agent.db.repositories import CvRepository
from cv_agent.errors import NotFoundError, PayloadTooLargeError
from cv_agent.ingestion.service import ingest_bytes, ingest_text

router = APIRouter(prefix="/cvs", tags=["cvs"], responses=ERROR_RESPONSES)
_CHUNK = 1024 * 1024


async def read_upload_limited(file: UploadFile, limit: int) -> bytes:
    """Read an upload in chunks and stop as soon as it exceeds the limit."""
    buf = bytearray()
    while chunk := await file.read(_CHUNK):
        buf.extend(chunk)
        if len(buf) > limit:
            raise PayloadTooLargeError(
                f"File exceeds {limit // (1024 * 1024)} MB",
                details={"limit_bytes": limit},
            )
    return bytes(buf)


def cv_to_out(cv: Cv, *, include_text: bool = False) -> CvOut:
    out = CvOut.model_validate(cv)
    if include_text:
        out.text = cv.raw_text
    return out


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=CvCreated,
    summary="Upload a CV file (PDF, DOC, DOCX, TXT, Markdown)",
)
async def upload_cv(
    session: SessionDep,
    settings: SettingsDep,
    principal: PrincipalDep,
    file: Annotated[UploadFile, File(description="The CV file")],
) -> CvCreated:
    data = await read_upload_limited(file, settings.max_upload_bytes)
    result = await ingest_bytes(
        session,
        settings,
        data=data,
        filename=file.filename,
        declared_type=file.content_type,
        user_id=principal.user_id,
    )
    return CvCreated(**cv_to_out(result.cv).model_dump(), deduplicated=result.deduplicated)


@router.post(
    "/text",
    status_code=status.HTTP_201_CREATED,
    response_model=CvCreated,
    summary="Submit CV text as JSON",
)
async def submit_cv_text(
    session: SessionDep, settings: SettingsDep, principal: PrincipalDep, body: CvTextIn
) -> CvCreated:
    result = await ingest_text(
        session, settings, text=body.text, filename=body.filename, user_id=principal.user_id
    )
    return CvCreated(**cv_to_out(result.cv).model_dump(), deduplicated=result.deduplicated)


@router.get("/{cv_id}", response_model=CvOut, summary="Get CV metadata (optionally with text)")
async def get_cv(
    session: SessionDep,
    principal: PrincipalDep,
    cv_id: uuid.UUID,
    include_text: Annotated[bool, Query()] = False,
) -> CvOut:
    cv = await CvRepository(session).get(cv_id, owner=principal.owner_filter)
    if cv is None:
        raise NotFoundError("CV not found")
    return cv_to_out(cv, include_text=include_text)


@router.delete(
    "/{cv_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a CV, its analyses and their checkpoints",
)
async def delete_cv(
    request: Request, session: SessionDep, principal: PrincipalDep, cv_id: uuid.UUID
) -> Response:
    repo = CvRepository(session)
    cv = await repo.get(cv_id, include_deleted=True, owner=principal.owner_filter)
    if cv is None:
        raise NotFoundError("CV not found")
    analysis_ids = [a.id for a in cv.analyses] if cv.analyses else []
    await repo.hard_delete(cv_id)
    cleaner = getattr(request.app.state, "delete_checkpoints", None)
    if cleaner and analysis_ids:
        await cleaner(analysis_ids)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
