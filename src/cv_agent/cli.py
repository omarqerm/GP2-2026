from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from cv_agent import eventloop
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
        loop="asyncio:SelectorEventLoop" if eventloop.WINDOWS else "auto",
        proxy_headers=True,
        timeout_graceful_shutdown=s.job_shutdown_grace_s,
        timeout_keep_alive=30,
        log_config=None,
    )
    return 0


def _cmd_setup_checkpointer(_: argparse.Namespace) -> int:
    from cv_agent.agent.checkpointer import setup_postgres_checkpointer

    eventloop.run(setup_postgres_checkpointer(get_settings()))
    print("checkpointer tables are ready")
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    from cv_agent.agent.local import analyze_file

    result = eventloop.run(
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

    n = eventloop.run(prune_checkpoints(get_settings(), older_than_days=args.days))
    print(f"pruned checkpoints for {n} finished analyses")
    return 0


def _cmd_purge_cvs(args: argparse.Namespace) -> int:
    from cv_agent.jobs.maintenance import purge_cvs

    n = eventloop.run(purge_cvs(get_settings(), older_than_days=args.days))
    print(f"purged {n} CVs")
    return 0


def _cmd_create_user(args: argparse.Namespace) -> int:
    import getpass

    from cv_agent.jobs.maintenance import create_user
    from cv_agent.security import PASSWORD_RULE, check_password_rules

    print(PASSWORD_RULE)
    password = args.password or getpass.getpass("Password: ")
    try:
        check_password_rules(password)
    except ValueError:
        print("this password does not follow the rule above", file=sys.stderr)
        return 2
    message = eventloop.run(
        create_user(
            get_settings(),
            email=args.email,
            password=password,
            first_name=args.first_name,
            last_name=args.last_name,
            role=args.role,
        )
    )
    print(message)
    return 0


def _cmd_unlock_user(args: argparse.Namespace) -> int:
    from cv_agent.jobs.maintenance import unlock_user

    print(eventloop.run(unlock_user(get_settings(), email=args.email)))
    return 0


def _cmd_doctor(_: argparse.Namespace) -> int:
    from cv_agent.jobs.maintenance import doctor

    return eventloop.run(doctor(get_settings()))


def _cmd_ollama_check(args: argparse.Namespace) -> int:
    from cv_agent.ollama_tools import speed_check

    s = get_settings()
    return speed_check(s, args.model or [s.ollama_model])


def _cmd_ollama_text_model(args: argparse.Namespace) -> int:
    from cv_agent.ollama_tools import make_text_model

    return make_text_model(get_settings(), args.source, args.name)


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
    ap.add_argument("--provider", choices=["ollama", "fake"])
    ap.add_argument("--language", choices=["en", "ar", "auto"])
    ap.set_defaults(func=_cmd_analyze)

    pp = sub.add_parser("prune-checkpoints", help="delete checkpoints of old finished analyses")
    pp.add_argument("--days", type=int, default=None)
    pp.set_defaults(func=_cmd_prune_checkpoints)

    cp = sub.add_parser("purge-cvs", help="hard-delete CVs older than the retention window")
    cp.add_argument("--days", type=int, default=None)
    cp.set_defaults(func=_cmd_purge_cvs)

    up = sub.add_parser("create-user", help="create an account, e.g. the first admin")
    up.add_argument("--email", required=True)
    up.add_argument("--first-name", required=True)
    up.add_argument("--last-name", required=True)
    up.add_argument(
        "--role", default="admin", choices=["admin", "hr_manager", "job_seeker", "integrator"]
    )
    up.add_argument("--password", help="leave out to be asked for it")
    up.set_defaults(func=_cmd_create_user)

    un = sub.add_parser(
        "unlock-user", help="lost phone or locked out: turn two-factor off and unlock the account"
    )
    un.add_argument("--email", required=True)
    un.set_defaults(func=_cmd_unlock_user)

    sub.add_parser("doctor", help="check database and provider connectivity").set_defaults(
        func=_cmd_doctor
    )

    oc = sub.add_parser("ollama-check", help="time a short answer and show how much is on the GPU")
    oc.add_argument("--model", action="append", help="repeat to compare models")
    oc.set_defaults(func=_cmd_ollama_check)

    ot = sub.add_parser("ollama-text-model", help="copy a model without its image part")
    ot.add_argument("--source", default="qwen3.5:4b")
    ot.add_argument("--name", default="qwen3.5-4b-text")
    ot.set_defaults(func=_cmd_ollama_text_model)
    return p


def main(argv: list[str] | None = None) -> int:
    configure_logging(get_settings().log_level)
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
