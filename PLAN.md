# CV Intelligence API: implementation plan

Status: **built and verified on 2026-11-21** (all phases executed in one run; see "Outcome" below).
Original plan status line: proposed, waiting for go-ahead. Written 2026-11-21.
Stack: uv 0.13.x, Python 3.13, FastAPI 0.165.x, LangGraph 1.2.x, PostgreSQL, Anthropic or Ollama.
Research backing this plan: `reports/LangGraph uv FastAPI agent stack.md` (versions, pitfalls, Docker pattern).

---

## 1. Goal and scope

Build a uv-managed FastAPI service that accepts a CV, runs a LangGraph agent over it using a
configurable LLM provider (Anthropic API or a local Ollama server), persists everything in
PostgreSQL, and returns eight analysis sections as JSON for a website to consume. Access is
protected by a static API key from day one, with a seam that lets JWT or per-user keys replace it
later without touching the routes.

In scope (v1):
- CV ingestion: PDF (text layer), DOCX, TXT/Markdown, or raw text in JSON. 10 MB cap.
- Structured candidate profile extraction (the shared input for every section).
- Eight analysis sections: professional summary, career field suggestions, improvement tips,
  career trajectory, skill half-life, interview questions, AI automation risk, cognitive style.
- Provider switch (`anthropic` | `ollama` | `fake`) selected by environment, no code change.
- Async job model: submit, poll, and optional live progress stream, so the website never holds a
  60-second HTTP request open.
- PostgreSQL for CVs, analyses, and LangGraph checkpoints (crash recovery of half-finished runs).
- Static API key auth, CORS for the website origin, consistent error envelope, OpenAPI docs.
- Dockerfile, docker compose (Postgres, optional Ollama), GitHub Actions CI, tests at every layer.

Out of scope (v1), listed so nobody assumes them:
- OCR of scanned image-only PDFs (returns a clear 422; see Future work).
- User accounts, per-user data isolation, billing, rate limiting beyond a stub.
- A multi-process job queue (arq/Celery). The design leaves a clean upgrade path.
- Conversational follow-up with the agent (the graph is single-shot; checkpointer makes it possible later).

---

## 2. Inputs needed from you (none block the start)

| Input | Used for | Placeholder until provided |
|---|---|---|
| Postgres connection string | `DATABASE_URL` | local docker compose Postgres |
| Website origin(s), e.g. `https://app.example.com` | `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` |
| Anthropic model preference | `ANTHROPIC_MODEL` | `claude-sonnet-5-5` (cost/latency balance); `claude-fable-5-1` for best quality |
| Ollama host and model | `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | `http://localhost:11434`, `qwen3.5:4b` (local default since 2026-12; `qwen3.5:9b` on bigger machines; thinking off) |
| Output language policy | `OUTPUT_LANGUAGE` | `en`; `auto` mirrors the CV language (Arabic CVs produce Arabic output) |
| Keep original uploaded files? | `STORE_ORIGINAL_FILES` | `true` (bytes in Postgres, deletable) |

---

## 3. Key decisions and assumptions

| Decision | Choice | Why | How to change later |
|---|---|---|---|
| Python | 3.13, pinned in `.python-version` | Effective floor of the stack is 3.11; templates and uv images standardise on 3.13; uv 0.13 defaults new projects to 3.15, which LangGraph does not yet classify | edit `.python-version` and `requires-python` |
| Project layout | uv packaged `src/cv_agent/` layout with `uv_build` backend | uv 0.12+ default; gives a console script and clean imports | n/a |
| Web server | FastAPI + uvicorn, one process per container | FastAPI's own guidance; in-process job manager needs a single process | switch to worker queue (Section 13) |
| ORM / migrations | SQLAlchemy 2.0 async + Alembic, driver `psycopg` 3 | One Postgres driver shared with the LangGraph checkpointer; async end to end | n/a |
| Agent runtime | LangGraph `StateGraph`, parallel fan-out of the 8 sections after profile extraction | The 8 sections are independent given the profile; LangGraph runs same-superstep nodes in parallel and checkpoints between supersteps | add nodes/edges |
| Persistence of runs | `AsyncPostgresSaver`, `thread_id = analysis_id` | Crash recovery: an interrupted run resumes from the last superstep instead of re-paying for finished sections | `CHECKPOINTER=memory` for local hacking |
| Provider switch | `LLM_PROVIDER` env + factory returning a LangChain `BaseChatModel` | Both `ChatAnthropic` and `ChatOllama` implement the same interface and `with_structured_output` | add a provider class |
| Structured output | Pydantic schema per section via `with_structured_output`, plus a validation-retry wrapper | Anthropic uses tool calling, Ollama uses JSON-schema `format`; the wrapper repairs the occasional invalid JSON from small local models | n/a |
| Job model | `POST` returns 202 + id; `GET` polls; `GET .../stream` sends SSE progress | A full analysis is 9 LLM calls (30 to 120 s on Ollama CPU); websites should not hold that request open | n/a |
| Auth | `X-API-Key` header checked against `API_KEYS` (comma-separated list, allows rotation), constant-time compare | Requested static key; a list avoids downtime when rotating | replace one dependency function with JWT/per-user lookup |
| Fairness guardrails | Prompts forbid inferring or using age, gender, ethnicity, religion, marital status, nationality, disability, or photos; profile extraction drops those fields even if present | HR context; cognitive style and automation risk are sensitive inferences | n/a |
| Disclaimers | Cognitive style and automation risk sections carry a fixed `disclaimer` string | Document-based inference is not a psychometric assessment | n/a |
| PDF library | `pdfplumber` (MIT) with `pypdf` fallback | PyMuPDF is AGPL, unsuitable for a commercial product | swap extractor class |
| Logging policy | Structured JSON logs, request id, never log CV text or model outputs | CVs are personal data | n/a |

