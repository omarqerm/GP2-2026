from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from cv_agent.api.schemas.common import ORMModel


class CvOut(ORMModel):
    id: uuid.UUID
    original_filename: str | None
    content_type: str
    size_bytes: int
    char_count: int
    page_count: int | None
    detected_script: str
    extraction_quality: str
    extraction_notes: str | None
    truncated: bool
    created_at: datetime
    text: str | None = Field(default=None, description="Present only when include_text=true")


class CvCreated(CvOut):
    deduplicated: bool = Field(description="True when an identical CV already existed")


class CvTextIn(BaseModel):
    text: str = Field(min_length=1, description="Raw CV text")
    filename: str | None = Field(default=None, max_length=255)
