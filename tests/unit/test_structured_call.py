from __future__ import annotations

import asyncio

import pytest
from pydantic import BaseModel, Field

from cv_agent.config import Provider, Settings
from cv_agent.errors import LLMCallError, ServiceUnavailableError
from cv_agent.llm.factory import ModelSpec, build_chat_model
from cv_agent.llm.fake import FakeChatModel
from cv_agent.llm.structured_call import StructuredCaller, wrap_cv


class Greeting(BaseModel):
    text: str = Field(min_length=1)
    score: int = Field(ge=0, le=10)


def _caller(model: FakeChatModel, **kw: object) -> StructuredCaller:
    spec = ModelSpec(Provider.fake, "fake-v1", model, None)
    return StructuredCaller(
        spec, max_concurrency=int(kw.get("conc", 4)), timeout_s=float(kw.get("timeout", 5))
    )


async def test_structured_call_returns_validated_value_and_usage() -> None:
    model = FakeChatModel(fixtures={"Greeting": {"text": "hi", "score": 7}})
    res = await _caller(model).call(Greeting, system="s", user="u", node="greet")
    assert res.value == Greeting(text="hi", score=7)
    assert res.usage.total_tokens == 200 and res.attempts == 1 and res.repaired is False


async def test_repair_round_recovers_from_invalid_output() -> None:
    model = FakeChatModel(
        fixtures={"Greeting": {"text": "hi", "score": 1}}, invalid_once_schemas={"Greeting"}
    )
    res = await _caller(model).call(Greeting, system="s", user="u", node="greet")
    assert res.repaired is True and res.attempts == 2
    assert res.usage.total_tokens == 400  # both attempts counted


async def test_persistent_invalid_output_raises() -> None:
    model = FakeChatModel(fixtures={"Greeting": {"text": "", "score": 99}})
    with pytest.raises(LLMCallError) as exc:
        await _caller(model).call(Greeting, system="s", user="u", node="greet")
    assert exc.value.code == "llm_invalid_output" and "score" in exc.value.message


async def test_provider_failure_and_timeout() -> None:
    failing = FakeChatModel(fail_schemas={"Greeting"})
    with pytest.raises(LLMCallError) as exc:
        await _caller(failing).call(Greeting, system="s", user="u", node="greet")
    assert exc.value.code == "llm_provider_error"

    slow = FakeChatModel(fixtures={"Greeting": {"text": "hi", "score": 1}}, delay_s=0.3)
    with pytest.raises(LLMCallError) as exc:
        await _caller(slow, timeout=0.05).call(Greeting, system="s", user="u", node="greet")
    assert exc.value.code == "llm_timeout"


async def test_semaphore_limits_concurrency() -> None:
    model = FakeChatModel(fixtures={"Greeting": {"text": "hi", "score": 1}}, delay_s=0.05)
    caller = _caller(model, conc=2)
    await asyncio.gather(
        *(caller.call(Greeting, system="s", user="u", node=f"n{i}") for i in range(6))
    )
    assert model.max_concurrent_seen == 2 and len(model.calls) == 6


def test_factory_selects_provider() -> None:
    base = {"_env_file": None, "database_url": "postgresql://u:p@h/db"}
    s = Settings(**base, llm_provider="fake")  # type: ignore[arg-type]
    assert isinstance(build_chat_model(s).chat_model, FakeChatModel)

    s = Settings(**base, llm_provider="anthropic", anthropic_api_key=None)  # type: ignore[arg-type]
    with pytest.raises(ServiceUnavailableError):
        build_chat_model(s)

    s = Settings(**base, llm_provider="anthropic", anthropic_api_key="k")  # type: ignore[arg-type]
    spec = build_chat_model(s, model="claude-haiku-5-5")
    assert spec.provider is Provider.anthropic and spec.model_name == "claude-haiku-5-5"
    assert type(spec.chat_model).__name__ == "ChatAnthropic"

    spec = build_chat_model(s, provider="ollama")
    assert spec.provider is Provider.ollama and spec.structured_method == "json_schema"
    assert type(spec.chat_model).__name__ == "ChatOllama"


def test_wrap_cv_frames_text() -> None:
    assert wrap_cv("x") == "<cv>\nx\n</cv>"
