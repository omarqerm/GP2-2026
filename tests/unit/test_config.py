from __future__ import annotations

from cv_agent.config import Settings


def _settings(**kw: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "database_url": "postgresql://u:p@host-pooler:5432/db?sslmode=require",
    }
    base.update(kw)
    return Settings(**base)  # type: ignore[arg-type]


def test_url_conversions() -> None:
    s = _settings(database_url_direct="postgres://u:p@host:5432/db")
    assert s.sqlalchemy_url == "postgresql+psycopg://u:p@host-pooler:5432/db?sslmode=require"
    assert s.psycopg_conninfo.startswith("postgresql://u:p@host-pooler")
    assert s.migration_url == "postgresql://u:p@host:5432/db"
    assert s.sqlalchemy_migration_url == "postgresql+psycopg://u:p@host:5432/db"


def test_lists_and_defaults() -> None:
    s = _settings(api_keys=" a , b,,", cors_origins="http://x, http://y")
    assert s.api_key_list == ["a", "b"]
    assert s.cors_origin_list == ["http://x", "http://y"]
    assert s.docs_enabled is True
    assert _settings(app_env="prod").docs_enabled is False
    assert _settings(app_env="prod", expose_docs=True).docs_enabled is True


def test_concurrency_defaults_follow_provider() -> None:
    assert _settings(llm_provider="anthropic").effective_llm_concurrency == 8
    assert _settings(llm_provider="ollama").effective_llm_concurrency == 2
    assert _settings(llm_provider="ollama", llm_max_concurrency=5).effective_llm_concurrency == 5


def test_local_ollama_is_the_default_provider() -> None:
    s = _settings()
    assert s.llm_provider.value == "ollama" and s.active_model == "qwen3.5:4b"
    assert s.ollama_reasoning is False and s.llm_timeout_s == 300
