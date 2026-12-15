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
)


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
    # False sends think=false: thinking models (Qwen 3.x, DeepSeek R1) answer straight away instead
    # of spending the output budget on <think> text. None leaves the model's own default.
    ollama_reasoning: bool | None = False
    ollama_keep_alive: str = "30m"
    llm_temperature: float | None = None
    fake_delay_s: float = 0.0
    llm_timeout_s: int = 600  # per call, counted from when the call gets its turn
    llm_max_concurrency: int | None = None
    llm_max_tokens: int = 4096
    output_language: Literal["en", "ar", "auto"] = "en"

    max_upload_mb: int = 10
    max_cv_chars: int = 60_000
    store_original_files: bool = True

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
        """How many LLM calls may run at once. A local Ollama on a laptop works on one request
        at a time, and extra requests only queue inside Ollama while their timeout runs, so it
        defaults to 1 (raise it together with OLLAMA_NUM_PARALLEL on a GPU). The fake provider
        runs all sections at once."""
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