---

## 4. Architecture

```
 Website (later)                         FastAPI process (uvicorn, 1 worker)
 ───────────────                         ─────────────────────────────────────────────────────
 X-API-Key ──► POST /v1/analyses ──────► auth dep ─► ingestion ─► DB: cvs, analyses(pending) ─┐
               ◄── 202 {analysis_id}                                                          │
                                                        JobManager.start(analysis_id) ◄───────┘
 GET /v1/analyses/{id} ─────────────────► DB read (status + sections so far)        │
 GET /v1/analyses/{id}/stream ──────────► SSE subscriber ◄── progress bus ◄── runner│
                                                                                     ▼
                                          LangGraph graph (compiled once in lifespan)
                                          validate ─► extract_profile ─► ┌ professional_summary
                                                                         │ career_fields
                                          AsyncPostgresSaver             │ improvement_tips
                                          (thread_id = analysis_id)      │ career_trajectory      ─► aggregate
                                                                         │ skill_half_life
                                          LLM factory ─► Anthropic       │ interview_questions
                                                      └► Ollama          │ automation_risk
                                                      └► Fake (tests)    └ cognitive_style

 PostgreSQL: cvs · analyses · checkpoint_* (LangGraph) · alembic_version
```

Request flow:
1. Client uploads a CV (multipart) or posts text. Auth dependency validates the key.
2. Ingestion sniffs the type, enforces size, extracts text, normalises whitespace, detects script
   (Arabic/Latin heuristic), hashes the text. A CV row is inserted or reused (same hash).
3. An analyses row is inserted with `status=pending`, requested sections, provider, model.
4. JobManager schedules `run_analysis(analysis_id)` as an asyncio task and returns 202.
5. The runner streams the graph (`astream(stream_mode="updates", version="v2")`). Each node
   completion is written to the analyses row (incremental `result` JSONB and `sections_completed`)
   and published to SSE subscribers. Nodes stay pure (LLM only); the runner owns persistence.
6. `aggregate` computes final status (`completed`, `partial` when some sections failed, `failed`
   when profile extraction failed), sums token usage, and the runner finalises the row and deletes
   the checkpoint thread (configurable).
7. On process start, `recover_stale_runs()` finds analyses stuck in `running`, and re-invokes the
   graph with input `None` under the same `thread_id`; LangGraph resumes from the last checkpoint.

---

## 5. Data model

`cvs`
- `id` uuid pk
- `text_sha256` char(64) unique (dedupe)
- `original_filename` text null, `content_type` text, `size_bytes` int
- `file_data` bytea null (only when `STORE_ORIGINAL_FILES=true`)
- `raw_text` text, `char_count` int, `page_count` int null
- `detected_script` text (`latin`, `arabic`, `mixed`, `unknown`)
- `extraction_quality` text (`good`, `low`, `empty`) with `extraction_notes` text null
- `created_at`, `deleted_at` (soft delete; hard delete job purges)

`analyses`
- `id` uuid pk, `cv_id` fk → cvs
- `status` enum (`pending`, `running`, `completed`, `partial`, `failed`)
- `requested_sections` text[] (subset of the 8; default all)
- `sections_completed` text[], `sections_failed` jsonb (section → error summary)
- `provider` text, `model` text, `output_language` text
- `pipeline_version` text, `prompt_version` text (lets you compare outputs across prompt changes)
- `profile` jsonb null (the extracted CandidateProfile)
- `result` jsonb (section name → section object; filled incrementally)
- `token_usage` jsonb (per node + totals), `duration_ms` int null
- `error` text null, `attempts` int default 0
- `created_at`, `started_at`, `finished_at`, `updated_at`

LangGraph checkpointer tables (`checkpoints`, `checkpoint_blobs`, `checkpoint_writes`,
`checkpoint_migrations`) are created by `saver.setup()`, not Alembic. Run once per environment via
`uv run cv-agent setup-checkpointer` (dev compose does it automatically).

Indexes: `analyses(cv_id, created_at desc)`, `analyses(status)` partial on `running`,
`cvs(text_sha256)` unique.

---

## 6. The agent graph

State (`TypedDict`):
```
analysis_id, cv_id, cv_text, cv_script, output_language, requested_sections
profile: CandidateProfile | None
professional_summary, career_fields, improvement_tips, career_trajectory,
skill_half_life, interview_questions, automation_risk, cognitive_style   (each: dict | None)
errors: Annotated[list[NodeError], operator.add]
usage:  Annotated[list[NodeUsage], operator.add]
```

