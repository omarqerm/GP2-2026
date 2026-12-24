"""Background analysis jobs: one asyncio task each, progress events, shutdown and recovery."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from cv_agent.agent.runner import ProgressEvent
from cv_agent.db.engine import Database
from cv_agent.db.models import Analysis, AnalysisStatus
from cv_agent.db.repositories import AnalysisRepository
from cv_agent.errors import ServiceUnavailableError

log = logging.getLogger(__name__)

RunFn = Callable[..., Awaitable[Any]]
TERMINAL_EVENTS = frozenset({"completed", "partial", "failed"})
INTERRUPTED = "Interrupted: the server stopped before this analysis finished"
STOPPED = "Stopped by the user"


class JobManager:
    def __init__(self, *, grace_s: float = 60, max_attempts: int = 3) -> None:
        self.run_fn: RunFn | None = None
        self.grace_s = grace_s
        self.max_attempts = max_attempts
        self._tasks: dict[str, asyncio.Task[Any]] = {}
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
        self._accepting = True
        # One CV at a time: the model is shared, so taking turns would only delay the first CV.
        self._turn = asyncio.Lock()
        self._waiting: list[str] = []

    def start(self, analysis_id: uuid.UUID, *, resume: bool = False) -> bool:
        """Schedule a run. Returns False when the analysis is already running."""
        if self.run_fn is None:
            raise RuntimeError("JobManager.run_fn is not configured")
        if not self._accepting:
            raise ServiceUnavailableError("Server is shutting down; retry shortly")
        aid = str(analysis_id)
        if aid in self._tasks and not self._tasks[aid].done():
            return False
        task = asyncio.create_task(self._guarded(analysis_id, resume), name=f"analysis:{aid}")
        self._tasks[aid] = task

        def _cleanup(_t: asyncio.Task[Any], _aid: str = aid) -> None:
            self._tasks.pop(_aid, None)

        task.add_done_callback(_cleanup)
        return True

    async def _guarded(self, analysis_id: uuid.UUID, resume: bool) -> None:
        assert self.run_fn is not None
        aid = str(analysis_id)
        self._waiting.append(aid)
        try:
            async with self._turn:
                await self._leave_line(aid)
                await self.run_fn(analysis_id, resume=resume)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("analysis task crashed", extra={"analysis_id": str(analysis_id)})
            await self.publish(
                ProgressEvent(str(analysis_id), "failed", data={"error": "internal error"})
            )
        finally:
            if aid in self._waiting:  # stopped before its turn
                await self._leave_line(aid)

    async def _leave_line(self, aid: str) -> None:
        self._waiting.remove(aid)
        for other in list(self._waiting):
            await self.publish(ProgressEvent(other, "queued", data={"ahead": self.ahead(other)}))

    def ahead(self, analysis_id: uuid.UUID | str) -> int:
        """How many CVs finish before this one starts. 0 when it is running or done."""
        aid = str(analysis_id)
        if aid not in self._waiting:
            return 0
        return self._waiting.index(aid) + int(self._turn.locked())

    async def cancel(self, analysis_id: uuid.UUID | str) -> bool:
        task = self._tasks.get(str(analysis_id))
        if task is None or task.done():
            return False
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return True

    async def stop(self, db: Database, analysis_id: uuid.UUID, reason: str) -> bool:
        """Cancel the run if it is active here and mark an unfinished row as failed."""
        await self.cancel(analysis_id)
        async with db.session() as s:
            repo = AnalysisRepository(s)
            row = await repo.get(analysis_id)
            if row is None:
                return False
            if row.status in (AnalysisStatus.pending.value, AnalysisStatus.running.value):
                await repo.finish(analysis_id, status=AnalysisStatus.failed, error=reason)
        await self.publish(ProgressEvent(str(analysis_id), "failed", data={"error": reason}))
        return True

    def is_running(self, analysis_id: uuid.UUID | str) -> bool:
        task = self._tasks.get(str(analysis_id))
        return task is not None and not task.done()

    @property
    def running_count(self) -> int:
        return sum(1 for t in self._tasks.values() if not t.done())

    async def shutdown(self) -> None:
        self._accepting = False
        pending = [t for t in self._tasks.values() if not t.done()]
        if not pending:
            return
        log.info(
            "waiting for in-flight analyses", extra={"count": len(pending), "grace_s": self.grace_s}
        )
        _done, still_pending = await asyncio.wait(pending, timeout=self.grace_s)
        for task in still_pending:
            task.cancel()
        if still_pending:
            await asyncio.gather(*still_pending, return_exceptions=True)
            log.warning(
                "cancelled analyses at shutdown (checkpoints kept)",
                extra={"count": len(still_pending)},
            )

    def subscribe(self, analysis_id: uuid.UUID | str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=4096)
        self._subscribers.setdefault(str(analysis_id), set()).add(q)
        return q

    def unsubscribe(self, analysis_id: uuid.UUID | str, q: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(str(analysis_id))
        if subs:
            subs.discard(q)
            if not subs:
                self._subscribers.pop(str(analysis_id), None)

    async def publish(self, event: ProgressEvent) -> None:
        payload = event.as_dict()
        for q in list(self._subscribers.get(event.analysis_id, ())):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                log.warning("dropping event for slow subscriber", extra={"type": event.type})

    async def recover(self, db: Database, *, resume: bool = True) -> dict[str, int]:
        """Analyses left pending/running by a previous process are resumed, or with
        resume=False marked as interrupted."""
        resumed = abandoned = 0
        rows: list[Analysis] = []
        async with db.session() as s:
            repo = AnalysisRepository(s)
            rows = await repo.find_unfinished()
            for row in rows:
                if not resume:
                    await repo.finish(row.id, status=AnalysisStatus.failed, error=INTERRUPTED)
                    abandoned += 1
                elif row.attempts >= self.max_attempts:
                    await repo.finish(
                        row.id,
                        status=AnalysisStatus.failed,
                        error=f"abandoned after {row.attempts} attempts",
                    )
                    abandoned += 1
        for row in rows:
            if resume and row.attempts < self.max_attempts:
                self.start(row.id, resume=True)
                resumed += 1
        if resumed or abandoned:
            log.info("recovery", extra={"resumed": resumed, "abandoned": abandoned})
        return {"resumed": resumed, "abandoned": abandoned}
