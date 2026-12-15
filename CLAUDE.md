# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

CV Intelligence API: a uv-managed FastAPI service (`src/cv_agent`) with a LangGraph agent that
turns a CV into eight analysis sections, switchable between Anthropic and Ollama, backed by
PostgreSQL (Neon in dev). `PLAN.md` holds the design decisions; `README.md` the user-facing docs.

## Commands

```bash
uv sync                                   # install (Python 3.13 pinned in .python-version)
uv run cv-agent serve --reload            # API on :8000, docs at /docs
uv run cv-agent analyze <cv file> [--sections ...] [--provider fake|anthropic|ollama] [--language en|ar|auto]
uv run cv-agent doctor                    # DB + provider + checkpoint-table check
uv run alembic upgrade head               # app tables;  make revision m="msg" to autogenerate
uv run cv-agent setup-checkpointer        # LangGraph tables (once per database)
make lint | make fmt | make typecheck     # ruff / ruff --fix / mypy
make test-unit                            # tests/unit + tests/agent, no network
make test                                 # all; api+integration need TEST_DATABASE_URL
uv run pytest tests/api/test_analyses.py::test_stream_emits_progress_then_terminal   # one test
LIVE_PROVIDER=anthropic uv run pytest tests/live    # real provider smoke test
make web-install && make web                        # Angular front end on :4200 (needs the API on :8000)
cd web && npx ng build && npx ng test --watch=false  # front end build / unit test (vitest)
```

`.env` holds real secrets and is gitignored; `.env.example` documents every setting. Tests load
`.env` for `TEST_DATABASE_URL` only and otherwise build their own `Settings`
(`llm_provider=fake`, `checkpointer=memory`, `max_upload_mb=1`, keys `test-key-1`/`test-key-2`).

## Architecture (what you need to read across files to understand)

- **Request → job → graph.** Routes in `api/routes/analyses.py` create an `analyses` row, commit
  explicitly, then call `app.state.jobs.start(id)`. `jobs/manager.py` runs
  `agent/runner.py:AnalysisRunner.run` as an asyncio task. The runner streams the LangGraph graph
  with `stream_mode=["updates", "messages"]` and is the only thing that writes progress to the
  row and publishes SSE events; graph nodes (`agent/nodes.py`) only call the LLM and return state
  updates. The `messages` mode makes LangGraph attach a streaming callback, which upgrades the
  nodes' plain `ainvoke` calls to token streaming; the runner coalesces tokens per node into
  `section_delta` / `profile_delta` events (`STREAM_FLUSH_CHARS` / `STREAM_FLUSH_S`). The
  `StructuredCaller` tags each call with `llm_attempt` metadata so a repair round shows up as a
  `reset` delta instead of garbage appended to the first answer. Nodes also write lifecycle
  markers (`profile_started`, `section_started` with `worker`) to LangGraph's `custom` stream via
  `get_stream_writer()`; `agent/nodes.py:WORKER_OF` fixes worker ids 1..8 to section names.
- **Parallelism**: the eight section nodes are one LangGraph superstep, so they run as eight
  concurrent asyncio tasks; `Settings.effective_llm_concurrency` keeps the semaphore at least
  `len(SECTIONS)` for Anthropic/fake. `tests/agent/test_graph.py` asserts all eight start within
  100 ms and reach `max_concurrent_seen == 8`. Do not "parallelise" further with threads: the
  calls are network-bound and the checkpointer is asyncio-only.
- **Graph shape** (`agent/graph.py`): `validate_input → extract_profile → [requested sections in
  parallel] → aggregate`. Section nodes catch `LLMCallError` and record it in `state["errors"]`
  so one failure yields `partial`, not a crash. `aggregate` decides `completed|partial|failed`.