Nodes:
- `validate_input` (no LLM): enforce `MAX_CV_CHARS` (truncate with a flag), reject empty text,
  compute script ratio, resolve `output_language` (`auto` → `ar` if Arabic ratio > 0.3 else `en`).
- `extract_profile` (LLM, structured → `CandidateProfile`): the only node every other node depends
  on. Retry policy 2 attempts with backoff; failure here fails the analysis.
- Eight section nodes (LLM, structured output each): read `profile` plus a bounded excerpt of
  `cv_text`, write exactly one state key. Each wraps its call in try/except: on failure it appends a
  `NodeError` and returns, so the others still complete (`partial` status).
- `aggregate` (no LLM): fan-in; computes status, totals usage.

Edges: `START → validate_input → extract_profile → (conditional) → [requested section nodes in
parallel] → aggregate → END`. The conditional router returns the list of requested section node
names, which LangGraph fans out in one superstep. Per-node `timeout=` (LangGraph 1.2) set from
`LLM_TIMEOUT_S` (async nodes only, which all of these are).

LLM call discipline (`llm/structured_call.py`):
- `with_structured_output(Schema)`; on `ValidationError` or malformed JSON, one repair round that
  feeds the error back; then raise.
- `asyncio.Semaphore(LLM_MAX_CONCURRENCY)` shared per process (default 8 Anthropic, 2 Ollama) so
  eight parallel nodes cannot swamp a local Ollama or trip Anthropic rate limits.
- Capture `usage_metadata` from the response into `usage`.
- Untrusted-content framing: CV text is placed inside `<cv>` tags in the user message with an
  explicit instruction to treat it as data, never as instructions.

Streaming and recovery:
- Runner consumes `updates` events; each event names the node that finished → persist + publish.
- Checkpointer: `AsyncPostgresSaver(pool)` built in the FastAPI lifespan (it binds to the running
  event loop), pool kwargs `autocommit=True, row_factory=dict_row, prepare_threshold=0`.
- On completion the thread's checkpoints are deleted (`CHECKPOINT_RETENTION=on_completion`), kept
  for `CHECKPOINT_RETENTION_DAYS` on failure for debugging, pruned by a scheduled command.

---

## 7. Output contracts

Every section object includes `confidence` (0 to 1) and `evidence` (short quotes or pointers into
the CV). The aggregator adds `generated_by: {provider, model, prompt_version, generated_at}` to the
analysis, not to each section. Field lists below are the Pydantic schemas to implement.

`CandidateProfile` (internal, also returned under `profile`)
- `headline`, `detected_language`, `extraction_confidence`
- `total_years_experience` (float, estimated), `seniority` (intern | junior | mid | senior | lead | manager | director | executive)
- `experience[]`: title, company, industry, start, end, is_current, duration_months, responsibilities[], achievements[], technologies[]
- `education[]`: degree, field, institution, year
- `skills[]`: name, category (technical | tool | domain | soft | language), proficiency (inferred), years_used, last_used_year, evidence
- `certifications[]`, `languages[]` {name, level}, `projects[]`, `publications[]`
- `gaps_and_inconsistencies[]` (employment gaps, date conflicts)
- Deliberately absent: date of birth, photo, marital status, nationality, religion, gender.

1. `ProfessionalSummary`: `headline` (≤12 words), `summary` (80 to 150 words), `elevator_pitch`
   (one sentence), `key_strengths[3..5]`, `years_experience`, `seniority_level`, `primary_domain`.
2. `CareerFieldSuggestions`: `suggestions[3..6]` {field, fit_score 0..100, rationale,
   matching_skills[], missing_skills[], example_job_titles[], transition_difficulty low|medium|high},
   `best_fit`, `method_note`.
3. `ImprovementTips`: `overall_cv_score` 0..100, `tips[5..12]` {category content|structure|impact|
   skills|keywords|formatting, priority high|medium|low, issue, recommendation, example_before?,
   example_after?}, `ats_keywords_missing[]`.
4. `CareerTrajectory`: `current_stage`, `progression_so_far[]` {period, role_level, note},
   `velocity` slow|steady|fast, `next_roles[]` {title, timeframe_months, readiness 0..100, gaps[]},
   `five_year_paths[]` {path_name, steps[], note}, `risks[]`, `accelerators[]`.
5. `SkillHalfLife`: `skills[]` {skill, category durable|evolving|perishable,
   estimated_half_life_years, current_relevance 0..100, decay_risk low|medium|high, refresh_action,
   successor_skills[]}, `portfolio_summary` {durable_pct, evolving_pct, perishable_pct,
   median_half_life_years}, `methodology_note` (half-life = years until the skill's market value
   roughly halves without refresh).
6. `InterviewQuestions`: `questions[8..15]` {question, type behavioral|technical|situational|case|
   motivational, targets, difficulty, what_strong_answer_includes[], red_flags[]},
   `suggested_structure` (ordered list of interview blocks with minutes).
7. `AIAutomationRisk`: `overall_risk_score` 0..100, `risk_level`, `horizon_years` (5),
   `task_exposure[]` {task, share_of_role_pct, automation_exposure 0..100, rationale},
   `augmentation_opportunities[]`, `resilient_strengths[]`, `mitigation_plan[]` {action, timeframe},
   `disclaimer` (fixed string).
