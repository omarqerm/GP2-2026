from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from cv_agent import __version__
from cv_agent.api import ratelimit
from cv_agent.api.middleware import RequestContextMiddleware
from cv_agent.api.router import api_v1, root_router
from cv_agent.config import Settings, get_settings
from cv_agent.errors import AppError
from cv_agent.logging import configure_logging, request_id_var
from cv_agent.monitoring import LatencyRecorder

log = logging.getLogger(__name__)

UI_DIR = Path(__file__).parent / "ui"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        log.info(
            "starting",
            extra={
                "version": __version__,
                "env": settings.app_env,
                "provider": settings.llm_provider,
                "model": settings.active_model,
            },
        )
        from cv_agent.bootstrap import shutdown, startup

        resources = await startup(app, settings)
        try:
            yield
        finally:
            await shutdown(app, resources)
            log.info("stopped")

    app = FastAPI(
        title="CV Intelligence API",
        version=__version__,
        description=(
            "Upload a CV and receive a structured professional summary, career field suggestions, "
            "improvement tips, career trajectory, skill half-life, interview questions, "
            "AI automation risk and cognitive style analysis."
        ),
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.settings = settings
    ratelimit.configure(settings.rate_limit_analyses, settings.rate_limit_login)
    app.state.limiter = ratelimit.limiter

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Location", "Server-Timing", "Content-Disposition"],
    )
    app.state.latency = LatencyRecorder()
    app.add_middleware(RequestContextMiddleware, recorder=app.state.latency)

    _register_error_handlers(app)
    app.include_router(root_router)
    app.include_router(api_v1)
    if settings.serve_ui:
        app.mount("/", StaticFiles(directory=UI_DIR, html=True), name="ui")
    return app


def _plain_error(error: Any) -> dict[str, Any]:
    plain = {k: v for k, v in dict(error).items() if k not in ("ctx", "url")}
    secret = any("password" in str(part) for part in plain.get("loc", ()))
    if secret or not isinstance(plain.get("input"), str | int | float | bool | None):
        plain.pop("input", None)
    return plain


def _register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.envelope(request_id_var.get()))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        err = AppError(
            "Request validation failed",
            status_code=422,
            code="validation_error",
            details={"errors": [_plain_error(e) for e in exc.errors()]},
        )
        return JSONResponse(status_code=422, content=err.envelope(request_id_var.get()))

    from slowapi.errors import RateLimitExceeded

    app.add_exception_handler(RateLimitExceeded, ratelimit.rate_limit_handler)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return JSONResponse(status_code=500, content=AppError().envelope(request_id_var.get()))


app = create_app()
