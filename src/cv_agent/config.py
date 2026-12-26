from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SECTIONS: tuple[str, ...] = (
    "professional_summary",
    "career_fields",
    "improvement_tips",
    "career_trajectory",
    "skill_half_life",
    "interview_questions",
    "automation_risk",
    "cognitive_style",
    "ats_score",
    "salary_estimate",
)

# ROLE_SECTIONS: what each account can pick, in display order. ROLE_DEFAULTS: what is ticked
# at first. Admins and developers get everything.
ROLE_SECTIONS: dict[str, tuple[str, ...]] = {
    "job_seeker": (
        "ats_score",
        "improvement_tips",
        "professional_summary",
        "career_fields",
        "salary_estimate",
        "interview_questions",
        "career_trajectory",
        "skill_half_life",
        "automation_risk",
    ),
    "hr_manager": (
        "professional_summary",
        "ats_score",
        "interview_questions",
        "salary_estimate",
        "cognitive_style",
        "career_trajectory",
        "skill_half_life",
    ),
}
ROLE_DEFAULTS: dict[str, tuple[str, ...]] = {
    "job_seeker": (
        "ats_score",
        "improvement_tips",
        "professional_summary",
        "career_fields",
        "salary_estimate",
    ),
    "hr_manager": ("professional_summary", "ats_score", "interview_questions", "salary_estimate"),
}


def sections_for(role: str) -> tuple[str, ...]:
    return ROLE_SECTIONS.get(role, SECTIONS)


def default_sections_for(role: str) -> tuple[str, ...]:
    return ROLE_DEFAULTS.get(role, SECTIONS)


class Provider(StrEnum):
    ollama = "ollama"
    fake = "fake"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    expose_docs: bool | None = None
    api_keys: str = ""
    cors_origins: str = "http://localhost:8000"
    host: str = "0.0.0.0"
    port: int = 8000
    serve_ui: bool = True

    database_url: str
    database_url_direct: str | None = None
    db_pool_min: int = 1
    db_pool_max: int = 10
    db_connect_timeout_s: int = 15

    llm_provider: Provider = Provider.ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:4b"
    ollama_num_ctx: int = 16384
    # False makes thinking models answer straight away.
    ollama_reasoning: bool | None = False
    ollama_keep_alive: str = "30m"
    # Temperature 0 makes small models repeat themselves. The seed keeps answers the same.
    llm_temperature: float | None = 0.7
    llm_top_p: float | None = 0.8
    llm_top_k: int | None = 20
    llm_seed: int | None = 42
    reuse_results: bool = True
    fake_delay_s: float = 0.0
    llm_timeout_s: int = 600
    llm_max_concurrency: int | None = None
    llm_max_tokens: int = 4096
    output_language: Literal["en", "ar", "auto"] = "en"

    max_upload_mb: int = 10
    max_cv_chars: int = 60_000
    upload_tmp_dir: str | None = None
    libreoffice_path: str | None = None
    tesseract_path: str | None = None

    checkpointer: Literal["postgres", "memory"] = "postgres"
    checkpoint_retention: Literal["on_completion", "keep"] = "on_completion"
    checkpoint_retention_days: int = 7
    cv_retention_days: int = 0
    job_shutdown_grace_s: int = 60
    job_max_attempts: int = 3
    resume_unfinished: bool = False
    ready_check_provider: bool = False
    rate_limit_analyses: str = "30/minute"  # empty turns it off
    rate_limit_login: str = "10/minute"
    session_idle_minutes: int = 30
    session_max_hours: int = 12
    session_remember_days: int = 14

    @field_validator("database_url", "database_url_direct")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if isinstance(v, str) else v

    @property
    def api_key_list(self) -> list[str]:
        # "change-me" is the example key, so it is never accepted.
        keys = [k.strip() for k in self.api_keys.split(",")]
        return [k for k in keys if k and k != "change-me"]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def docs_enabled(self) -> bool:
        return self.expose_docs if self.expose_docs is not None else self.app_env != "prod"

    @property
    def migration_url(self) -> str:
        """For migrations and setup."""
        return _plain_pg_url(self.database_url_direct or self.database_url)

    @property
    def psycopg_conninfo(self) -> str:
        """For the checkpointer."""
        return _plain_pg_url(self.database_url)

    @property
    def sqlalchemy_url(self) -> str:
        """For SQLAlchemy."""
        return _sqlalchemy_url(self.database_url)

    @property
    def sqlalchemy_migration_url(self) -> str:
        return _sqlalchemy_url(self.database_url_direct or self.database_url)

    @property
    def effective_llm_concurrency(self) -> int:
        """A local Ollama answers one request at a time."""
        if self.llm_max_concurrency:
            return self.llm_max_concurrency
        workers = len(SECTIONS)
        return {
            Provider.ollama: 1,
            Provider.fake: 2 * workers,
        }[self.llm_provider]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def active_model(self) -> str:
        return {
            Provider.ollama: self.ollama_model,
            Provider.fake: "fake-v1",
        }[self.llm_provider]


def _plain_pg_url(url: str) -> str:
    for prefix in ("postgresql+psycopg://", "postgresql+asyncpg://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql://" + url[len(prefix) :]
    return url


def _sqlalchemy_url(url: str) -> str:
    plain = _plain_pg_url(url)
    return "postgresql+psycopg://" + plain[len("postgresql://") :]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