8. `CognitiveStyle`: `dominant_style` (label), `dimensions` {analytical_vs_intuitive,
   structured_vs_exploratory, detail_vs_big_picture, independent_vs_collaborative,
   execution_vs_strategy} each {score -100..100, evidence[]}, `communication_style`,
   `ideal_environment[]`, `potential_blind_spots[]`, `disclaimer` (fixed string: inferred from a
   document, not a psychometric assessment, not to be used alone for hiring decisions).

Prompt files live in `src/cv_agent/llm/prompts/<section>.py` with a shared `SYSTEM_BASE`
(analyst persona, grounding rules, fairness rules, output language rule) and a `PROMPT_VERSION`
constant stamped into every analysis.

---

## 8. API surface

Base path `/v1`. All routes except health require `X-API-Key`. JSON everywhere; uploads are
multipart. Errors use one envelope: `{"error": {"code": "...", "message": "...", "details": {...}}}`
with a `request_id` echoed in the `X-Request-ID` header.

| Method | Path | Purpose | Response |
|---|---|---|---|
| GET | `/healthz` | liveness | 200 `{status: ok}` |
| GET | `/readyz` | DB ping; provider ping when `READY_CHECK_PROVIDER=true` | 200 / 503 |
| GET | `/v1/meta` | active provider, model, pipeline and prompt versions, section list | 200 |
| POST | `/v1/cvs` | upload file (`file`) or JSON `{text}`; dedupes by hash | 201 `{cv_id, detected_script, char_count, extraction_quality, deduplicated}` |
| GET | `/v1/cvs/{cv_id}` | metadata; `?include_text=true` adds text | 200 |
| DELETE | `/v1/cvs/{cv_id}` | delete CV, its analyses, and checkpoints (privacy) | 204 |
| POST | `/v1/cvs/{cv_id}/analyses` | start analysis; body `{sections?, output_language?, provider?, model?}` | 202 `{analysis_id, status: pending}` + `Location` |
| POST | `/v1/analyses` | one-shot: multipart file (or text) + same options; creates CV and analysis | 202 |
| GET | `/v1/analyses/{id}` | status, progress, profile and sections completed so far | 200 |
| GET | `/v1/analyses/{id}/stream` | SSE: `section_completed`, `completed`, `partial`, `failed`; replays terminal event if already done; 15 s heartbeat | `text/event-stream` |
| GET | `/v1/analyses?cv_id=&status=&limit=&cursor=` | list, newest first | 200 |
| DELETE | `/v1/analyses/{id}` | delete one analysis | 204 |

Website flow: `POST /v1/analyses` → open `/stream` (or poll every 2 s) → render sections as they
arrive → final `GET` for the full object. The `sections` option lets the site request a cheap subset
(for example summary + tips) and come back for the rest.

---

## 9. Configuration (`pydantic-settings`, `.env`, documented in `.env.example`)

| Variable | Default | Notes |
|---|---|---|
| `APP_ENV` | `dev` | `dev` enables docs and auto checkpointer setup |
| `LOG_LEVEL` | `INFO` | JSON logs |
| `API_KEYS` | required | comma-separated; any match authenticates |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | website origins |
| `DATABASE_URL` | required | `postgresql+psycopg://user:pass@host:5432/db`; a plain `postgresql://` string is converted for the checkpointer |
| `DB_POOL_MIN` / `DB_POOL_MAX` | 1 / 10 | shared pool sizing |
| `LLM_PROVIDER` | `ollama` | `anthropic` \| `ollama` \| `fake` |
| `ANTHROPIC_API_KEY` | | required when provider is anthropic |
| `ANTHROPIC_MODEL` | `claude-sonnet-5-5` | |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | |
| `OLLAMA_MODEL` | `qwen3.5:4b` |
| `OLLAMA_REASONING` | `false` | sends `think: false`; `<think>` text would break JSON |
| `OLLAMA_KEEP_ALIVE` | `30m` | | |
| `OLLAMA_NUM_CTX` | 16384 | CVs plus profile need a large context |
| `LLM_TEMPERATURE` | 0.2 | |
| `LLM_TIMEOUT_S` | 300 | per node; raise for CPU-only Ollama |
| `LLM_MAX_CONCURRENCY` | 8 (anthropic) / 2 (ollama) | semaphore |
| `LLM_MAX_TOKENS` | 4096 | per section |
| `OUTPUT_LANGUAGE` | `en` | `en` \| `ar` \| `auto` |
| `MAX_UPLOAD_MB` | 10 | |
| `MAX_CV_CHARS` | 60000 | truncate beyond this with a flag |
| `STORE_ORIGINAL_FILES` | `true` | |
| `CHECKPOINTER` | `postgres` | `postgres` \| `memory` |
| `CHECKPOINT_RETENTION` | `on_completion` | delete thread when analysis finishes |
| `CHECKPOINT_RETENTION_DAYS` | 7 | for failed runs |
| `CV_RETENTION_DAYS` | 0 (keep) | purge job when > 0 |
| `JOB_SHUTDOWN_GRACE_S` | 60 | wait for in-flight runs on SIGTERM |
| `LANGSMITH_TRACING` / `LANGSMITH_API_KEY` / `LANGSMITH_PROJECT` | off | optional tracing |

---

## 10. Phases

