<div align="center">

# CV Intelligence API

**An AI agent that reads a CV and writes eight career-analysis reports in parallel, streamed live to the browser.**

[![CI](https://github.com/Amrs03/GP2/actions/workflows/ci.yml/badge.svg)](https://github.com/Amrs03/GP2/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-agent-1C3C3C)
![JavaScript](https://img.shields.io/badge/front_end-HTML%2FCSS%2FJS-F7DF1E?logo=javascript&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15+-4169E1?logo=postgresql&logoColor=white)

</div>

---

A uv-managed FastAPI service with a LangGraph agent that turns a CV into eight analysis sections:
professional summary, career field suggestions, improvement tips, career trajectory, skill
half-life, interview questions, AI automation risk and cognitive style. The LLM provider is
switchable between **Anthropic** and **Ollama** (and a deterministic **fake** for tests and
key-less development). PostgreSQL stores CVs, analyses and LangGraph checkpoints.

## Highlights

- **Eight parallel workers.** After one profile-extraction step, all eight sections run at the same time in a single LangGraph superstep.
- **Live token streaming.** Server-Sent Events carry the model's output as it is written, and the web front end renders each card from partial JSON while it is still arriving.
- **Switchable providers.** Use Anthropic (Claude) or a self-hosted Ollama model, and change the provider or model on any single request.
- **Resilient jobs.** Progress is checkpointed in PostgreSQL. Runs left unfinished by a restart resume where they stopped, and one failed section gives a `partial` result instead of a crash.
- **English and Arabic.** Arabic/Latin script detection, Arabic output, and a right-to-left UI.
- **Fair by design.** The prompts forbid using age, gender, ethnicity, religion, nationality, marital status, disability or appearance.
- **Production-ready.** API-key auth, rate limiting, structured JSON logs, a Docker image, Compose stack and CI.

## Tech stack

| Layer | Technologies |
|---|---|
| API | FastAPI, Pydantic v2, SSE, uvicorn |
| Agent | LangGraph, LangChain (Anthropic / Ollama), Postgres checkpointer |
| Data | PostgreSQL, SQLAlchemy 2 async, psycopg 3, Alembic |
| Ingestion | pdfplumber, pypdf, python-docx |
| Front end | Plain HTML, CSS and JavaScript (ES modules, no build step), served by FastAPI |
| Tooling | uv, ruff, mypy, pytest, Docker, GitHub Actions |

## Contents

[Quick start](#quick-start) · [API](#api) · [How it works](#how-it-works) · [Web front end](#web-front-end) · [Development](#development) · [Docker](#docker) · [Project layout](#project-layout)

## Architecture

```
client ──► POST /v1/analyses ──► 202 {analysis_id}
       ──► GET  /v1/analyses/{id}          (poll)        ┐   FastAPI ─► LangGraph graph
       ──► GET  /v1/analyses/{id}/stream   (SSE events)  ┘   validate ─► extract_profile ─► 8 sections in parallel ─► aggregate
```

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/) 0.12+, PostgreSQL 15+ (local via Docker, or any
hosted database), and a running Ollama server (default, see [docs/ollama-setup.md](docs/ollama-setup.md))
or an Anthropic API key. [docs/database.md](docs/database.md) walks through the local database step
by step, Windows included.
Requirements: [uv](https://docs.astral.sh/uv/) 0.12+, PostgreSQL 15+ (a Neon or local database),
and a running Ollama server (default, see [docs/ollama-setup.md](docs/ollama-setup.md)) or an
Anthropic API key.
Requirements: [uv](https://docs.astral.sh/uv/) 0.12+, PostgreSQL 15+ (local via Docker, or any
hosted database), and either an Anthropic API key or a running Ollama server.
[docs/database.md](docs/database.md) walks through the local database step by step, Windows included.

```bash
cp .env.example .env            # fill in API_KEYS, POSTGRES_PASSWORD (+ the URLs) and a provider
uv sync                         # creates .venv with Python 3.13 and all dependencies
docker compose up -d --wait db  # local PostgreSQL 17 on 127.0.0.1:5432 (or: make db-up)
uv run alembic upgrade head     # application tables
uv run cv-agent setup-checkpointer   # LangGraph checkpoint tables (once per database)
uv run cv-agent doctor          # checks database, provider and checkpoint tables
uv run cv-agent serve --reload  # http://localhost:8000/docs
```

Analyse a file without the API (useful for prompt work):

```bash
uv run cv-agent analyze path/to/cv.pdf
uv run cv-agent analyze path/to/cv.docx --sections professional_summary improvement_tips --language ar
uv run cv-agent analyze path/to/cv.txt --provider ollama
```

### Providers

| `LLM_PROVIDER` | Needs | Notes |
|---|---|---|
| `anthropic` | `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` (default `claude-sonnet-5-5`) | Structured output via Anthropic JSON schema. Leave `LLM_TEMPERATURE` unset: Claude 5 models reject overrides. |
| `ollama` (default) | `OLLAMA_BASE_URL`, `OLLAMA_MODEL` (default `qwen3.5:4b`) | Local, Arabic and English. Thinking is off (`OLLAMA_REASONING=false`) and the schema is shown in the prompt. `LLM_MAX_CONCURRENCY` defaults to 2. Setup: [docs/ollama-setup.md](docs/ollama-setup.md). |
| `fake` | nothing | Returns packaged fixtures instantly. Used by the test suite and CI; `FAKE_DELAY_S` simulates latency. |

A request can override the provider and model (`"provider": "ollama"`, `"model": "..."`), so a
website can offer a fast and a quality tier from one deployment.

## API

All `/v1` routes require `X-API-Key: <key>` (or `Authorization: Bearer <key>`). Keys come from the
comma-separated `API_KEYS` setting; rotate by adding the new key, deploying, then removing the old
one. The key identifies the calling application, not an end user: call this API from your website's
backend, never from the browser.

| Method | Path | Purpose |
|---|---|---|
| GET | `/healthz`, `/readyz` | liveness; readiness (database, optional provider ping) |
| GET | `/v1/meta` | active provider, model, versions, section names |
| POST | `/v1/cvs` | upload a PDF, DOCX, TXT or Markdown file (multipart `file`) |
| POST | `/v1/cvs/text` | submit CV text as JSON |
| GET | `/v1/cvs/{cv_id}` | metadata; `?include_text=true` adds the extracted text |
| DELETE | `/v1/cvs/{cv_id}` | delete the CV, its analyses and their checkpoints |
| POST | `/v1/cvs/{cv_id}/analyses` | start an analysis; body `{sections?, output_language?, provider?, model?}` |
| POST | `/v1/analyses` | upload and analyse in one call (multipart; options as form fields) |
| POST | `/v1/analyses/text` | text and analyse in one call (JSON) |
| GET | `/v1/analyses/{id}` | status, progress, profile and the sections finished so far |
| GET | `/v1/analyses/{id}/stream` | Server-Sent Events: `snapshot`, `started`, `profile_started`, `profile_delta`*, `profile_ready`, `section_started` (with `worker`), `section_delta`*, `section_completed` (with payload), `section_failed`, then `completed` / `partial` / `failed` |
| GET | `/v1/analyses?cv_id=&status=&limit=&cursor=` | list, newest first |
| DELETE | `/v1/analyses/{id}` | delete one analysis |

\* **Token streaming.** The agent streams the model's output as it is written. `profile_delta`
and `section_delta` carry `{"delta": "...", "chars": <total so far>, "reset": <bool>}`, coalesced
to roughly ten events per second per section; `reset` is true when the model starts over (a
schema-repair round). Concatenate the deltas to get the JSON document the model is producing;
the final `section_completed` payload is authoritative. The web front end parses the partial
JSON on the fly and renders each card while it is being written.

**Eight workers, one per section.** After the profile is extracted, LangGraph fans out to the
eight section nodes in a single superstep; each runs as its own concurrent task with a fixed
worker id (1 = professional summary … 8 = cognitive style), announced by `section_started`
`{"worker": n, "at": <unix time>}`. Concurrency is bounded by `LLM_MAX_CONCURRENCY`, which
defaults to at least eight for Anthropic so no worker ever queues behind another. For Ollama it
defaults to 2 because a stock Ollama server answers one request at a time; raise it together with
`OLLAMA_NUM_PARALLEL` on the server to get true eight-way parallelism there. The front end draws
a workers timeline from these events. These are asyncio tasks, not OS threads: the work is
network I/O, and threads would not add concurrency.

Errors always look like `{"error": {"code": "...", "message": "...", "details": {...}, "request_id": "..."}}`,
and every response carries an `X-Request-ID` header. Interactive docs live at `/docs` (hidden when
`APP_ENV=prod` unless `EXPOSE_DOCS=true`). `docs/api.http` has ready-to-run requests.

### Typical website flow

1. `POST /v1/analyses` with the uploaded file → `202` with `analysis_id`, `poll_url`, `stream_url`.
2. Open `stream_url` with `EventSource` (through your backend); render `section_delta` text as
   it streams and replace it with the `section_completed` payload, or poll `poll_url` every two
   seconds if you only need finished sections.
3. On the terminal event, `GET /v1/analyses/{id}` for the complete object.

A full eight-section analysis takes roughly 60 to 120 seconds on Anthropic (about 40k input and
20k output tokens for a two-page CV) and longer on CPU-only Ollama; the `sections` option lets you
request a cheap subset first.

### The eight sections

Each section carries `confidence` (0 to 1) and `evidence` (short quotes from the CV).
`automation_risk` and `cognitive_style` also carry a fixed `disclaimer`. The schemas are in
`src/cv_agent/agent/schemas.py` and appear in the OpenAPI document.

Prompts forbid inferring or using age, gender, ethnicity, religion, nationality, marital status,
disability or appearance, and profile extraction drops those fields even when the CV contains them.

## How it works

- **Ingestion** (`src/cv_agent/ingestion/`): type sniffing by magic bytes, text extraction with
  pdfplumber (pypdf fallback), python-docx (tables included) or plain text; normalisation,
  Arabic/Latin script detection, a quality heuristic, and de-duplication by text hash.
- **Agent** (`src/cv_agent/agent/`): a LangGraph `StateGraph`. `extract_profile` produces a
  structured `CandidateProfile`; the requested sections then run **in parallel** in one superstep,
  each as its own node with a Pydantic schema; `aggregate` computes `completed`, `partial` or
  `failed`. A failing section records an error instead of failing the run.
- **LLM layer** (`src/cv_agent/llm/`): one factory for all providers, a `StructuredCaller` that
  enforces schemas, repairs one invalid response, limits concurrency with a semaphore, applies
  timeouts and captures token usage.
- **Jobs** (`src/cv_agent/jobs/`): the API returns `202` and an in-process task runs the graph
  with LangGraph's `updates` + `messages` stream modes, so every LLM token is observed as it is
  produced. Progress is persisted after every node and published to SSE subscribers, tokens as
  coalesced deltas. On SIGTERM the server
  waits `JOB_SHUTDOWN_GRACE_S` for in-flight runs; on startup it resumes runs that a previous
  process left behind from their LangGraph checkpoint (up to `JOB_MAX_ATTEMPTS`).
- **Persistence**: SQLAlchemy 2 (async, psycopg 3) with Alembic migrations for `cvs` and
  `analyses`; the LangGraph `AsyncPostgresSaver` uses the same database. Checkpoints are deleted
  when an analysis completes (`CHECKPOINT_RETENTION=on_completion`) and kept for failed runs until
  `cv-agent prune-checkpoints` removes them.

### Operational notes

- **Single process.** The job manager is in-process, so run one uvicorn worker per container and
  scale by replicas. A Redis-backed worker queue is the upgrade path if you need more.
- **Neon / PgBouncer.** Connections disable server-side prepared statements; migrations and
  `setup-checkpointer` prefer `DATABASE_URL_DIRECT` when set.
- **SSE behind proxies.** Streams send a ping every 15 s. Raise idle timeouts on load balancers
  (AWS ALB defaults to 60 s), disable buffering on nginx (`proxy_buffering off`,
  `X-Accel-Buffering: no`), and keep `--timeout-keep-alive` above the ping interval.
- **Privacy.** CV text and model outputs are never logged. `DELETE` endpoints are hard deletes.
  `CV_RETENTION_DAYS` plus `cv-agent purge-cvs` implements a retention policy.

## Web front end

The API serves a plain HTML, CSS and JavaScript front end (no framework, no build step) from
`src/cv_agent/ui/` at the root URL. Upload or paste a CV, pick sections and language, and watch
the eight cards being written token by token over the SSE stream. It also lists recent analyses
and lets you reopen or delete them. Arabic output switches the analysis view to right-to-left.

```bash
make dev              # API and front end on :8000
open http://localhost:8000
```

On first visit the page asks for an API key: paste one of the keys in `API_KEYS`. It is kept in
that browser's `localStorage` and sent as `X-API-Key`; the progress stream is read with
`fetch()` so it can carry the header too. Set `SERVE_UI=false` to run the API without the page,
for example when your own website calls it from its backend.

| File | Role |
| --- | --- |
| `index.html`, `app.css` | page skeleton and styles |
| `js/app.js` | state, form, history, SSE event handling, rendering loop |
| `js/api.js` | API calls and the fetch-based SSE reader |
| `js/view.js` | analysis header, workers timeline, profile, section grid, event log |
| `js/sections.js` | one renderer per section (add one here when a section is added to the API) |
| `js/partial-json.js` | parses half-written JSON so cards render while the model is typing |

## Development

```bash
make lint        # ruff format --check + ruff check
make fmt         # format and autofix
make typecheck   # mypy
make test-unit   # fast tests, no database
make test        # everything (needs TEST_DATABASE_URL pointing at a throwaway database)
LIVE_PROVIDER=anthropic uv run pytest tests/live   # one real structured call
make fixtures    # regenerate tests/fixtures (synthetic English and Arabic CVs)
uv run python scripts/make_fake_fixtures.py        # regenerate the fake provider's answers
```

Tests under `tests/api` and `tests/integration` run against `TEST_DATABASE_URL` and recreate the
schema at session start, so point it at a database you can wipe. Everything else runs with the
fake provider and an in-memory checkpointer.

## Docker

```bash
docker build -t cv-agent-api .
docker compose up -d --wait db       # just Postgres (credentials from .env)
docker compose up --build            # Postgres + API on :8000 (runs migrations first)
docker compose --profile ollama up   # adds an Ollama server; pull a model once:
docker compose exec ollama ollama pull qwen3.5:4b
```

The image is a multi-stage build (uv builder, `python:3.13-slim` runtime, non-root user). Set
`APP_ENV=prod`, `API_KEYS`, `DATABASE_URL` and provider variables in the environment of your
platform (ECS, Cloud Run, Kubernetes, Fly.io). Run `alembic upgrade head` and
`cv-agent setup-checkpointer` as a release step.

## Project layout

```
src/cv_agent/
  main.py bootstrap.py cli.py config.py logging.py errors.py
  api/        deps.py (auth, sessions) middleware.py router.py routes/ schemas/
  ingestion/  extractors.py normalize.py service.py
  llm/        factory.py structured_call.py fake.py fake_fixtures/ prompts/
  agent/      schemas.py state.py nodes.py graph.py runner.py checkpointer.py local.py
  db/         engine.py models.py repositories.py
  jobs/       manager.py maintenance.py
  ui/         index.html app.css js/ (the web front end, served at /)
migrations/   Alembic
tests/        unit/ agent/ api/ integration/ live/ fixtures/
```

See `PLAN.md` for the design decisions and phase history.
