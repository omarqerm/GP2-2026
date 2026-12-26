# Settings

Every line in `.env` and what it does. Copy `.env.example` to `.env` and change what you need.
Settings marked "optional" are not in `.env.example`; add them only if you need them.

## App

| Setting | What it does |
|---|---|
| `APP_ENV` | `dev`, `test` or `prod`. `prod` hides `/docs` unless `EXPOSE_DOCS=true`. |
| `API_KEYS` | Server-wide keys, separated by commas. The example value `change-me` is ignored. |
| `CORS_ORIGINS` | Only needed if the page is served from another address. |
| `SERVE_UI` | `true` serves the website at http://localhost:8000/. |

## Database

| Setting | What it does |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Used by Docker the first time the database is created. Changing them later needs `make db-reset`, which deletes the data. |
| `POSTGRES_PORT` (optional) | Change it if port 5432 is already in use. |
| `DATABASE_URL` | The app's database. Keep it in step with the `POSTGRES_*` values. |
| `TEST_DATABASE_URL` | A separate database for the tests. They wipe it on every run. |
| `DATABASE_URL_DIRECT` (optional) | A second address used only for creating tables, for example with PgBouncer. |

## Model

| Setting | What it does |
|---|---|
| `LLM_PROVIDER` | `ollama`, or `fake` for ready-made answers in tests. |
| `OLLAMA_MODEL` | Use `qwen3.5:9b` only with a graphics card. See [ollama-setup.md](ollama-setup.md). |
| `OLLAMA_REASONING` | `false` makes the model answer straight away. |
| `OLLAMA_KEEP_ALIVE` | How long the model stays loaded between analyses. |
| `LLM_TEMPERATURE` | Do not use 0: small models can get stuck repeating themselves. |
| `LLM_SEED` | A fixed number, so the same CV gets the same answer. |
| `REUSE_RESULTS` | `true` shows the saved result for the same CV, sections and job description. |
| `LLM_TIMEOUT_S` | Longest time for one model call, in seconds. |
| `LLM_MAX_CONCURRENCY` | Calls at the same time. Raise it only with `OLLAMA_NUM_PARALLEL` on a graphics card. |
| `LLM_MAX_TOKENS` | Longest answer per call. |
| `OUTPUT_LANGUAGE` | `en`, `ar`, or `auto` to follow the CV. |
| `FAKE_DELAY_S` (optional) | Slows the `fake` answers down. |

## Reading CVs

| Setting | What it does |
|---|---|
| `UPLOAD_TMP_DIR` (optional) | Where an uploaded file is kept while it is read. It is deleted right after. |
| `LIBREOFFICE_PATH` (optional) | For `.doc` files, if LibreOffice is not found by itself. |
| `TESSERACT_PATH` (optional) | For scanned PDFs, if Tesseract is not found by itself. |

## Saving and limits

| Setting | What it does |
|---|---|
| `CHECKPOINTER` | `postgres` or `memory`. |
| `CHECKPOINT_RETENTION` | `on_completion` or `keep`. |
| `CV_RETENTION_DAYS` | `0` keeps CVs forever. Above 0, `cv-agent purge-cvs` deletes older ones. |
| `RESUME_UNFINISHED` | `true` continues analyses that were running when the server stopped. |
| `RATE_LIMIT_ANALYSES` | How many analyses each key can start. Empty turns the limit off. |

## Accounts

| Setting | What it does |
|---|---|
| `SESSION_IDLE_MINUTES` | Signed out after this long without activity. |
| `SESSION_MAX_HOURS` | Signed out after this long in total. |
| `SESSION_REMEMBER_DAYS` | How long "Remember me" lasts. |
| `RATE_LIMIT_LOGIN` | Sign-in and sign-up tries per address. |