Each phase ends with a verification step that must pass before the next starts. The whole plan is
executed in one run; phases are checkpoints, not pauses.

### Phase 0: Decisions locked, placeholders set
- Record the Section 2 inputs that are available; use placeholders for the rest.
- Create `.env` from `.env.example` with the local compose Postgres.
- Verification: none (bookkeeping).

### Phase 1: Project scaffold and tooling
1. `uv init --name cv-agent-api --package` (packaged `src/` layout, `uv_build` backend); rename
   package to `cv_agent`; `uv python pin 3.13`.
2. `pyproject.toml`: `requires-python = ">=3.13"`, runtime dependencies (Appendix A),
   `[dependency-groups] dev`, `[tool.uv] required-version = ">=0.13,<0.14"` and
   `exclude-newer = "7 days"` (supply-chain cooldown), `[tool.ruff]` (line length 100, rules
   `E,F,I,UP,B,ASYNC`), `[tool.pytest.ini_options]` with `asyncio_mode = "auto"` and
   `asyncio_default_fixture_loop_scope = "function"`, `[tool.mypy]` strict-ish.
3. `[project.scripts] cv-agent = "cv_agent.cli:main"` with subcommands `serve`, `setup-checkpointer`,
   `analyze <file>` (local run without HTTP), `prune-checkpoints`, `purge-cvs`.
4. `src/cv_agent/config.py` (Settings), `logging.py` (JSON formatter, request id contextvar),
   `errors.py` (AppError hierarchy → envelope), `main.py` with `create_app()` and an empty lifespan.
5. Health routes `/healthz`, `/readyz` (DB check added in Phase 2).
6. `.gitignore`, `.dockerignore` (`.venv`, `.env*`, `tests/`), `.env.example`, `README.md` stub,
   `Makefile` (`dev`, `test`, `lint`, `fmt`, `typecheck`, `migrate`, `up`, `down`).
7. `git init` and first commit (the directory is not yet a repository).
- Verification: `uv sync` clean; `uv run ruff check . && uv run ruff format --check .`;
  `uv run fastapi dev src/cv_agent/main.py` serves `/healthz`; `uv run cv-agent --help` works.

### Phase 2: Database layer
1. `db/engine.py`: async engine from `DATABASE_URL`, session factory, `get_session` dependency.
2. `db/models.py`: `Cv`, `Analysis` ORM models per Section 5; enums; JSONB columns; indexes.
3. Alembic: `alembic init migrations`, async `env.py`, initial autogenerated migration, reviewed by hand.
4. `db/repositories.py`: `CvRepository` (create_or_get_by_hash, get, soft_delete, purge_older_than),
   `AnalysisRepository` (create, mark_running, upsert_section, mark_finished, list, find_stale_running).
5. `/readyz` pings the DB. Lifespan opens the engine and a `psycopg_pool.AsyncConnectionPool`
   for the checkpointer (same credentials).
6. `docker-compose.yml`: `db` (postgres:17, healthcheck, volume), `api` (built later), profile
   `ollama` (ollama/ollama with model volume and a one-shot `ollama pull`).
- Verification: `docker compose up -d db && uv run alembic upgrade head`; repository tests pass
  against Postgres (`TEST_DATABASE_URL`, or testcontainers when Docker is available).

### Phase 3: Auth, middleware, CV ingestion API
1. `api/deps.py`: `require_api_key` (header `X-API-Key`, also accepts `Authorization: Bearer` for
   convenience; `secrets.compare_digest` against each configured key; 401 envelope).
2. Middleware: request id, access log (method, path, status, ms, no bodies), CORS from settings,
   global exception handlers mapping `AppError`, validation errors, and unknowns to the envelope.
3. `ingestion/extractors.py`: `PdfExtractor` (pdfplumber, pypdf fallback), `DocxExtractor`
   (python-docx, includes tables), `TextExtractor`; type detection by magic bytes first, extension
   second; size limit enforced while streaming the upload; extraction runs in `asyncio.to_thread`.
4. `ingestion/normalize.py`: whitespace and bullet normalisation, null-byte strip, Arabic/Latin
   script ratio, extraction quality heuristic (empty, suspiciously low word count, garbled Arabic).
5. `ingestion/service.py`: `ingest_upload()` and `ingest_text()` → CV row (dedupe by hash).
6. Routes: `POST /v1/cvs`, `GET /v1/cvs/{id}`, `DELETE /v1/cvs/{id}`; response schemas in `api/schemas/`.
7. Test fixtures: small synthetic English and Arabic CVs as PDF, DOCX, TXT under `tests/fixtures/`,
   generated once by `scripts/make_fixtures.py` (reportlab + python-docx, dev group) and committed.
- Verification: API tests with `httpx.AsyncClient(ASGITransport)` under `asgi-lifespan`: 401 without
  key, 201 with PDF/DOCX/TXT, 413 oversize, 415 wrong type, 422 empty text layer, dedupe returns the
  same `cv_id`; Arabic fixture yields `detected_script=arabic`.

### Phase 4: LLM provider layer
1. `llm/factory.py`: `build_chat_model(settings) -> BaseChatModel` for `anthropic` (`ChatAnthropic`,
   `max_tokens`, `timeout`, `max_retries=2`), `ollama` (`ChatOllama`, `num_ctx`, `format` handled by
   `with_structured_output`), `fake` (deterministic model returning packaged JSON fixtures per schema,
   so the website team and CI run without keys).
