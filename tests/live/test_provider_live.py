"""Real-provider smoke tests. Run with LIVE_PROVIDER=anthropic (or ollama) set."""

from __future__ import annotations

import os

from pydantic import BaseModel, Field

from cv_agent.config import get_settings
from cv_agent.llm.factory import build_chat_model, provider_ping
from cv_agent.llm.structured_call import StructuredCaller


class Capital(BaseModel):
    country: str
    capital: str = Field(description="Capital city name")
    confidence: float = Field(ge=0, le=1)


async def test_provider_ping_and_tiny_structured_call() -> None:
    settings = get_settings()
    provider = os.environ["LIVE_PROVIDER"]
    print(await provider_ping(settings, provider=provider))
    spec = build_chat_model(settings, provider=provider)
    caller = StructuredCaller(spec, max_concurrency=1, timeout_s=60)
    res = await caller.call(
        Capital,
        system="You answer geography questions with structured output.",
        user="What is the capital of Jordan?",
        node="live_smoke",
    )
    assert res.value.capital.lower().startswith("amman")
    assert res.usage.total_tokens > 0
