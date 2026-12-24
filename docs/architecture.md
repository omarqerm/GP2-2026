# Developer notes

How the pieces fit together, for anyone changing the code.

## Request to result

1. A route in `api/routes/analyses.py` stores the CV, creates an `analyses` row, commits, and
   calls `app.state.jobs.start(id)`.
2. `jobs/manager.py` runs `agent/runner.py:AnalysisRunner.run` as an asyncio task.
3. The runner streams the LangGraph graph and is the only place that writes progress to the
   database and sends events to the browser. Graph steps (`agent/nodes.py`) only call the model
   and return state updates.

The graph (`agent/graph.py`):

```
validate_input -> extract_profile -> [requested sections, started in the requested order] -> aggregate
```

A section that fails records its error in `state["errors"]`, so the analysis ends as `partial`
instead of crashing. `aggregate` decides between `completed`, `partial` and `failed`.

## Streaming

The runner uses `stream_mode=["updates", "messages", "custom"]`. The `messages` mode makes
LangGraph stream tokens from the model, and the runner groups them into `profile_delta` and
`section_delta` events. Each delta has a `reset` flag that is set when the model starts over after
a schema repair. Steps also send `profile_started` and `section_started` markers through
`get_stream_writer()`.

The website reads the stream with `fetch()` (in `ui/js/api.js`) because `EventSource` cannot
send the `Authorization` header. `ui/js/partial-json.js` parses half-written JSON so the cards fill in
while the model is still writing.

## Model

`llm/factory.py:build_chat_model` returns a `ModelSpec` for `ollama` or `fake`. All calls go
through `llm/structured_call.py:StructuredCaller`, which validates against the schema, allows one
repair round, limits concurrency, applies a timeout and records token usage.

For Ollama the app sends `think: false`, puts the JSON schema in both Ollama's `format` field and
the end of the user message, and `salvage_json` strips `<think>` text or code fences before validating.

The `fake` provider returns the files in `llm/fake_fixtures/` (regenerate them with
`scripts/make_fake_fixtures.py`). It streams too, so tests see real deltas.

Analyses run one at a time, in the order they were started (`jobs/manager.py`); the others wait and
the page shows how many are ahead.

Concurrency: a local Ollama answers one request at a time unless `OLLAMA_NUM_PARALLEL` is raised,
so `LLM_MAX_CONCURRENCY` defaults to 1 for it. A section reports `section_started` only once it gets
its turn. Prompts are built so every call of one analysis starts with the same text (system rules,
CV, key facts from the profile) and only the tail (role, task, schema) differs, which lets Ollama
reuse its prompt cache. Do not add threads: the work is network I/O and the
checkpointer is asyncio-only.

## Database

SQLAlchemy async with psycopg 3. `db/repositories.py` writes section results with atomic JSONB
updates so a resumed run does not duplicate work. LangGraph's checkpoint tables are not managed by
Alembic; `cv-agent setup-checkpointer` creates them. On startup, `jobs.recover()` marks analyses
left running by the previous server as failed ("Interrupted"); with `RESUME_UNFINISHED=true` it
resumes them from their checkpoint instead (the checkpoint thread id is the analysis id).

`POST /v1/analyses/{id}/cancel` stops a running analysis and keeps the sections already written;
`DELETE /v1/analyses/{id}` stops it first if needed.

## Fitting a CV and keeping answers short

`agent/cv_text.py` fits the CV into `OLLAMA_NUM_CTX`. A CV that is too long first loses repeated
lines, then the tail of long duty lists, so publications, grants and older roles still reach the
model. It also works out two facts in code (no current role, repeated duties) that become tips.

Every list in `agent/schemas.py` needs a `max_length`. Ollama enforces it while the model writes;
without it a small model can repeat items until the token limit.

If the latest role is at a university, `ACADEMIC_GUIDES` in `llm/prompts/sections.py` is added to
the ATS and tips prompts. The CV score is the weighted sum of four parts (`agent/scoring.py`).

## Adding a report or a new step

A new section touches (the ATS score and the Jordan salary estimate were added this way):

- `agent/schemas.py`: the output schema, added to `SECTION_SCHEMAS`
- `llm/prompts/sections.py`: the prompt (bump `PROMPT_VERSION` in `prompts/base.py`)
- `config.py:SECTIONS`, and the state key in `agent/state.py`
- a fake answer via `scripts/make_fake_fixtures.py`
- `ui/js/sections.js`: add it to `SECTIONS` and `RENDERERS`

The salary estimate runs alongside the other sections because the extracted profile already
holds what it needs. A step that must read other sections' results should instead be its own node
between the sections and `aggregate` in `agent/graph.py`.

The ATS score is the only section that reads the optional `job_description` of an analysis; it
is passed to the model between `<job>` tags and treated as untrusted text, like the CV.

## Rules worth keeping

- Logs are JSON on stderr. Never log CV text, profiles or model output.
- Keep the fairness rules in `SYSTEM_BASE` (`llm/prompts/base.py`).
- Keep lists in schemas bounded in the prompt text; long lists can run past `LLM_MAX_TOKENS`.
- Provider names arrive as strings: convert with `Provider(x)` before comparing.
- `uv.lock` is checked in CI (`uv lock --check`); commit it with any dependency change.
- Run a single uvicorn worker per process; jobs live in memory.
- Every value rendered by the website goes through `html.js:esc`.
