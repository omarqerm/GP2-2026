"""Service metadata for clients: active provider and model, versions, section names."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from cv_agent import PIPELINE_VERSION, __version__
from cv_agent.api.deps import SettingsDep
from cv_agent.config import SECTIONS
from cv_agent.llm.prompts.base import PROMPT_VERSION

router = APIRouter(prefix="/meta", tags=["meta"])


class MetaOut(BaseModel):
    service: str
    version: str
    pipeline_version: str
    prompt_version: str
    provider: str
    model: str
    output_language: str
    sections: list[str]
    max_upload_mb: int
    accepted_types: list[str]


@router.get("", response_model=MetaOut, summary="Active provider, model, versions and sections")
async def meta(settings: SettingsDep) -> MetaOut:
    return MetaOut(
        service="cv-agent-api",
        version=__version__,
        pipeline_version=PIPELINE_VERSION,
        prompt_version=PROMPT_VERSION,
        provider=settings.llm_provider.value,
        model=settings.active_model,
        output_language=settings.output_language,
        sections=list(SECTIONS),
        max_upload_mb=settings.max_upload_mb,
        accepted_types=["application/pdf", "docx", "text/plain", "text/markdown"],
    )
