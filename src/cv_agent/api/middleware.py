from __future__ import annotations

import logging
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from cv_agent.logging import request_id_var
from cv_agent.monitoring import LatencyRecorder

log = logging.getLogger("cv_agent.access")

_TRACKED_PREFIXES = ("/v1/", "/auth/")
_DOCS_PATHS = ("/docs", "/redoc")

# Standard browser protections, sent with every answer.
_SECURITY_HEADERS = {
    b"x-content-type-options": b"nosniff",  # do not guess file types
    b"x-frame-options": b"DENY",  # other sites cannot show ours inside a frame
    b"referrer-policy": b"same-origin",  # do not tell other sites which page a visitor was on
}
# Only run scripts that come from our own server, so injected code does not run.
_CONTENT_POLICY = (
    b"default-src 'self'; "
    b"style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    b"font-src 'self' https://fonts.gstatic.com; "
    b"img-src 'self' data: blob:; "
    b"object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)


def _security_headers(path: str) -> dict[bytes, bytes]:
    headers = dict(_SECURITY_HEADERS)
    if not path.startswith(_DOCS_PATHS):  # the API docs page loads its scripts from a CDN
        headers[b"content-security-policy"] = _CONTENT_POLICY
    if path.startswith(_TRACKED_PREFIXES):  # CV data and tokens: never kept in a browser cache
        headers[b"cache-control"] = b"no-store"
    else:  # the browser asks if a page or script changed, so an update never mixes with old files
        headers[b"cache-control"] = b"no-cache"
    return headers


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp, recorder: LatencyRecorder | None = None) -> None:
        self.app = app
        self.recorder = recorder

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        request_id = headers.get("x-request-id") or uuid.uuid4().hex
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_holder = {"status": 0}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                ms = (time.perf_counter() - started) * 1000
                raw = list(message.get("headers", []))
                raw.append((b"x-request-id", request_id.encode()))
                raw.append((b"server-timing", f"app;dur={ms:.1f}".encode()))
                present = {name.lower() for name, _ in raw}
                extra = _security_headers(scope.get("path", ""))
                raw.extend((k, v) for k, v in extra.items() if k not in present)
                message["headers"] = raw
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
            path = scope.get("path", "")
            if not path.endswith(("/healthz", "/readyz")):
                log.info(
                    "request",
                    extra={
                        "method": scope.get("method"),
                        "path": path,
                        "status": status_holder["status"],
                        "ms": elapsed_ms,
                    },
                )
            if self.recorder is not None and path.startswith(_TRACKED_PREFIXES):
                route = _template(path, scope.get("path_params") or {})
                self.recorder.record(
                    str(scope.get("method")), route, status_holder["status"], elapsed_ms
                )
            request_id_var.reset(token)


def _template(path: str, params: dict[str, object]) -> str:
    parts = path.split("/")
    by_value = {str(v): k for k, v in params.items()}
    return "/".join(f"{{{by_value[p]}}}" if p in by_value else p for p in parts)
