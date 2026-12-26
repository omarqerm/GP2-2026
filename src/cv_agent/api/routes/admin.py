from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select

from cv_agent import __version__
from cv_agent.accounts import Accounts, Principal
from cv_agent.api.deps import AdminDep, SessionDep, SettingsDep
from cv_agent.api.schemas.accounts import UserOut, UserUpdateIn
from cv_agent.api.schemas.common import ERROR_RESPONSES
from cv_agent.db.models import Analysis, Role, User
from cv_agent.errors import ForbiddenError, NotFoundError
from cv_agent.ingestion import tempstore
from cv_agent.monitoring import ollama_status, summarize

router = APIRouter(prefix="/admin", tags=["admin"], responses=ERROR_RESPONSES)


@router.get("/system", summary="Health of the database, Ollama and the job queue")
async def system(request: Request, settings: SettingsDep, _: AdminDep) -> dict[str, Any]:
    database: dict[str, Any] = {"ok": False, "response_ms": None, "error": None}
    started = time.perf_counter()
    try:
        await request.app.state.db.ping()
        database["ok"] = True
    except Exception as exc:
        database["error"] = type(exc).__name__
    database["response_ms"] = round((time.perf_counter() - started) * 1000, 1)

    upload_dir = tempstore.base_dir(settings.upload_tmp_dir)
    return {
        "version": __version__,
        "provider": settings.llm_provider.value,
        "model": settings.active_model,
        "uptime_s": round(time.time() - request.app.state.latency.started),
        "database": database,
        "ollama": await ollama_status(settings),
        "jobs": {"running": request.app.state.jobs.running_count},
        "uploads_waiting_for_deletion": len(list(upload_dir.glob(f"{tempstore.PREFIX}*"))),
    }


@router.get("/metrics", summary="Per-request latency and analysis timings")
async def metrics(
    request: Request,
    session: SessionDep,
    _: AdminDep,
    days: Annotated[int, Query(ge=1, le=365)] = 7,
) -> dict[str, Any]:
    recorder = request.app.state.latency
    since = datetime.now(UTC) - timedelta(days=days)

    counts = await session.execute(
        select(Analysis.status, func.count())
        .where(Analysis.created_at >= since)
        .group_by(Analysis.status)
    )
    recent = (
        await session.execute(
            select(Analysis.duration_ms, Analysis.token_usage)
            .where(Analysis.created_at >= since, Analysis.duration_ms.is_not(None))
            .order_by(Analysis.created_at.desc())
            .limit(500)
        )
    ).all()

    durations = [float(d) for d, _ in recent if d is not None]
    per_node: dict[str, list[float]] = {}
    for _, usage in recent:
        for node, entry in ((usage or {}).get("per_node") or {}).items():
            if isinstance(entry, dict) and entry.get("elapsed_ms") is not None:
                per_node.setdefault(node, []).append(float(entry["elapsed_ms"]))

    return {
        "window_days": days,
        "requests": {"by_route": recorder.by_route(), "recent": recorder.recent(50)},
        "analyses": {
            "by_status": {status: n for status, n in counts.all()},
            "duration": {"count": len(durations), **summarize(durations)},
            "per_step": [
                {"step": node, "count": len(values), **summarize(values)}
                for node, values in sorted(per_node.items())
            ],
        },
    }


@router.get("/users", response_model=list[UserOut], summary="List user accounts")
async def list_users(
    session: SessionDep,
    _: AdminDep,
    role: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[UserOut]:
    rows = await Accounts(session).list_users(role=role, query=q, limit=limit)
    return [UserOut.model_validate(u) for u in rows]


async def _check_admin_stays(
    accounts: Accounts, principal: Principal, user: User, body: UserUpdateIn
) -> None:
    """Refuses a change that would leave the site without a working admin."""
    demoting = body.role is not None and body.role != Role.admin.value
    disabling = body.is_active is False
    if not demoting and not disabling:
        return
    if user.id == principal.user_id:
        raise ForbiddenError("You cannot disable or demote your own account")
    is_active_admin = user.role == Role.admin.value and user.is_active
    if is_active_admin and await accounts.count_admins() <= 1:
        raise ForbiddenError("Keep at least one active admin")


@router.patch("/users/{user_id}", response_model=UserOut, summary="Disable, enable or re-role")
async def update_user(
    session: SessionDep, principal: AdminDep, user_id: uuid.UUID, body: UserUpdateIn
) -> UserOut:
    accounts = Accounts(session)
    user = await accounts.get(user_id)
    if user is None:
        raise NotFoundError("User not found")
    await _check_admin_stays(accounts, principal, user, body)

    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password is not None:
        accounts.set_password(user, body.password)
        accounts.clear_failures(user)
    if body.two_factor_enabled is False:
        accounts.disable_two_factor(user)
    # Sign the user out everywhere, so the change works right away.
    if body.is_active is False or body.password is not None:
        await accounts.revoke_all_sessions(user.id)
    await session.commit()
    await session.refresh(user)
    return UserOut.model_validate(user)
