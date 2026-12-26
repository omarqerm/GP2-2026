# Testing and monitoring tools

The three tools from the project documentation (Table 11), and where to find each one.

| Tool | What it is used for | Where |
|---|---|---|
| Swagger UI (built into FastAPI) | browse and try every endpoint from the browser | http://localhost:8000/docs |
| Pytest | automated tests for text extraction, the analysis graph, the API and the database | `tests/` |
| Postman | manual and automated API tests that check every JSON answer against the API's schemas | `docs/postman/` |

The admin page in the website (sign in as an admin, then **Admin**) covers monitoring: database
and Ollama health, whether the model is downloaded and loaded, request latency, and time per
analysis step.

The commands below are for Windows PowerShell, run from the project folder with the virtual
environment created by `uv sync` (`.venv`). On macOS or Linux use `uv run` instead of
`.venv\Scripts\python.exe -m`.

## 1. Swagger UI

1. Start the server: `.venv\Scripts\python.exe -m cv_agent.cli serve`
2. Open http://localhost:8000/docs
3. Click **Authorize** and paste one of the `API_KEYS` values from `.env` into **ApiKey**, or
   call `POST /auth/login` first and paste the `access_token` into **BearerToken**.
4. Open any endpoint, click **Try it out**, fill in the fields and click **Execute**.

`/docs` is hidden when `APP_ENV=prod` unless `EXPOSE_DOCS=true`.

## 2. Pytest

```powershell
.venv\Scripts\python.exe -m pytest -q -m "not integration and not live"   # fast, no database
.venv\Scripts\python.exe -m pytest -q                                      # everything
.venv\Scripts\python.exe -m pytest tests/unit/test_extractors.py -q        # one file
```

The full run needs `TEST_DATABASE_URL` in `.env` (see [database.md](database.md)). Tests use the
fake model, so they need no Ollama and finish in seconds. What is covered:

- `tests/unit`: text extraction (PDF, DOC, DOCX, TXT, Arabic), cleaning, temporary upload
  files, settings, the schema checker, the job manager, the Postman collection being up to date
- `tests/agent`: the analysis graph (all sections, partial failures, the job description reaching
  only the ATS score)
- `tests/api`: every endpoint, accounts and roles, inactivity logout, exports, admin monitoring,
  rate limits, live progress events
- `tests/integration`: database queries and resuming interrupted analyses
- `tests/live`: one real call to Ollama (`$env:LIVE_PROVIDER = "ollama"` first)

## 3. Postman

The collection runs a full scenario in order: health, sign-up and login (including refused
attempts), an analysis with a job description, then it waits for the result and checks the whole
answer, every section an HR manager can run and the profile against the API's JSON schemas. It then
tests exports, a developer's API key (create, use, revoke) and the admin monitoring endpoints.

**In the Postman app**

1. **Import** both files from `docs/postman/`: `cv-insight.postman_collection.json` and
   `local.postman_environment.json`.
2. Pick the **CV Insight local** environment and set `adminApiKey` to one of the `API_KEYS`
   values from `.env`.
3. Start the server, then open the collection and click **Run** (Collection Runner). Keep the
   order as it is: later requests use the tokens and ids saved by earlier ones.

With `LLM_PROVIDER=fake` the run takes a few seconds. With Ollama the "Wait for the analysis"
step keeps checking every 2 seconds for up to 10 minutes (`maxPollTries`, `pollDelayMs`).

**From the command line (Newman)**, which needs Node.js:

```powershell
npx newman run docs/postman/cv-insight.postman_collection.json `
  -e docs/postman/local.postman_environment.json --env-var adminApiKey=YOUR_KEY
```

The schemas inside the collection are generated from the code. After changing a schema, run
`.venv\Scripts\python.exe scripts\make_postman_collection.py`; a unit test fails if you forget.
