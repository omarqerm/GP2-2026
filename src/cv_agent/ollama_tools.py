"""Helpers for running Ollama well on a small graphics card: a speed check and a text-only copy
of a vision model (the same weights without the image part, so more of it fits on the GPU)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx

from cv_agent.config import Settings

SAMPLE_CV = """Lina Haddad - Data Analyst - Amman, Jordan
Experience
2022-present  Data Analyst, Zain Jordan: built weekly churn dashboards in Power BI used by
12 regional managers; automated SQL reports, saving 6 hours a week.
2019-2022  Junior Analyst, Arab Bank: cleaned and reconciled transaction data in Excel and Python;
prepared monthly KPI packs for the retail team.
Education
BSc Statistics, University of Jordan, 2019
Skills
SQL, Python (pandas), Power BI, Excel, A/B testing, data storytelling
Languages: Arabic (native), English (fluent)
"""

SAMPLE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "summary_en": {"type": "string"},
        "summary_ar": {"type": "string"},
        "top_skills": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["headline", "summary_en", "summary_ar", "top_skills"],
}

SAMPLE_TASK = (
    "Read the CV below and reply with JSON: a one-line headline, a 60-word summary in English, "
    "the same summary in Modern Standard Arabic, and the 5 strongest skills.\n\n<cv>\n"
    + SAMPLE_CV
    + "</cv>"
)


def _base(settings: Settings) -> str:
    return settings.ollama_base_url.rstrip("/")


def _gpu_share(client: httpx.Client, base: str, model: str) -> str:
    for m in client.get(f"{base}/api/ps").json().get("models", []):
        if m.get("name") == model or m.get("model") == model:
            size, vram = m.get("size") or 0, m.get("size_vram") or 0
            pct = round(100 * vram / size) if size else 0
            return f"{pct}% on the graphics card ({size / 1e9:.1f} GB loaded)"
    return "not loaded"


def speed_check(settings: Settings, models: list[str]) -> int:
    base = _base(settings)
    with httpx.Client(timeout=settings.llm_timeout_s) as client:
        print(f"Ollama {client.get(f'{base}/api/version').json().get('version')}")
        for model in models:
            body = {
                "model": model,
                "messages": [{"role": "user", "content": SAMPLE_TASK}],
                "format": SAMPLE_SCHEMA,
                "think": False,
                "stream": False,
                "keep_alive": settings.ollama_keep_alive,
                "options": {"num_ctx": settings.ollama_num_ctx, "num_predict": 600},
            }
            r = client.post(f"{base}/api/chat", json=body)  # first call loads the model
            if r.status_code != 200:
                print(f"{model}: {r.status_code} {r.text[:200]}")
                continue
            out = client.post(f"{base}/api/chat", json=body).json()
            read = out.get("prompt_eval_count", 0) / max(out.get("prompt_eval_duration", 1), 1)
            write = out.get("eval_count", 0) / max(out.get("eval_duration", 1), 1)
            print(f"\n{model}")
            print(f"  where it runs : {_gpu_share(client, base, model)}")
            print(f"  reading speed : {read * 1e9:.0f} tokens/s")
            print(f"  writing speed : {write * 1e9:.1f} tokens/s")
            print(f"  answer        : {out.get('message', {}).get('content', '')[:400]}")
    return 0


def text_only_modelfile(modelfile: str) -> str | None:
    """Drop the vision projector from a Modelfile: every FROM after the first one, plus the
    vision capability. None when the model has no separate projector."""
    kept: list[str] = []
    seen_from = False
    dropped = False
    in_quotes = False
    for line in modelfile.splitlines():
        word = line.strip().split(" ", 1)[0].upper() if not in_quotes else ""
        if word == "FROM":
            if seen_from:
                dropped = True
                continue
            seen_from = True
        elif word == "CAPABILITY" and line.strip().lower().endswith("vision"):
            continue
        if line.count('"""') % 2 == 1:
            in_quotes = not in_quotes
        kept.append(line)
    return "\n".join(kept) + "\n" if dropped else None


def make_text_model(settings: Settings, source: str, target: str) -> int:
    ollama = shutil.which("ollama")
    if ollama is None:
        print("The ollama command was not found. Open a new terminal after installing Ollama.")
        return 1
    with httpx.Client(timeout=60) as client:
        r = client.post(f"{_base(settings)}/api/show", json={"model": source})
    if r.status_code != 200:
        print(f"Could not read {source} from Ollama: {r.text[:200]}")
        return 1
    modelfile = text_only_modelfile(r.json().get("modelfile", ""))
    if modelfile is None:
        print(f"{source} has no separate image part, so there is nothing to remove.")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "Modelfile"
        path.write_text(modelfile, encoding="utf-8")
        done = subprocess.run([ollama, "create", target, "-f", str(path)], check=False)
    if done.returncode != 0:
        return done.returncode
    print(f"\nCreated {target}. Set OLLAMA_MODEL={target} in .env and restart the site.")
    return 0
