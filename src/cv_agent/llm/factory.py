from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx
from langchain_core.language_models import BaseChatModel

from cv_agent.config import Provider, Settings
from cv_agent.errors import ServiceUnavailableError


@dataclass(frozen=True)
class ModelSpec:
    provider: Provider
    model_name: str
    chat_model: BaseChatModel
    structured_method: str | None
    schema_in_prompt: bool = False
    context_tokens: int | None = None


def build_chat_model(
    settings: Settings,
    *,
    provider: Provider | str | None = None,
    model: str | None = None,
) -> ModelSpec:
    prov = Provider(provider) if provider else settings.llm_provider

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
        if settings.llm_top_p is not None:
            ollama_kwargs["top_p"] = settings.llm_top_p
        if settings.llm_top_k is not None:
            ollama_kwargs["top_k"] = settings.llm_top_k
        if settings.llm_seed is not None:
            ollama_kwargs["seed"] = settings.llm_seed
        chat: BaseChatModel = ChatOllama(**ollama_kwargs)
        return ModelSpec(
            prov,
            name,
            chat,
            structured_method="json_schema",
            schema_in_prompt=True,
            context_tokens=settings.ollama_num_ctx,
        )

    from cv_agent.llm.fake import FakeChatModel

    fake = FakeChatModel(delay_s=settings.fake_delay_s)
    return ModelSpec(Provider.fake, model or "fake-v1", fake, structured_method=None)


async def provider_ping(settings: Settings, *, provider: Provider | str | None = None) -> str:
    """Checks the provider is reachable without generating anything."""
    prov = Provider(provider) if provider else settings.llm_provider
    if prov is Provider.fake:
        return "fake provider"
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
