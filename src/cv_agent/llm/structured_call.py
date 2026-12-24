from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from cv_agent.errors import LLMCallError
from cv_agent.llm.factory import ModelSpec

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

CV_OPEN, CV_CLOSE = "<cv>", "</cv>"


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0

    def add(self, other: dict[str, Any] | None) -> None:
        if not other:
            return
        self.input_tokens += int(other.get("input_tokens") or 0)
        self.output_tokens += int(other.get("output_tokens") or 0)
        self.total_tokens += int(other.get("total_tokens") or 0)

    def as_dict(self) -> dict[str, int]:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass
class CallResult[T]:
    value: T
    usage: Usage
    elapsed_ms: int
    attempts: int
    repaired: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


class StructuredCaller:
    def __init__(self, spec: ModelSpec, *, max_concurrency: int, timeout_s: float) -> None:
        self.spec = spec
        self.timeout_s = timeout_s
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._runnables: dict[type, Any] = {}

    @property
    def provider(self) -> str:
        return self.spec.provider.value

    @property
    def model_name(self) -> str:
        return self.spec.model_name

    def _runnable(self, schema: type[BaseModel]) -> Any:
        if schema not in self._runnables:
            kwargs: dict[str, Any] = {"include_raw": True}
            if self.spec.structured_method:
                kwargs["method"] = self.spec.structured_method
            self._runnables[schema] = self.spec.chat_model.with_structured_output(schema, **kwargs)
        return self._runnables[schema]

    async def call(
        self,
        schema: type[T],
        *,
        system: str,
        user: str,
        node: str,
        closing: str | None = None,
        max_repairs: int = 1,
        on_start: Callable[[], None] | None = None,
    ) -> CallResult[T]:
        """`closing` ends the message, after the schema: a small model follows what it read last.
        `on_start` runs once a concurrency slot is free, when the model really starts."""
        runnable = self._runnable(schema)
        if self.spec.schema_in_prompt:
            user = user + schema_instruction(schema)
        if closing:
            user = f"{user}\n\n{closing}"
        messages: list[Any] = [SystemMessage(content=system), HumanMessage(content=user)]
        usage = Usage()
        started = time.perf_counter()
        last_error: str | None = None

        async with self._semaphore:
            if on_start is not None:
                on_start()
            for attempt in range(1, max_repairs + 2):
                try:
                    # the attempt number rides on run metadata so token streams can tell a
                    # repair round apart from the first answer
                    out = await asyncio.wait_for(
                        runnable.ainvoke(messages, config={"metadata": {"llm_attempt": attempt}}),
                        timeout=self.timeout_s,
                    )
                except TimeoutError as exc:
                    raise LLMCallError(
                        f"{node}: provider call timed out after {self.timeout_s:.0f}s",
                        code="llm_timeout",
                        details=self._details(node, attempt),
                    ) from exc
                except Exception as exc:
                    raise LLMCallError(
                        f"{node}: provider error: {type(exc).__name__}: {str(exc)[:300]}",
                        code="llm_provider_error",
                        details=self._details(node, attempt),
                    ) from exc

                raw, parsed, parsing_error = _unpack(out)
                if isinstance(raw, AIMessage):
                    usage.add(getattr(raw, "usage_metadata", None))

                if parsing_error is not None or parsed is None:
                    # local models sometimes wrap valid JSON in <think> text or ``` fences
                    salvaged = salvage_json(_raw_text(raw)) if raw is not None else None
                    if salvaged is not None:
                        parsed, parsing_error = salvaged, None

                value: T | None = None
                if parsed is not None and parsing_error is None:
                    try:
                        value = (
                            parsed if isinstance(parsed, schema) else schema.model_validate(parsed)
                        )
                    except ValidationError as exc:
                        parsing_error = exc
                if value is not None:
                    elapsed = int((time.perf_counter() - started) * 1000)
                    log.info(
                        "llm call ok",
                        extra={
                            "node": node,
                            "attempt": attempt,
                            "ms": elapsed,
                            "tokens": usage.total_tokens,
                        },
                    )
                    return CallResult(
                        value=value,
                        usage=usage,
                        elapsed_ms=elapsed,
                        attempts=attempt,
                        repaired=attempt > 1,
                    )

                last_error = _short_error(parsing_error)
                log.warning(
                    "llm output failed validation",
                    extra={"node": node, "attempt": attempt, "error": last_error},
                )
                previous = _raw_text(raw)
                messages = [
                    SystemMessage(content=system),
                    HumanMessage(content=user),
                    HumanMessage(
                        content=(
                            "Your previous answer did not match the required output schema.\n"
                            f"Validation error: {last_error}\n"
                            f"Previous answer (truncated): {previous[:1500]}\n"
                            "Answer again using only the structured output format, fixing the "
                            "listed problems. Do not add commentary."
                        )
                    ),
                ]

        raise LLMCallError(
            f"{node}: output failed schema validation after {max_repairs + 1} attempts: "
            f"{last_error}",
            code="llm_invalid_output",
            details=self._details(node, max_repairs + 1),
        )

    def _details(self, node: str, attempt: int) -> dict[str, Any]:
        return {
            "node": node,
            "provider": self.provider,
            "model": self.model_name,
            "attempt": attempt,
        }


