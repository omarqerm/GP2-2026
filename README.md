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
| Reading CVs | pdfplumber, pypdf, python-docx, LibreOffice (for old .doc files) |
| Website | HTML, CSS, JavaScript, served by the backend |
| Tooling | uv, ruff, mypy, pytest, Docker |

## Getting started

You need [uv](https://docs.astral.sh/uv/), Docker Desktop (or PostgreSQL installed directly) and
Ollama. Two guides walk through it step by step, Windows included:

- [docs/database.md](docs/database.md): the local database
- [docs/ollama-setup.md](docs/ollama-setup.md): the local model

Optional: install [LibreOffice](https://www.libreoffice.org/download/) (free) if you want to
accept old `.doc` files. It is found automatically; set `LIBREOFFICE_PATH` in `.env` if not.

Short version:

```bash
cp .env.example .env                 # then set API_KEYS and the database password
uv sync
docker compose up -d --wait db       # PostgreSQL on 127.0.0.1:5432
uv run alembic upgrade head
uv run cv-agent setup-checkpointer
ollama pull qwen3.5:4b
uv run cv-agent doctor               # checks the database and the model
uv run cv-agent serve --reload
```

Then open http://localhost:8000. The page asks for an API key the first time: use one of the
values from `API_KEYS` in `.env`.

To try a CV from the command line without the website:

```bash
uv run cv-agent analyze path/to/cv.pdf
uv run cv-agent analyze path/to/cv.docx --sections professional_summary improvement_tips --language ar
```

Set `LLM_PROVIDER=fake` to get canned answers instantly while the model is not set up yet.

## API

Every `/v1` route needs the header `X-API-Key: <key>`. Interactive docs are at
http://localhost:8000/docs and [docs/api.http](docs/api.http) has example requests.

| Method | Path | What it does |
|---|---|---|
| GET | `/healthz`, `/readyz` | is the server up / is the database reachable |
| GET | `/v1/meta` | model, versions and section names |
| POST | `/v1/analyses` | upload a CV and start an analysis (multipart form) |
| POST | `/v1/analyses/text` | same, with the CV as text (JSON) |
| GET | `/v1/analyses/{id}` | status and the reports finished so far |
| GET | `/v1/analyses/{id}/stream` | live progress as Server-Sent Events |
| GET | `/v1/analyses` | list recent analyses |
| DELETE | `/v1/analyses/{id}` | delete an analysis |
| POST | `/v1/cvs`, `/v1/cvs/text` | store a CV without analysing it |
| GET / DELETE | `/v1/cvs/{id}` | read or delete a stored CV (and its analyses) |
| POST | `/v1/cvs/{id}/analyses` | analyse a stored CV |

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
3. **Write the reports.** The ten reports are written in parallel from the profile and the CV.
   Each answer is checked against a schema; if it does not fit, the model gets one chance to fix it.
4. **Save as it goes.** Each finished report is saved to the database and pushed to the website,
   which shows the text while it is being written. If the server restarts mid-way, the analysis
   continues from where it stopped.

More detail for developers is in [docs/architecture.md](docs/architecture.md).

## Development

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

Everything runs natively on Windows; async database access uses a selector event loop there,
because psycopg cannot use the default Proactor loop.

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
  jobs/        background job runner
  ui/          the website (HTML, CSS, JS)
migrations/    database migrations (Alembic)
tests/         unit, agent, api, integration and live tests
docs/          setup guides and developer notes
```
