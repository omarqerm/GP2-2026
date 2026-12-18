from __future__ import annotations

import statistics
import time
from collections import deque
from dataclasses import dataclass
from typing import Any

import httpx

from cv_agent.config import Settings


@dataclass(frozen=True)
class RequestSample:
    at: float
    method: str
    route: str
    status: int
    ms: float


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return round(ordered[index], 1)


def summarize(values: list[float]) -> dict[str, float]:
    return {
        "avg_ms": round(statistics.fmean(values), 1) if values else 0.0,
        "p50_ms": _percentile(values, 50),
        "p95_ms": _percentile(values, 95),
        "max_ms": round(max(values), 1) if values else 0.0,
    }


class LatencyRecorder:
    def __init__(self, size: int = 5000) -> None:
        self.started = time.time()
        self._samples: deque[RequestSample] = deque(maxlen=size)

    def record(self, method: str, route: str, status: int, ms: float) -> None:
        self._samples.append(RequestSample(time.time(), method, route, status, ms))

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        items = list(self._samples)[-limit:]
        return [
            {"at": s.at, "method": s.method, "route": s.route, "status": s.status, "ms": s.ms}
            for s in reversed(items)
        ]

    def by_route(self) -> list[dict[str, Any]]:
        groups: dict[tuple[str, str], list[RequestSample]] = {}
        for sample in self._samples:
            groups.setdefault((sample.method, sample.route), []).append(sample)
        rows = []
        for (method, route), samples in groups.items():
            rows.append(
                {
                    "method": method,
                    "route": route,
                    "count": len(samples),
                    "errors": sum(1 for s in samples if s.status >= 500),
                    **summarize([s.ms for s in samples]),
                }
            )
        return sorted(rows, key=lambda r: r["p95_ms"], reverse=True)


async def ollama_status(settings: Settings) -> dict[str, Any]:
    base = settings.ollama_base_url.rstrip("/")
    status: dict[str, Any] = {
        "base_url": base,
        "model": settings.ollama_model,
        "reachable": False,
        "version": None,
        "response_ms": None,
        "model_pulled": False,
        "model_loaded": False,
        "loaded_models": [],
        "error": None,
    }
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            version = await client.get(f"{base}/api/version")
            status["response_ms"] = round((time.perf_counter() - started) * 1000, 1)
            version.raise_for_status()
            status["reachable"] = True
            status["version"] = version.json().get("version")
            tags = await client.get(f"{base}/api/tags")
            running = await client.get(f"{base}/api/ps")
    except Exception as exc:
        status["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
        return status

    wanted = {settings.ollama_model, f"{settings.ollama_model}:latest"}
    if tags.status_code == 200:
        names = {m.get("name", "") for m in tags.json().get("models", [])}
        status["model_pulled"] = bool(wanted & names)
    if running.status_code == 200:
        loaded = [
            {
                "name": m.get("name"),
                "size_vram": m.get("size_vram"),
                "size": m.get("size"),
                "expires_at": m.get("expires_at"),
            }
            for m in running.json().get("models", [])
        ]
        status["loaded_models"] = loaded
        status["model_loaded"] = any(m["name"] in wanted for m in loaded)
    return status
