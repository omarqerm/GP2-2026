"""Application settings, loaded from the environment and an optional .env file."""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator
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
)


class Provider(StrEnum):
    anthropic = "anthropic"
    ollama = "ollama"
    fake = "fake"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # app
    app_env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    expose_docs: bool | None = None
    api_keys: str = ""
    cors_origins: str = "http://localhost:4200,http://localhost:3000,http://localhost:5173"
    host: str = "0.0.0.0"
    port: int = 8000
    serve_ui: bool = True  # serve the web front end (src/cv_agent/ui) at "/"

    # database
    database_url: str
    database_url_direct: str | None = None
    db_pool_min: int = 1
    db_pool_max: int = 10
    db_connect_timeout_s: int = 15

    # llm
    llm_provider: Provider = Provider.ollama
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-sonnet-5-5"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:4b"
    ollama_num_ctx: int = 16384
    # False sends think=false: thinking models (Qwen 3.x, DeepSeek R1) answer straight away instead
    # of spending the output budget on <think> text. None leaves the model's own default.
    ollama_reasoning: bool | None = False
    ollama_keep_alive: str = "30m"  # keep the model loaded between analyses
    llm_temperature: float | None = None  # None = provider default (Claude 5 rejects overrides)
    anthropic_structured_method: str | None = "json_schema"
    fake_delay_s: float = 0.0
    llm_timeout_s: int = 300  # per call; CPU-only Ollama needs the headroom
    llm_max_concurrency: int | None = None
    llm_max_tokens: int = 8192
    output_language: Literal["en", "ar", "auto"] = "en"

    # ingestion
    max_upload_mb: int = 10
    max_cv_chars: int = 60_000
    store_original_files: bool = True

    # durability / jobs
    checkpointer: Literal["postgres", "memory"] = "postgres"
    checkpoint_retention: Literal["on_completion", "keep"] = "on_completion"
    checkpoint_retention_days: int = 7
    cv_retention_days: int = 0
    job_shutdown_grace_s: int = 60
    job_max_attempts: int = 3
    ready_check_provider: bool = False
    rate_limit_analyses: str = "30/minute"  # empty string disables

    @field_validator("database_url", "database_url_direct")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if isinstance(v, str) else v

    # ----- derived values -----
    @property
    def api_key_list(self) -> list[str]:
        return [k.strip() for k in self.api_keys.split(",") if k.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def docs_enabled(self) -> bool:
        return self.expose_docs if self.expose_docs is not None else self.app_env != "prod"

    @property
    def migration_url(self) -> str:
        """Plain libpq URL for migrations and one-off setup (direct endpoint when available)."""
        return _plain_pg_url(self.database_url_direct or self.database_url)

    @property
    def psycopg_conninfo(self) -> str:
        """Plain libpq URL for the psycopg pool that backs the LangGraph checkpointer."""
        return _plain_pg_url(self.database_url)

    @property
    def sqlalchemy_url(self) -> str:
        """SQLAlchemy async URL (psycopg 3 driver)."""
        return _sqlalchemy_url(self.database_url)

    @property
    def sqlalchemy_migration_url(self) -> str:
        return _sqlalchemy_url(self.database_url_direct or self.database_url)

    @property
    def effective_llm_concurrency(self) -> int:
        """Concurrent LLM calls per process: at least one worker per section, so the eight
        section workers never queue behind each other. Ollama is the exception: a stock server
        answers requests one at a time unless OLLAMA_NUM_PARALLEL is raised, so it defaults low."""
        if self.llm_max_concurrency:
            return self.llm_max_concurrency
        workers = len(SECTIONS)
        return {
            Provider.anthropic: workers,
            Provider.ollama: 2,
            Provider.fake: 2 * workers,
        }[self.llm_provider]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def active_model(self) -> str:
        return {
            Provider.anthropic: self.anthropic_model,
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
