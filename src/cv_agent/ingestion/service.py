from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from cv_agent.config import Settings
from cv_agent.db.models import Cv
from cv_agent.db.repositories import CvRepository
from cv_agent.errors import (
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
    ValidationFailedError,
)
from cv_agent.ingestion import extractors, normalize, tempstore

log = logging.getLogger(__name__)
EXTRACT_TIMEOUT_S = 180


@dataclass
class IngestResult:
    cv: Cv
    deduplicated: bool


async def ingest_bytes(
    session: AsyncSession,
    settings: Settings,
    *,
    data: bytes,
    filename: str | None,
    declared_type: str | None,
    user_id: uuid.UUID | None = None,
) -> IngestResult:
    if len(data) > settings.max_upload_bytes:
        raise PayloadTooLargeError(
            f"File exceeds {settings.max_upload_mb} MB",
            details={"limit_mb": settings.max_upload_mb},
        )
    if not data:
        raise ValidationFailedError("Uploaded file is empty", code="empty_file")

    kind = extractors.sniff_kind(data, filename, declared_type)
    try:
        doc = await asyncio.wait_for(
            asyncio.to_thread(extract_from_temp_file, data, kind, settings),
            timeout=EXTRACT_TIMEOUT_S,
        )
    except UnsupportedMediaTypeError:
        raise
    except TimeoutError as exc:
        raise ValidationFailedError(
            "Text extraction timed out; the file may be malformed", code="extraction_timeout"
        ) from exc
    except Exception as exc:
        log.warning("extraction failed", extra={"kind": kind, "error": str(exc)[:200]})
        raise ValidationFailedError(
            f"Could not read the {kind.upper()} file", code="extraction_failed"
        ) from exc

    return await _store(
        session,
        settings,
        text=doc.text,
        page_count=doc.page_count,
        notes=doc.notes,
        filename=filename,
        content_type=doc.content_type,
        size_bytes=len(data),
        user_id=user_id,
    )


def extract_from_temp_file(
    data: bytes, kind: extractors.Kind, settings: Settings
) -> extractors.ExtractedDocument:
    with tempstore.temporary_upload(data, f".{kind}", settings.upload_tmp_dir) as path:
        return extractors.extract(
            path, kind, soffice=settings.libreoffice_path, tesseract=settings.tesseract_path
        )


async def ingest_text(
    session: AsyncSession,
    settings: Settings,
    *,
    text: str,
    filename: str | None = None,
    user_id: uuid.UUID | None = None,
) -> IngestResult:
    raw = text.encode("utf-8")
    if len(raw) > settings.max_upload_bytes:
        raise PayloadTooLargeError(f"Text exceeds {settings.max_upload_mb} MB")
    return await _store(
        session,
        settings,
        text=text,
        page_count=None,
        notes=[],
        filename=filename,
        content_type="text/plain",
        size_bytes=len(raw),
        user_id=user_id,
    )


async def _store(
    session: AsyncSession,
    settings: Settings,
    *,
    text: str,
    page_count: int | None,
    notes: list[str],
    filename: str | None,
    content_type: str,
    size_bytes: int,
    user_id: uuid.UUID | None,
) -> IngestResult:
    clean = normalize.normalize_text(text)
    clean, truncated = normalize.truncate(clean, settings.max_cv_chars)
    quality, quality_notes = normalize.assess_quality(clean, page_count=page_count)
    all_notes = [*notes, *quality_notes]
    if truncated:
        all_notes.append(f"text truncated to {settings.max_cv_chars} characters")
    if quality == "empty":
        raise ValidationFailedError(
            "No readable text found in the document. Scanned PDFs need Tesseract OCR "
            "installed on the server; otherwise upload a text-based PDF, a DOCX, or paste "
            "the text.",
            code="no_text",
            details={"notes": all_notes},
        )

    repo = CvRepository(session)
    sha = normalize.sha256_text(clean)
    existing = await repo.get_by_hash(sha, user_id)
    if existing is not None:
        return IngestResult(cv=existing, deduplicated=True)

    cv = await repo.create(
        user_id=user_id,
        text_sha256=sha,
        original_filename=(filename or None) and filename[:255],
        content_type=content_type,
        size_bytes=size_bytes,
        raw_text=clean,
        char_count=len(clean),
        page_count=page_count,
        detected_script=normalize.detect_script(clean),
        extraction_quality=quality,
        extraction_notes="; ".join(all_notes) or None,
        truncated=truncated,
    )
    log.info(
        "cv ingested",
        extra={
            "cv_id": str(cv.id),
            "content_type": content_type,
            "chars": cv.char_count,
            "script": cv.detected_script,
            "quality": quality,
        },
    )
    return IngestResult(cv=cv, deduplicated=False)
