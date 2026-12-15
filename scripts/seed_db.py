"""Seed a running API with two sample analyses (the English and Arabic fixture CVs).

Uses the `fake` provider by default, so it needs no model and finishes in seconds; the rows land
in the database exactly as real runs would, which gives the front end's history something to
show and checks the whole API -> job -> database path.

    uv run cv-agent serve              # in one terminal
    uv run python scripts/seed_db.py   # in another (reads API_KEYS from .env)
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = [ROOT / "tests" / "fixtures" / "cv_en.pdf", ROOT / "tests" / "fixtures" / "cv_ar.docx"]
TERMINAL = {"completed", "partial", "failed"}


def main() -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Seed the API with two sample analyses.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--provider", default="fake", help="fake | ollama | anthropic")
    parser.add_argument("--timeout", type=float, default=300.0, help="seconds to wait per run")
    args = parser.parse_args()

    api_key = os.environ.get("API_KEYS", "").split(",")[0].strip()
    if not api_key:
        print("API_KEYS is not set in .env", file=sys.stderr)
        return 2

    failed = 0
    with httpx.Client(base_url=args.base_url, headers={"X-API-Key": api_key}, timeout=30) as http:
        for path in FIXTURES:
            with path.open("rb") as fh:
                r = http.post(
                    "/v1/analyses",
                    files={"file": (path.name, fh)},
                    data={"provider": args.provider, "output_language": "auto"},
                )
            r.raise_for_status()
            analysis_id = r.json()["analysis_id"]
            deadline = time.monotonic() + args.timeout
            status = "queued"
            while time.monotonic() < deadline:
                status = http.get(f"/v1/analyses/{analysis_id}").json()["status"]
                if status in TERMINAL:
                    break
                time.sleep(1)
            failed += status != "completed"
            print(f"{path.name}: analysis {analysis_id} -> {status}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
