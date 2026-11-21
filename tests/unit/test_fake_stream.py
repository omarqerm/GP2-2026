from __future__ import annotations

import json

from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from cv_agent.llm.fake import FakeChatModel


class Greeting(BaseModel):
    text: str
    score: int


async def test_fake_model_streams_the_answer_in_pieces() -> None:
    model = FakeChatModel(chunk_chars=5)
    text = json.dumps({"text": "hello there", "score": 3})
    chunks = [c async for c in model.astream([HumanMessage(content="x")], text=text)]
    assert len(chunks) > 3
    assert "".join(str(c.content) for c in chunks) == text
    # usage rides on exactly one chunk, so the merged message carries it once
    assert sum(1 for c in chunks if c.usage_metadata) == 1 and not chunks[0].usage_metadata


async def test_structured_output_still_returns_fixture_and_counts_calls() -> None:
    model = FakeChatModel(fixtures={"Greeting": {"text": "hi", "score": 7}})
    out = await model.with_structured_output(Greeting, include_raw=True).ainvoke(
        [HumanMessage(content="x")]
    )
    assert out["parsed"] == Greeting(text="hi", score=7) and out["parsing_error"] is None
    assert json.loads(out["raw"].content) == {"text": "hi", "score": 7}
    assert model.calls == ["Greeting"]
