from __future__ import annotations

import asyncio
import uuid

import pytest

from cv_agent.agent.runner import ProgressEvent
from cv_agent.errors import ServiceUnavailableError
from cv_agent.jobs.manager import JobManager


async def test_start_dedupes_and_publishes() -> None:
    m = JobManager(grace_s=1)
    calls: list[tuple[uuid.UUID, bool]] = []
    gate = asyncio.Event()

    async def run(aid: uuid.UUID, *, resume: bool = False) -> str:
        calls.append((aid, resume))
        await m.publish(ProgressEvent(str(aid), "section_completed", section="x"))
        await gate.wait()
        await m.publish(ProgressEvent(str(aid), "completed"))
        return "completed"

    m.run_fn = run
    aid = uuid.uuid4()
    q = m.subscribe(aid)
    assert m.start(aid) is True
    assert m.start(aid) is False  # already running
    first = await asyncio.wait_for(q.get(), 1)
    assert first["type"] == "section_completed" and first["section"] == "x"
    assert m.is_running(aid) and m.running_count == 1
    gate.set()
    last = await asyncio.wait_for(q.get(), 1)
    assert last["type"] == "completed"
    await asyncio.sleep(0)
    assert not m.is_running(aid) and calls == [(aid, False)]
    m.unsubscribe(aid, q)


async def test_crash_in_run_publishes_failed() -> None:
    m = JobManager()

    async def boom(aid: uuid.UUID, *, resume: bool = False) -> None:
        raise RuntimeError("x")

    m.run_fn = boom
    aid = uuid.uuid4()
    q = m.subscribe(aid)
    m.start(aid)
    evt = await asyncio.wait_for(q.get(), 1)
    assert evt["type"] == "failed"


async def test_shutdown_waits_then_cancels() -> None:
    m = JobManager(grace_s=0.1)
    cancelled = asyncio.Event()

    async def slow(aid: uuid.UUID, *, resume: bool = False) -> None:
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    m.run_fn = slow
    m.start(uuid.uuid4())
    await asyncio.sleep(0)
    await m.shutdown()
    assert cancelled.is_set()
    with pytest.raises(ServiceUnavailableError):
        m.start(uuid.uuid4())
