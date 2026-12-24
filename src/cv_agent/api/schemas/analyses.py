from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field

from cv_agent.api.schemas.common import ORMModel
from cv_agent.config import SECTIONS

SectionName = Literal[*SECTIONS]  # type: ignore[valid-type]
ProviderName = Literal["ollama", "fake"]
OutputLanguage = Literal["en", "ar", "auto"]


class AnalysisOptions(BaseModel):
    sections: list[SectionName] | None = Field(
        default=None, description="Subset of sections to produce; default is all of them"
    )
    job_description: str | None = Field(
        default=None,
        max_length=8000,
        description="Optional job posting; the ATS score then measures the CV against it",
    )
    output_language: OutputLanguage | None = Field(default=None, description="Default from server")
    provider: ProviderName | None = Field(default=None, description="Override the server default")
    model: str | None = Field(default=None, max_length=100)
    fresh: bool = Field(
        default=False,
        description="Run the model again even if this CV was already analysed with the same "
        "settings (by default the stored result is returned)",
    )


class AnalysisTextIn(AnalysisOptions):
    text: str = Field(min_length=1)
    filename: str | None = Field(default=None, max_length=255)


class AnalysisAccepted(BaseModel):
    analysis_id: uuid.UUID
    cv_id: uuid.UUID
    status: str
    poll_url: str
    stream_url: str
    cv_deduplicated: bool | None = None
    reused: bool = False


class AnalysisOut(ORMModel):
    id: uuid.UUID
    cv_id: uuid.UUID
    file_name: str | None = Field(default=None, description="Name of the CV file, in lists only")
    status: str
    requested_sections: list[str]
    sections_completed: list[str]
    sections_failed: dict[str, Any]
    provider: str
    model: str
    output_language: str
    job_description: str | None = None
    pipeline_version: str
    prompt_version: str
    profile: dict[str, Any] | None
    result: dict[str, Any]
    token_usage: dict[str, Any]
    duration_ms: int | None
    error: str | None
    attempts: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def progress(self) -> dict[str, int]:
        total = len(self.requested_sections)
        return {
            "completed": len(self.sections_completed),
            "failed": len(self.sections_failed),
            "total": total,
        }


class AnalysisList(BaseModel):
    items: list[AnalysisOut]
    next_cursor: str | None = Field(default=None, description="Pass as ?cursor= for the next page")