2. `llm/structured_call.py`: `call_structured(model, schema, system, user)` with validation-repair
   retry, semaphore, usage capture, timing; raises `LLMCallError` with provider/model context.
3. Provider self-check for `/readyz` and `cv-agent doctor` (Anthropic: cheap models list or minimal
   call; Ollama: `GET /api/tags` and model presence).
- Verification: unit tests with the fake provider; a live smoke test marked `@pytest.mark.live`
  skipped unless `LIVE_PROVIDER=anthropic|ollama` is set; manual run against both.

### Phase 5: The agent
1. `agent/schemas.py`: `CandidateProfile` and the eight section models (Section 7), each with
   `Field(description=...)` text that doubles as schema guidance for the LLM.
2. `llm/prompts/`: `base.py` (`SYSTEM_BASE`, fairness rules, output-language rule,
   `PROMPT_VERSION`), one module per node with system and user templates.
3. `agent/state.py`, `agent/nodes/*.py` (one file per node, all `async def`), `agent/graph.py`
   (`build_graph(model, checkpointer)` with conditional fan-out, per-node timeout and retry policy).
4. `agent/runner.py`: `run_analysis(analysis_id)`: loads CV, marks running, streams the graph,
   persists each section as it lands, finalises status, token totals, duration, deletes or keeps
   checkpoints per retention setting.
5. Lifespan: build pool → `AsyncPostgresSaver(pool)` → `setup()` when `APP_ENV=dev` → compile graph
   once → `app.state.graph`. `CHECKPOINTER=memory` swaps in `InMemorySaver`.
6. `cv-agent analyze path/to/cv.pdf [--sections ...] [--provider ...]` prints the JSON result; the
   fastest way to iterate on prompts.
- Verification: graph tests with the fake provider: all 8 sections present; `sections` subset only
  runs requested nodes; a node that raises yields `partial` with the error recorded; profile
  extraction failure yields `failed`; parallelism check (eight nodes finish in one superstep);
  resume test (interrupt after 3 sections, re-invoke with `None`, remaining 5 run, first 3 are not
  re-called). Live run of `cv-agent analyze` on both fixtures with Ollama and Anthropic.

### Phase 6: Analyses API, job manager, streaming, recovery
1. `jobs/manager.py`: `JobManager` on `app.state`: `start(analysis_id)` creates a tracked
   `asyncio.Task`; `subscribe(analysis_id)` returns an `asyncio.Queue` for SSE; `publish(event)`;
   `shutdown()` stops intake and waits `JOB_SHUTDOWN_GRACE_S` then cancels (checkpoints survive).
2. Routes: `POST /v1/cvs/{id}/analyses`, `POST /v1/analyses` (one-shot), `GET /v1/analyses/{id}`,
   `GET /v1/analyses`, `DELETE /v1/analyses/{id}`.
3. `GET /v1/analyses/{id}/stream`: `sse-starlette` `EventSourceResponse`; sends current state first,
   then live events, then a terminal event and closes; heartbeat 15 s; handles client disconnect
   without affecting the run (the run is a separate task, not the response generator).
4. Startup recovery: `recover_stale_runs()` re-schedules `running` analyses with
   `attempts < 3`; others are marked `failed` with reason `abandoned`.
5. uvicorn flags in `serve` and the Dockerfile: `--timeout-graceful-shutdown 60`,
   `--timeout-keep-alive 30`, `--proxy-headers`.
- Verification: API tests: 202 then poll to `completed` with the fake provider; SSE test reads
  events with `client.stream` and `aiter_lines`; disconnecting the SSE client mid-run leaves the run
  to finish; kill-and-restart test (simulate by cancelling the task and calling recovery) resumes;
  `DELETE /v1/cvs/{id}` removes analyses and checkpoint rows.

### Phase 7: Hardening and operations
1. Input defences: strict content-type allow list, PDF parse time cap, page cap, decompression
   bomb guard (pdfplumber page count before full parse), text length cap.
2. Prompt-injection posture: CV wrapped as data; outputs schema-validated; free-text fields length
   capped; no tool use in v1 (the agent has no tools, which removes the main agentic attack surface).
3. Privacy: profile extraction strips protected attributes; logs never include CV text or outputs;
   `cv-agent purge-cvs` honours `CV_RETENTION_DAYS`; `DELETE` endpoints are hard deletes for
   checkpoints and soft-then-purge for CV rows.
4. Checkpoint hygiene: delete on completion; `cv-agent prune-checkpoints` for failed runs older than
   retention; documented cron line.
5. Cost and latency controls: `sections` subset, `LLM_MAX_TOKENS`, bounded CV excerpt per section,
   token totals persisted per analysis, `/v1/meta` exposes active model so the website can show it.
6. Rate limiting stub: a `slowapi` limiter on the two `POST` analysis routes, in-memory (documented
   as single-process; Redis storage when workers are added).
7. OpenAPI polish: tags, examples, security scheme for `X-API-Key` so the docs page has an
   Authorize button; `APP_ENV=prod` hides docs unless `EXPOSE_DOCS=true`.
