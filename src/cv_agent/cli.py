"""`cv-agent` command line.

Subcommands: serve, setup-checkpointer, analyze, prune-checkpoints, purge-cvs, doctor.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from cv_agent.config import SECTIONS, get_settings
from cv_agent.logging import configure_logging


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    s = get_settings()
    uvicorn.run(
        "cv_agent.main:app",
        host=args.host or s.host,
        port=args.port or s.port,
        reload=args.reload,
        proxy_headers=True,
        timeout_graceful_shutdown=s.job_shutdown_grace_s,
        timeout_keep_alive=30,
        log_config=None,
    )
    return 0


def _cmd_setup_checkpointer(_: argparse.Namespace) -> int:
    from cv_agent.agent.checkpointer import setup_postgres_checkpointer

    asyncio.run(setup_postgres_checkpointer(get_settings()))
    print("checkpointer tables are ready")
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    from cv_agent.agent.local import analyze_file

    result = asyncio.run(
        analyze_file(
            Path(args.file),
            sections=args.sections,
            provider=args.provider,
            output_language=args.language,
        )
    )
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


def _cmd_prune_checkpoints(args: argparse.Namespace) -> int:
    from cv_agent.jobs.maintenance import prune_checkpoints

    n = asyncio.run(prune_checkpoints(get_settings(), older_than_days=args.days))
    print(f"pruned checkpoints for {n} finished analyses")
    return 0


def _cmd_purge_cvs(args: argparse.Namespace) -> int:
    from cv_agent.jobs.maintenance import purge_cvs

    n = asyncio.run(purge_cvs(get_settings(), older_than_days=args.days))
    print(f"purged {n} CVs")
    return 0


def _cmd_doctor(_: argparse.Namespace) -> int:
    from cv_agent.jobs.maintenance import doctor

    return asyncio.run(doctor(get_settings()))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cv-agent", description="CV Intelligence API tools")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("serve", help="run the API server")
    sp.add_argument("--host")
    sp.add_argument("--port", type=int)
    sp.add_argument("--reload", action="store_true")
    sp.set_defaults(func=_cmd_serve)

    sub.add_parser("setup-checkpointer", help="create LangGraph checkpoint tables").set_defaults(
        func=_cmd_setup_checkpointer
    )

    ap = sub.add_parser("analyze", help="analyze a CV file locally and print JSON")
    ap.add_argument("file")
    ap.add_argument("--sections", nargs="+", choices=SECTIONS)
    ap.add_argument("--provider", choices=["anthropic", "ollama", "fake"])
    ap.add_argument("--language", choices=["en", "ar", "auto"])
    ap.set_defaults(func=_cmd_analyze)

    pp = sub.add_parser("prune-checkpoints", help="delete checkpoints of old finished analyses")
    pp.add_argument("--days", type=int, default=None)
    pp.set_defaults(func=_cmd_prune_checkpoints)

    cp = sub.add_parser("purge-cvs", help="hard-delete CVs older than the retention window")
    cp.add_argument("--days", type=int, default=None)
    cp.set_defaults(func=_cmd_purge_cvs)

    sub.add_parser("doctor", help="check database and provider connectivity").set_defaults(
        func=_cmd_doctor
    )
    return p


def main(argv: list[str] | None = None) -> int:
    configure_logging(get_settings().log_level)
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