- **Provider switch** (`llm/factory.py`): `build_chat_model` returns a `ModelSpec`;
  `bootstrap.py:GraphRegistry` caches a compiled graph per (provider, model) sharing one
  checkpointer, so a request may override the provider. Anthropic uses `method="json_schema"`
  and no `temperature` (Claude 5 rejects it). Ollama is the default (`qwen3.5:4b`): it sends
  `think: false` and sets `ModelSpec.schema_in_prompt`, and `structured_call.salvage_json` recovers
  JSON wrapped in `<think>` text or fences before the repair round. All calls go through
  `llm/structured_call.py:StructuredCaller` (schema validation, one repair round, semaphore,
  timeout, usage capture). The `fake` provider serves `llm/fake_fixtures/*.json`, regenerated
  from the schemas by `scripts/make_fake_fixtures.py`.
- **Resources** are created in `bootstrap.py:startup` and hung on `app.state` (`db`, `saver`,
  `graph_for`, `model_name_for`, `jobs`, `delete_checkpoints`). Shutdown runs closers in reverse,
  so the job manager drains first. Startup ends with `jobs.recover(db)`, which resumes unfinished
  analyses from their checkpoint (`thread_id == analysis_id`).
- **Database**: SQLAlchemy async + psycopg 3 with `prepare_threshold=None` (PgBouncer/Neon
  safe). `db/repositories.py` keeps JSONB section writes atomic (`result || {...}`,
  `array_remove` + `array_append`) so resumed runs are idempotent. LangGraph checkpoint tables are
  not Alembic-managed; `agent/checkpointer.py` creates them via `saver.setup()` on the direct URL.
- **Ingestion** (`ingestion/`): magic-byte sniffing, pdfplumber→pypdf, python-docx with tables,
  NFKC normalisation, Arabic/Latin script ratio, quality heuristic, SHA-256 dedupe.

## Front end (`web/`)

Angular 22, standalone + signals + zoneless, plain CSS, no router. `web/proxy.conf.mjs` maps
`/api/*` to the API and injects the API key read from `../.env`, so the browser never holds it.
`api.service.ts` wraps the endpoints and the SSE stream (every event name must be listed in its
`EVENT_TYPES`, or `EventSource` silently drops it); `app.ts` owns all state (form, history, the
open analysis, live events, per-section `drafts` of streamed JSON); `partial-json.ts` parses a
half-written document so cards render while the model is still typing; `analysis-view` renders progress, profile and the
grid; `section-card` renders each of the eight payloads with `@switch` on the section name.
Adding a section to the API means adding it to `models.ts:SECTIONS` and a `@case` in
`section-card.html`. Arabic output flips the analysis view to `dir="rtl"`.

## Conventions and gotchas

- Logs are JSON on **stderr** (stdout is reserved for CLI output). Never log CV text, profiles or
  model outputs.
- Prompts live in `llm/prompts/`; bump `PROMPT_VERSION` in `prompts/base.py` when changing them
  (it is stamped on every analysis). Fairness rules in `SYSTEM_BASE` are deliberate: keep them.
- Section output schemas are in `agent/schemas.py`; adding a section means: schema +
  `SECTION_SCHEMAS`, prompt in `prompts/sections.py`, name in `config.SECTIONS`, state key in
  `agent/state.py`, a fixture via `scripts/make_fake_fixtures.py`.
- Keep lists in schemas bounded in the prompt text (the skill half-life section overflowed the
  output budget once); `LLM_MAX_TOKENS` defaults to 8192.
- The fake provider streams too (`FakeChatModel._astream`, `chunk_chars`), so SSE tests assert on
  real deltas; `tests/api/test_analyses.py` uses a slower fake so the subscription exists before
  the first token.
- Provider names arrive as strings from requests: always coerce with `Provider(x)` before
  comparing to the enum.
- `uv` is pinned to `>=0.12,<0.14` with a 7-day `exclude-newer` cooldown; `uv lock --check`
  runs in CI, so commit `uv.lock` with any dependency change.
- Single-process job model: do not run uvicorn with `--workers > 1`; scale by replicas.