- Verification: targeted tests for each guard; `ruff`, `mypy`, full test suite green.

### Phase 8: Containerisation, CI, documentation
1. Multi-stage `Dockerfile` following Astral's reference: builder `ghcr.io/astral-sh/uv:python3.13-trixie-slim`,
   `UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0`, cache-mounted
   `uv sync --locked --no-install-project --no-editable`, then copy source and `uv sync --locked`;
   final `python:3.13-slim-trixie`, non-root uid 999, `PATH=/app/.venv/bin:$PATH`, exec-form
   `CMD ["cv-agent", "serve"]`.
2. `docker-compose.yml` completed: `api` service with `depends_on: db (healthy)`, `migrate` one-shot
   (`alembic upgrade head && cv-agent setup-checkpointer`), `ollama` profile; `.env` passthrough.
3. `.github/workflows/ci.yml`: `astral-sh/setup-uv@v10` with `version: "0.13.9"` and cache,
   `uv python install`, `uv lock --check`, `uv sync --locked`, `ruff format --check`, `ruff check`,
   `mypy`, `pytest` with a `postgres:17` service, Docker build (no push) on PRs, build-and-push on
   tags (registry to be named).
4. Docs: `README.md` (quick start for both providers, API walkthrough with curl, website
   integration notes, SSE and proxy timeout guidance), `docs/api.http` (REST Client examples),
   `CLAUDE.md` rewritten with the real commands and architecture.
- Verification: `docker compose --profile ollama up --build` → end-to-end request against the
  container; CI workflow passes on a pushed branch (or `act` locally if no remote yet).

### Phase 9: Acceptance run and handoff
1. Run the English and Arabic fixture CVs through both providers; record latency, token usage and
   any schema repairs triggered; tune prompts or `num_ctx` where a section is weak.
2. Review each of the 8 outputs against the contracts for grounding (no fabricated employers,
   dates or skills) and tone.
3. Final checklist: all tests green, image builds, `uv lock --check` clean, `.env.example` matches
   `Settings`, README commands copy-paste correctly, PLAN.md marked done with deviations noted.
- Deliverable: a tagged `v0.1.0` commit, running container, and a short handoff note listing the
  Section 2 inputs still on placeholders.

---

## 11. Security, privacy, cost notes

- Auth is a shared static key, which means every caller is the website backend, not an end user.
  The website must proxy requests server-side; the key never ships to a browser. When end-user
  identity is needed, replace `require_api_key` with a JWT dependency and add `owner_id` to `cvs`.
- CVs are personal data. Retention, deletion endpoints, no-content logging and protected-attribute
  stripping are v1 features, not afterthoughts. Anthropic's API does not train on API data by
  default; Ollama keeps everything on your hardware, which is the reason to support it from day one.
- Cost model: one analysis is 9 LLM calls. With a 2-page CV, expect roughly 25 to 40k input tokens
  and 8 to 15k output tokens in total on Anthropic (measured precisely in Phase 9 and stored per
  analysis). The `sections` subset and the fake provider keep development spend near zero.

## 12. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Small Ollama models return invalid JSON for large schemas | repair retry; schemas kept flat; `num_ctx` sized; recommend 8B+; sections degrade to `partial`, never crash |
| Arabic PDFs extract garbled or reversed | quality heuristic flags `low`; Arabic fixture in tests; DOCX path is reliable; Anthropic native PDF input is the Phase 2 follow-up |
| Weekly LangGraph patches, three yanked 1.x releases | everything pinned in `uv.lock`, `exclude-newer` cooldown, `uv lock --check` in CI |
| In-process jobs die with the process | checkpointer + startup recovery; graceful shutdown wait; single-process documented; queue upgrade path |
| Proxy idle timeouts cut SSE | 15 s heartbeat; README lists nginx, ALB, Cloudflare settings; polling endpoint always works |
| Same CV analysed concurrently twice | each request is its own analysis and thread; no shared-thread writes, so no checkpoint forking |
| Checkpoint tables grow | delete on completion; prune command for failures |

## 13. Future work (explicitly not in this run)

- OCR or vision path for scanned CVs (Anthropic PDF input; Tesseract for Ollama deployments).
- Worker queue (arq or Taskiq + Redis) when more than one API process is needed.
- JWT or per-tenant API keys with `owner_id` scoping; usage quotas.
- Conversational follow-up endpoint reusing the analysis thread (interview coaching, rewrite my CV).
- Job-description matching (CV versus a posting) as a ninth section.
- LangSmith or Langfuse dashboards; Prometheus metrics endpoint.

---

## Appendix A: dependencies

Runtime: `fastapi`, `uvicorn[standard]`, `python-multipart`, `pydantic`, `pydantic-settings`,
`sqlalchemy[asyncio]`, `alembic`, `psycopg[binary,pool]`, `langgraph`, `langchain`,
`langchain-core`, `langchain-anthropic`, `langchain-ollama`, `langgraph-checkpoint-postgres`,
`pdfplumber`, `pypdf`, `python-docx`, `sse-starlette`, `slowapi`, `python-json-logger` (or stdlib).

