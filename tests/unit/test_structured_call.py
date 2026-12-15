from __future__ import annotations

import asyncio

import pytest
from pydantic import BaseModel, Field

from cv_agent.config import Provider, Settings
from cv_agent.errors import LLMCallError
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
    assert res.usage.total_tokens == 400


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

    spec = build_chat_model(s, provider="ollama", model="qwen3.5:9b")
    assert spec.model_name == "qwen3.5:9b"
    assert spec.provider is Provider.ollama and spec.structured_method == "json_schema"
    assert type(spec.chat_model).__name__ == "ChatOllama"


def test_wrap_cv_frames_text() -> None:
    assert wrap_cv("x") == "<cv>\nx\n</cv>"


def test_salvage_json_strips_think_blocks_and_fences() -> None:
    from cv_agent.llm.structured_call import salvage_json

    assert salvage_json('<think>plan the answer {"x": 1}</think>\n{"text": "hi", "score": 3}') == {
        "text": "hi",
        "score": 3,
    }
    assert salvage_json('reasoning</think>```json\n{"text": "مرحبا", "score": 2}\n```') == {
        "text": "مرحبا",
        "score": 2,
    }
    assert salvage_json('Here you go: {"text": "a", "score": 1} hope that helps') == {
        "text": "a",
        "score": 1,
    }
    assert salvage_json("no json here") is None
    assert salvage_json("<think>only thinking</think>") is None


async def test_think_tagged_reply_is_recovered_without_a_repair_round() -> None:
    from langchain_core.messages import AIMessage
    from langchain_core.runnables import RunnableLambda

    seen: list[str] = []

    class ThinkingModel(FakeChatModel):
        def with_structured_output(self, schema, **kwargs):  # type: ignore[no-untyped-def,override]
            async def _run(messages, config=None):  # type: ignore[no-untyped-def]
                seen.append(messages[-1].content)
                raw = AIMessage(
                    content='<think>The user wants a greeting.</think>{"text": "hi", "score": 4}',
                    usage_metadata={"input_tokens": 5, "output_tokens": 5, "total_tokens": 10},
                )
                return {"raw": raw, "parsed": None, "parsing_error": ValueError("bad json")}

            return RunnableLambda(_run)

    spec = ModelSpec(Provider.ollama, "qwen3.5:4b", ThinkingModel(), "json_schema", True)
    res = await StructuredCaller(spec, max_concurrency=1, timeout_s=5).call(
        Greeting, system="sys", user="u", node="greet"
    )
    assert res.value == Greeting(text="hi", score=4) and res.attempts == 1
    assert seen[0].startswith("u") and '"score"' in seen[0] and "JSON Schema" in seen[0]


def test_ollama_spec_disables_thinking_and_shows_schema() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url="postgresql://u:p@h/db",
        llm_provider=Provider.ollama,
    )
    spec = build_chat_model(settings)
    assert spec.provider is Provider.ollama and spec.model_name == "qwen3.5:4b"
    assert spec.schema_in_prompt is True and spec.structured_method == "json_schema"
    assert spec.chat_model.reasoning is False  # type: ignore[attr-defined]
    assert spec.chat_model.keep_alive == "30m"  # type: ignore[attr-defined]


async def test_on_start_runs_only_when_a_slot_is_free() -> None:
    model = FakeChatModel(fixtures={"Greeting": {"text": "hi", "score": 1}}, delay_s=0.05)
    caller = _caller(model, conc=1)
    started: list[str] = []

    async def one(name: str) -> None:
        await caller.call(
            Greeting, system="s", user="u", node=name, on_start=lambda: started.append(name)
        )

    first = asyncio.create_task(one("a"))
    second = asyncio.create_task(one("b"))
    await asyncio.sleep(0.02)
    assert started == ["a"]
    await asyncio.gather(first, second)
    assert started == ["a", "b"]


def test_prompts_share_a_prefix_and_schema_has_no_titles() -> None:
    from cv_agent.agent.nodes import profile_facts
    from cv_agent.llm.prompts.base import system_prompt, user_prompt
    from cv_agent.llm.structured_call import compact_schema

    assert system_prompt("en") == system_prompt("en")
    facts = profile_facts({"headline": "Dev", "skills": [{"name": "Python", "evidence": "x"}]})
    a = user_prompt(role="r1", task="t1", profile_json=facts, cv_block="<cv>x</cv>")
    b = user_prompt(role="r2", task="t2", profile_json=facts, cv_block="<cv>x</cv>")
    shared = a[: a.index("r1")]
    assert b.startswith(shared) and "<cv>x</cv>" in shared and '"Python"' in shared
    assert '"evidence"' not in facts
    assert "title" not in compact_schema(Greeting)
    assert all("title" not in p for p in compact_schema(Greeting)["properties"].values())
