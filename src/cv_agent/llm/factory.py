"""Build a LangChain chat model from settings. One place knows about providers."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx
from langchain_core.language_models import BaseChatModel

from cv_agent.config import Provider, Settings
from cv_agent.errors import ServiceUnavailableError

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModelSpec:
    provider: Provider
    model_name: str
    chat_model: BaseChatModel
    structured_method: str | None  # passed to with_structured_output(method=...)
    # small local models follow the schema far better when they can also read it
    schema_in_prompt: bool = False


def build_chat_model(
    settings: Settings,
    *,
    provider: Provider | str | None = None,
    model: str | None = None,
) -> ModelSpec:
    prov = Provider(provider) if provider else settings.llm_provider

    if prov is Provider.anthropic:
        if settings.anthropic_api_key is None:
            raise ServiceUnavailableError(
                "ANTHROPIC_API_KEY is not set", code="provider_not_configured"
            )
        from langchain_anthropic import ChatAnthropic

        name = model or settings.anthropic_model
        kwargs: dict[str, Any] = {
            "model": name,
            "api_key": settings.anthropic_api_key,
            "max_tokens": settings.llm_max_tokens,
            "timeout": settings.llm_timeout_s,
            "max_retries": 2,
        }
        if settings.llm_temperature is not None:
            kwargs["temperature"] = settings.llm_temperature
        chat: BaseChatModel = ChatAnthropic(**kwargs)
        return ModelSpec(prov, name, chat, structured_method=settings.anthropic_structured_method)

    if prov is Provider.ollama:
        from langchain_ollama import ChatOllama

        name = model or settings.ollama_model
        ollama_kwargs: dict[str, Any] = {
            "model": name,
            "base_url": settings.ollama_base_url,
            "num_ctx": settings.ollama_num_ctx,
            "num_predict": settings.llm_max_tokens,
            "keep_alive": settings.ollama_keep_alive,
            "client_kwargs": {"timeout": settings.llm_timeout_s},
        }
        if settings.ollama_reasoning is not None:
            ollama_kwargs["reasoning"] = settings.ollama_reasoning
        if settings.llm_temperature is not None:
            ollama_kwargs["temperature"] = settings.llm_temperature
        chat = ChatOllama(**ollama_kwargs)
        return ModelSpec(prov, name, chat, structured_method="json_schema", schema_in_prompt=True)

    from cv_agent.llm.fake import FakeChatModel

    fake = FakeChatModel(delay_s=settings.fake_delay_s)
    return ModelSpec(Provider.fake, model or "fake-v1", fake, structured_method=None)


async def provider_ping(settings: Settings, *, provider: Provider | str | None = None) -> str:
    """Cheap connectivity check (no tokens spent). Returns a short human-readable status."""
    prov = Provider(provider) if provider else settings.llm_provider
    if prov is Provider.fake:
        return "fake provider"
    if prov is Provider.anthropic:
        if settings.anthropic_api_key is None:
            raise ServiceUnavailableError("ANTHROPIC_API_KEY is not set")
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(
                "https://api.anthropic.com/v1/models",
                headers={
                    "x-api-key": settings.anthropic_api_key.get_secret_value(),
                    "anthropic-version": "2023-06-01",
                },
            )
        if r.status_code != 200:
            raise ServiceUnavailableError(f"Anthropic API returned {r.status_code}")
        ids = {m["id"] for m in r.json().get("data", [])}
        if settings.anthropic_model not in ids:
            log.warning(
                "configured Anthropic model not in /v1/models listing",
                extra={"model": settings.anthropic_model},
            )
        return f"anthropic ok ({len(ids)} models visible)"
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags")
    if r.status_code != 200:
        raise ServiceUnavailableError(f"Ollama returned {r.status_code}")
    names = {m.get("name", "") for m in r.json().get("models", [])}
    present = settings.ollama_model in names or f"{settings.ollama_model}:latest" in names
    if not present:
        raise ServiceUnavailableError(
            f"Ollama model '{settings.ollama_model}' is not pulled",
            details={"available": sorted(names)},
        )
    return f"ollama ok ({settings.ollama_model})"