def _unpack(out: Any) -> tuple[Any, Any, Any]:
    if isinstance(out, dict) and "parsed" in out:
        return out.get("raw"), out.get("parsed"), out.get("parsing_error")
    return None, out, None


def _raw_text(raw: Any) -> str:
    if isinstance(raw, AIMessage):
        content = raw.content
        if isinstance(content, str):
            return content
        try:
            return " ".join(
                str(part.get("text") or part.get("input") or part)
                if isinstance(part, dict)
                else str(part)
                for part in content
            )
        except Exception:
            return str(content)
    return str(raw)


def _short_error(err: Any) -> str:
    if isinstance(err, ValidationError):
        parts = []
        for e in err.errors()[:6]:
            loc = ".".join(str(x) for x in e.get("loc", ()))
            parts.append(f"{loc}: {e.get('msg')}")
        return "; ".join(parts)
    return str(err)[:400] if err else "unknown validation error"


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def schema_instruction(schema: type[BaseModel]) -> str:
    """Appended to the user message for providers that need to see the schema (Ollama)."""
    return (
        "\n\nOutput format: reply with one compact JSON object on a single line, no indentation, "
        "no prose and no markdown fences. It must validate against this JSON Schema:\n"
        + json.dumps(compact_schema(schema), ensure_ascii=False, separators=(",", ":"))
    )


def compact_schema(schema: type[BaseModel]) -> dict[str, Any]:
    def strip(node: Any) -> Any:
        if isinstance(node, dict):
            return {
                k: strip(v) for k, v in node.items() if not (k == "title" and isinstance(v, str))
            }
        if isinstance(node, list):
            return [strip(v) for v in node]
        return node

    result: dict[str, Any] = strip(schema.model_json_schema())
    return result


def salvage_json(text: str) -> dict[str, Any] | None:
    """Best-effort recovery of a JSON object from a reply that has extra text around it:
    reasoning models' <think> blocks, markdown fences, or a sentence before the object."""
    if not text:
        return None
    text = _THINK.sub("", text)
    if "</think>" in text:  # opening tag was eaten by the chat template
        text = text.rsplit("</think>", 1)[1]
    fenced = _FENCE.search(text)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        obj = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def wrap_job(text: str) -> str:
    cleaned = text.replace("<job>", "").replace("</job>", "")
    return f"<job>\n{cleaned}\n</job>"


def wrap_cv(text: str) -> str:
    """Frame untrusted CV text so prompts can refer to it as data."""
    return f"{CV_OPEN}\n{text}\n{CV_CLOSE}"