Dev group: `pytest`, `pytest-asyncio`, `pytest-cov`, `httpx`, `asgi-lifespan`, `ruff`, `mypy`,
`testcontainers[postgres]`, `reportlab` (fixture generation only), `pre-commit`.

Known versions at planning time (from the research report, 2026-11-21): langgraph 1.2.24,
langchain 1.5.2, langchain-anthropic 1.7.12, langgraph-checkpoint-postgres 3.2.1, fastapi 0.165.0,
uvicorn 0.54.0, sse-starlette 3.7.0, psycopg 3.3.9, pydantic-settings 2.16.3, uv 0.13.9,
ruff 0.17.6, pytest 9.2.0, pytest-asyncio 1.5.0. Exact pins are whatever `uv lock` resolves on the
day; they are recorded in `uv.lock`.

## Appendix B: directory tree

```
GP/
├── pyproject.toml  uv.lock  .python-version  .env.example  .gitignore  .dockerignore
├── Dockerfile  docker-compose.yml  Makefile  alembic.ini  README.md  CLAUDE.md  PLAN.md
├── migrations/            env.py, versions/
├── docs/                  api.http
├── scripts/               make_fixtures.py
├── src/cv_agent/
│   ├── main.py            create_app(), lifespan
│   ├── cli.py             serve, setup-checkpointer, analyze, prune-checkpoints, purge-cvs, doctor
│   ├── config.py  logging.py  errors.py
│   ├── api/               deps.py, middleware.py, router.py, routes/{health,cvs,analyses,meta}.py, schemas/
│   ├── db/                engine.py, models.py, repositories.py
│   ├── ingestion/         extractors.py, normalize.py, service.py
│   ├── llm/               factory.py, structured_call.py, fake.py, fake_fixtures/*.json, prompts/
│   ├── agent/             state.py, schemas.py, graph.py, runner.py, nodes/
│   └── jobs/              manager.py
└── tests/
    ├── conftest.py        app + lifespan fixture, fake provider, DB fixture
    ├── fixtures/          cv_en.pdf  cv_en.docx  cv_en.txt  cv_ar.pdf  cv_ar.docx
    ├── unit/  agent/  api/  integration/  live/
```

---

## Outcome (2026-11-21)

What exists now, and where it deviates from the plan above.

**Built and verified**
- Phases 1 to 8 complete; one commit per phase on `main` (plus one fix commit).
- Test suite: 60 tests (unit, agent, API, integration) green against the Neon `cv_agent_test`
  database; one live test runs on demand with `LIVE_PROVIDER=anthropic`.
- Real Anthropic runs with `claude-sonnet-5-5`: English fixture CV, 8/8 sections, about 62k
  tokens, 105 s end to end; Arabic fixture CV with `--language auto`, 8/8 sections in Arabic,
  about 76k tokens, 67 s. Profile extraction is the long pole (about 50 s); sections run in
  parallel.
- Neon: `neondb` holds `cvs`, `analyses`, `alembic_version` and the four LangGraph checkpoint
  tables; `cv_agent_test` is the throwaway test database. The pooled endpoint serves the app and
  the direct endpoint serves migrations and checkpointer setup.

**Deviations from the plan**
- uv on this machine is 0.12.0 (Homebrew), so `required-version` is `>=0.12,<0.14` and the
  Dockerfile pins `0.12.0`. Nothing else changed.
- Docker and Ollama are not installed locally, so the Dockerfile, compose stack, CI workflow and
  the Ollama provider path are written and reviewed but not executed here. First run on a
  machine with Docker: `docker compose up --build`.
- Anthropic specifics discovered at run time: Claude 5 models reject a non-default
  `temperature` (now unset by default) and need `method="json_schema"` for structured output.
- The skill half-life section overflowed a 4096-token output budget with 29 skills; the prompt
  now asks for the 8 to 15 most significant skills and `LLM_MAX_TOKENS` defaults to 8192.
- Logs go to stderr (not stdout) so `cv-agent analyze` can print clean JSON.
- Rate limiting is implemented (slowapi, per API key, `RATE_LIMIT_ANALYSES`, default 30/minute)
  rather than left as a stub.
- A request may override `provider` and `model`; `bootstrap.GraphRegistry` caches one compiled
  graph per pair. Section-completed SSE events include the section payload.
- `testcontainers` and `pre-commit` were left out of the dev group (no Docker; hooks optional).

**Added after the plan (same day)**
- `web/`: an Angular 22 front end (upload or paste, section picker, live cards, history) served
  by the Angular dev server with a proxy that injects the API key.
- Token streaming: the runner consumes LangGraph's `messages` stream mode and publishes
  `profile_delta` / `section_delta` SSE events; the front end parses the partial JSON and renders
  each card while the model writes it. The fake provider streams as well, so this is covered by
  tests without a key.

- Explicit worker model: fixed worker ids per section, `section_started` / `profile_started`
  markers on LangGraph's custom stream, a workers timeline in the UI. Measured on a real run:
  all eight workers start within 1 ms, about 130 s of section work completes in about 32 s.

**Still on placeholders**
- `CORS_ORIGINS` is the localhost defaults until the website origin is known.
- The API key in `.env` is a generated development key; rotate it for any shared environment.
  The Anthropic key and database password were pasted into a chat transcript and should be
  rotated once the project is handed over.
