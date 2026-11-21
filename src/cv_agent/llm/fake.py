"""Deterministic fake chat model for tests, CI and key-less local development.

`with_structured_output(Schema)` returns the packaged fixture for that schema name (or an override
passed at construction). Behaviour knobs let tests exercise repair, failure and timeout paths.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Iterator
from importlib import resources
from typing import Any

from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel, ValidationError

_FIXTURE_PACKAGE = "cv_agent.llm.fake_fixtures"


def load_fixture(schema_name: str) -> dict[str, Any]:
    path = resources.files(_FIXTURE_PACKAGE).joinpath(f"{schema_name}.json")
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def available_fixtures() -> Iterator[str]:
    for entry in resources.files(_FIXTURE_PACKAGE).iterdir():
        if entry.name.endswith(".json"):
            yield entry.name[:-5]


class FakeChatModel(BaseChatModel):
    fixtures: dict[str, dict[str, Any]] = {}
    fail_schemas: set[str] = set()
    invalid_once_schemas: set[str] = set()
    delay_s: float = 0.0
    chunk_chars: int = 24  # size of the pieces the fake "types" when streaming
    usage_per_call: dict[str, int] = {"input_tokens": 120, "output_tokens": 80, "total_tokens": 200}

    # mutable counters, excluded from pydantic validation
    model_config = {"arbitrary_types_allowed": True}

    def __init__(self, **data: Any) -> None:
        super().__init__(**data)
        self._active = 0
        self._max_active = 0
        self._calls: list[str] = []
        self._invalid_served: set[str] = set()

    @property
    def _llm_type(self) -> str:
        return "fake-cv-agent"

    @property
    def max_concurrent_seen(self) -> int:
        return self._max_active

    @property
    def calls(self) -> list[str]:
        return list(self._calls)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        *,
        text: str | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        msg = AIMessage(
            content=text if text is not None else "fake response",
            usage_metadata=dict(self.usage_per_call),  # type: ignore[arg-type]
        )
        return ChatResult(generations=[ChatGeneration(message=msg)])

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        *,
        text: str | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        return self._generate(messages, stop, text=text)

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        *,
        text: str | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        """Types the answer out in small pieces so token streaming can be exercised offline."""
        full = text if text is not None else "fake response"
        size = max(1, self.chunk_chars)
        pieces = [full[i : i + size] for i in range(0, len(full), size)] or [""]
        pause = self.delay_s / len(pieces) if self.delay_s else 0.0
        for i, piece in enumerate(pieces):
            if pause:
                await asyncio.sleep(pause)
            last = i == len(pieces) - 1
            message = AIMessageChunk(
                content=piece,
                usage_metadata=dict(self.usage_per_call) if last else None,  # type: ignore[arg-type]
            )
            yield ChatGenerationChunk(message=message)

    def with_structured_output(
        self, schema: Any, *, include_raw: bool = False, **kwargs: Any
    ) -> Runnable[Any, Any]:
        name = getattr(schema, "__name__", str(schema))

        async def _run(messages: Any, config: Any = None) -> Any:
            self._calls.append(name)
            self._active += 1
            self._max_active = max(self._max_active, self._active)
            try:
                if name in self.fail_schemas:
                    if self.delay_s:
                        await asyncio.sleep(self.delay_s)
                    raise RuntimeError(f"fake provider failure for {name}")
                if name in self.invalid_once_schemas and name not in self._invalid_served:
                    self._invalid_served.add(name)
                    # goes through the chat model so tokens stream like a real answer would
                    raw = await self.ainvoke(messages, config=config, text='{"not": "valid"}')
                    err: Exception | None
                    try:
                        schema.model_validate({"not": "valid"})
                        err = None
                    except ValidationError as exc:
                        err = exc
                    return {"raw": raw, "parsed": None, "parsing_error": err}
                payload = self.fixtures.get(name) or load_fixture(name)
                text = json.dumps(payload, ensure_ascii=False, indent=1)
                raw = await self.ainvoke(messages, config=config, text=text)
                parsed: Any = payload
                parsing_error: Exception | None = None
                if isinstance(schema, type) and issubclass(schema, BaseModel):
                    try:
                        parsed = schema.model_validate(payload)
                    except ValidationError as exc:  # mimic LangChain: report, do not raise
                        parsed, parsing_error = None, exc
                if include_raw:
                    return {"raw": raw, "parsed": parsed, "parsing_error": parsing_error}
                if parsing_error:
                    raise parsing_error
                return parsed
            finally:
                self._active -= 1

        return RunnableLambda(_run)
