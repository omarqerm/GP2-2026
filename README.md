# CV Intelligence (GP2)

An AI CV analyzer that works in English and Arabic. You upload a CV (PDF, Word .doc/.docx, or text) and it
writes ten short reports about it. Everything runs on your own machine: the model is Qwen 3.5
served by [Ollama](https://ollama.com), the data lives in PostgreSQL, and the website is plain
HTML, CSS and JavaScript. No paid services or API keys from outside companies are needed.

It is meant for two kinds of users:

- **Job seekers (B2C)** use the website to understand how their CV reads and what to improve.
- **Companies (B2B)** call the same HTTP API from their own systems to screen or advise candidates.

## What it produces

1. Professional summary
2. Career field suggestions
3. Improvement tips
4. Career trajectory
5. Skill half-life (which skills age fastest)
6. Interview questions
7. Automation risk
8. Cognitive style
9. ATS match score (against a job description you paste, or a general score)
10. Jordan salary estimate (monthly, in JOD, by employer type)

Each report includes a confidence score and short quotes from the CV as evidence. The prompts
tell the model not to use age, gender, ethnicity, religion, nationality, marital status,
disability or appearance.

## Built with

All free and open source.

| Part | Tools |
|---|---|
| Model | Qwen 3.5 (4B by default) on Ollama |
| Backend | Python 3.13, FastAPI, LangGraph, LangChain |
| Database | PostgreSQL 17 (Docker or a normal install), SQLAlchemy, Alembic |
| Reading CVs | pdfplumber, pypdfium2, pypdf, python-docx, LibreOffice (for old .doc files), Tesseract (for scanned PDFs) |
| Website | HTML, CSS, JavaScript, served by the backend |
| Tooling | uv, ruff, mypy, pytest, Docker |

## Getting started

On Windows without Docker, follow [docs/run-on-windows.md](docs/run-on-windows.md) from top to bottom.

With uv: you need [uv](https://docs.astral.sh/uv/), Docker Desktop (or PostgreSQL installed directly) and
Ollama. Two guides walk through it step by step, Windows included:

- [docs/database.md](docs/database.md): the local database
- [docs/ollama-setup.md](docs/ollama-setup.md): the local model

Optional: install [LibreOffice](https://www.libreoffice.org/download/) (free) if you want to
accept old `.doc` files. It is found automatically; set `LIBREOFFICE_PATH` in `.env` if not.

Optional: install Tesseract (free) to read scanned, picture-only PDFs in English and Arabic.
See [docs/ocr-setup.md](docs/ocr-setup.md).

Short version:

```bash
cp .env.example .env                 # then set API_KEYS and the database password
uv sync
docker compose up -d --wait db       # PostgreSQL on 127.0.0.1:5432
uv run alembic upgrade head
uv run cv-agent setup-checkpointer
ollama pull qwen3.5:4b
uv run cv-agent doctor               # checks the database and the model
uv run cv-agent create-user --email you@example.com --first-name Site --last-name Admin --role admin
uv run cv-agent serve --reload
```

Then open http://localhost:8000 and sign in with the admin account, or create a new account on
the sign-up page.

## Accounts and roles

People sign up with first name, last name, email and password. Passwords are stored as scrypt
hashes. A password needs at least 8 characters with a number and a special character. Five wrong
passwords or codes in a row lock the account for 15 minutes. Two-factor login with an
authenticator app can be turned on under **My account**. A session ends after 30 minutes without
activity (`SESSION_IDLE_MINUTES`) or 12 hours in total (`SESSION_MAX_HOURS`); "Remember me" keeps
it for 14 days (`SESSION_REMEMBER_DAYS`). Sign-in attempts are limited to 10 a minute per address
(`RATE_LIMIT_LOGIN`).

| Role | Signs up as | What they see |
|---|---|---|
| Job seeker | "Job seeker" | their own CV analyses |
| HR manager | "HR manager" | their candidates, up to 10 CVs at once, job-description matching, a **Candidates** table with CSV / JSON export |
| Technical integrator | "Developer" | **API access**: create and revoke personal API keys, examples, link to `/docs` |
| System admin | created with `cv-agent create-user --role admin` | everything, plus **Admin**: database and Ollama health, model pulled / loaded, request latency (average, median, 95th percentile) and time per analysis step, and user management (disable, enable, change role, reset password, turn off two-factor) |

Job seekers and HR managers each get their own set of sections, so each report only holds what
that reader needs and finishes sooner. Ticked by default are the first ones listed; the rest can
be added.

| Section | Job seeker | HR manager |
|---|---|---|
| ATS score / job match | default | default |
| Professional summary | default | default ("Candidate summary") |
| Salary estimate (JOD) | default | default ("Salary benchmark") |
| Improvement tips | default | – |
| Career field suggestions | default | – |
| Interview questions | optional (practice) | default ("Interview guide") |
| Career trajectory | optional | optional |
| Skill half-life | optional | optional |
| AI automation risk | optional | – |
| Cognitive style | – | optional ("Work style") |

Developers and admins can run all ten. The lists are in `config.py` (`ROLE_SECTIONS`,
`ROLE_DEFAULTS`).

Each user only sees their own CVs and analyses; admins see all of them. Every analysis can be
downloaded as JSON or CSV, or printed as a PDF report.

If someone is locked out or lost their phone, they can sign in with a backup code, or an admin can
reset their password or turn off two-factor on the **Admin** page. If the admin is locked out, run
`uv run cv-agent unlock-user --email admin@example.com` on the server.

Before putting the site on the internet, serve it over HTTPS and keep the database password and
its backups private.

To try a CV from the command line without the website:

```bash
uv run cv-agent analyze path/to/cv.pdf
uv run cv-agent analyze path/to/cv.docx --sections professional_summary improvement_tips --language ar
```

Set `LLM_PROVIDER=fake` to get canned answers instantly while the model is not set up yet.

## API

Every `/v1` route needs either a signed-in session (`Authorization: Bearer <token>` from
`/auth/login`) or an API key in `X-API-Key`. Integrators create their own keys on the API access
page; the keys in `API_KEYS` in `.env` are server-wide keys with admin rights, meant for scripts
and tests. Interactive docs are at http://localhost:8000/docs, [docs/api.http](docs/api.http) has
example requests, and [docs/postman](docs/postman) has a Postman collection.

| Method | Path | What it does |
|---|---|---|
| GET | `/healthz`, `/readyz` | is the server up / is the database reachable |
| POST | `/auth/register`, `/auth/login` | create an account / sign in, returns a session token |
| POST / GET | `/auth/logout`, `/auth/me` | end the session / who is signed in |
| POST | `/auth/password` | change your own password |
| POST | `/auth/2fa/setup`, `/auth/2fa/enable`, `/auth/2fa/disable` | two-factor login on or off |
| POST | `/auth/delete-account` | delete your own account with all its CVs and reports |
| GET | `/v1/meta` | model, versions and section names |
| POST | `/v1/analyses` | upload a CV and start an analysis (multipart form) |
| POST | `/v1/analyses/text` | same, with the CV as text (JSON) |
| GET | `/v1/analyses/{id}` | status and the reports finished so far |
| GET | `/v1/analyses/{id}/stream` | live progress as Server-Sent Events |
| GET | `/v1/analyses` | list recent analyses |
| DELETE | `/v1/analyses/{id}` | delete an analysis, and the CV text with its last analysis |
| POST | `/v1/cvs`, `/v1/cvs/text` | store a CV without analysing it |
| GET / DELETE | `/v1/cvs/{id}` | read or delete a stored CV (and its analyses) |
| POST | `/v1/cvs/{id}/analyses` | analyse a stored CV |
| GET | `/v1/analyses/{id}/export?format=json\|csv` | download one analysis |
| GET | `/v1/analyses/export?format=csv\|json` | candidates table (HR managers, admins) |
| GET / POST / DELETE | `/v1/me/api-keys` | personal API keys (integrators, admins) |
| GET | `/v1/admin/system`, `/v1/admin/metrics` | health and latency (admins) |
| GET / PATCH | `/v1/admin/users` | list users, disable, change role, reset password, turn off two-factor (admins) |

Every response carries a `Server-Timing: app;dur=<ms>` header with the time the server took.

Starting an analysis returns `202` with an `analysis_id` right away. The work happens in the
background; follow it on the stream or poll the analysis until its status is `completed`,
`partial` (some reports failed) or `failed`.

A company integrating the API should call it from its own server, not from the browser, so the
key stays private.

## How it works

1. **Read the CV.** The file type is detected and the upload is written to a private temporary
   folder (readable only by the server's user). The text is extracted and cleaned there, then the
   file is deleted at once, whether reading worked or not. Only the extracted text is kept. Old
   `.doc` files are converted with LibreOffice first. Leftover folders from a crash are removed
   when the server starts. The same CV uploaded twice is stored once.
2. **Extract a profile.** One model call turns the CV into a structured profile (roles, skills,
   education and so on).
3. **Write the reports.** The reports are written from the profile and the CV, one after another
   in the order shown on the page (at the same time if `LLM_MAX_CONCURRENCY` is raised). Each answer
   is checked against a schema; if it does not fit, the model gets one chance to fix it.
4. **Save as it goes.** Each finished report is saved to the database and pushed to the website,
   which shows the text while it is being written. If the server stops mid-way, the analysis is
   marked as failed after the restart and can be started again. With `RESUME_UNFINISHED=true` it
   continues from where it stopped instead.

## Development

Testing tools (Swagger UI, Pytest, Postman) are described step by step in
[docs/testing.md](docs/testing.md).

```bash
make lint          # ruff
make typecheck     # mypy
make test-unit     # fast tests, no database needed
make test          # all tests (needs TEST_DATABASE_URL, see docs/database.md)
LIVE_PROVIDER=ollama uv run pytest tests/live   # one real call to Ollama
```

On Windows (PowerShell has no `make`), run the commands behind the targets directly:

```powershell
uv run ruff check . ; uv run ruff format --check .
uv run mypy
uv run pytest -q -m "not integration and not live"
uv run pytest -q
$env:LIVE_PROVIDER = "ollama"; uv run pytest tests/live; Remove-Item Env:LIVE_PROVIDER
```

## Running everything in Docker

```bash
docker compose up --build -d                 # database + API on :8000
docker compose --profile ollama up -d        # also start Ollama in a container
docker compose exec ollama ollama pull qwen3.5:4b
```

Run only one API process per container; the background jobs live inside that process.

## Project layout

```
src/cv_agent/
  api/         routes and request/response models
  agent/       the analysis graph, its steps and the report schemas
  llm/         model setup, prompts, schema checking, the fake model for tests
  ingestion/   reading PDF, Word and text files
  db/          tables and queries
  accounts.py  users, account lock, sessions, API keys and roles
  security.py  password rule and hashing, tokens, two-factor codes
  monitoring.py  request latency and Ollama health for the admin page
  exporting.py   CSV and JSON exports
  jobs/        background job runner
  ui/          the website (HTML, CSS, JS)
migrations/    database migrations (Alembic)
tests/         unit, agent, api, integration and live tests
docs/          setup and testing guides, salary sources
```
