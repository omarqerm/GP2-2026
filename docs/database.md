# Local PostgreSQL setup

The API keeps everything in PostgreSQL: uploaded CVs (`cvs`), analysis jobs and their results
(`analyses`), and LangGraph's checkpoint tables, which let an interrupted analysis resume after a
restart. This guide gets a local database running in about ten minutes. Option A (Docker) is the
recommended one; option B installs PostgreSQL directly on Windows if Docker is not an option.

Commands are given for Windows PowerShell. On macOS/Linux the same `docker compose` and `uv run`
commands work as written, and `make db-up`, `make db-setup`, `make db-reset` are shortcuts.

## What gets created

| Database | Used by | Contents |
| --- | --- | --- |
| `cv_agent` | the API (`DATABASE_URL`) | `users`, `user_sessions`, `api_keys`, `problem_reports`, `cvs`, `analyses`, `alembic_version`, `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations` |
| `cv_agent_test` | the test suite (`TEST_DATABASE_URL`) | recreated from scratch on every test run, never put real data here |

`users`, `user_sessions` and `api_keys` hold accounts, signed-in sessions and integrators' keys
(sessions and keys are stored only as SHA-256 hashes). `problem_reports` holds what users write on
the **About us** page; admins read and resolve them on the **Admin** page. `cvs` holds one row per unique CV text per
user (deduplicated by SHA-256) with the extracted text. The uploaded file itself is never stored:
it is written to a private temporary folder while the text is read, then deleted straight away
(see "How it works" in the README). `analyses` holds one row per analysis
request: status (`queued`, `running`, `completed`, `partial`, `failed`), the requested and finished
sections, the extracted profile and the section results as JSONB, the optional job description used for the ATS score, token usage and timings.
Deleting a CV deletes its analyses (`ON DELETE CASCADE`). The schema is defined in
`src/cv_agent/db/models.py` and versioned by Alembic in `migrations/versions/`.

## 0. Prerequisites (once per machine)

1. **uv** (Python project manager). In PowerShell:
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
   Close and reopen the terminal, then check `uv --version` shows 0.12 or newer.
2. **Docker Desktop** for Windows (option A only): install from docker.com, let it enable WSL 2,
   restart, then start Docker Desktop and wait until it says "Engine running".
   Check with `docker compose version`.
3. In the project folder, install the Python dependencies: `uv sync`

## 1. Create your `.env` with fresh credentials

Generate a password (letters and digits only, so it is safe inside a URL):

```powershell
Copy-Item .env.example .env
-join ((48..57) + (65..90) + (97..122) | Get-Random -Count 32 | ForEach-Object { [char]$_ })
```

Open `.env` and paste the generated value in **four** places: `POSTGRES_PASSWORD`, and the
password part of `DATABASE_URL` and `TEST_DATABASE_URL` (the text between `cv_agent:` and `@`).
Also set `API_KEYS` to any long random string (a server-wide key for scripts and tests), and
`LLM_PROVIDER=fake` until the Ollama model is set up.

```dotenv
POSTGRES_USER=cv_agent
POSTGRES_PASSWORD=Xy7...your32chars
POSTGRES_DB=cv_agent
DATABASE_URL=postgresql://cv_agent:Xy7...your32chars@localhost:5432/cv_agent
TEST_DATABASE_URL=postgresql://cv_agent:Xy7...your32chars@localhost:5432/cv_agent_test
```

`.env` is gitignored: each teammate makes their own, and it is never committed.

## 2A. Start PostgreSQL with Docker (recommended)

```powershell
docker compose up -d --wait db
```

This starts PostgreSQL 17 in a container named `gp2-db-1`, stores its data in the Docker volume
`cv_agent_pgdata` (it survives restarts and `docker compose down`), creates both databases on the
first start, and only listens on `127.0.0.1:5432`, so nobody else on your network can reach it.
The container restarts by itself when Docker Desktop starts.

**Port 5432 already in use?** That usually means a native PostgreSQL is installed. Either stop
that service (Services app, "postgresql-x64-NN"), or add `POSTGRES_PORT=5433` to `.env` and
change `:5432` to `:5433` in both URLs.

## 2B. Or: install PostgreSQL natively on Windows

1. Download the PostgreSQL 17 installer for Windows from postgresql.org (EDB build) and run it.
   Keep port 5432, and choose a password for the `postgres` superuser (write it down; it is not
   the app password).
2. Open "SQL Shell (psql)" from the Start menu, press Enter through the prompts, enter the
   `postgres` password, then run (with your generated password):
   ```sql
   CREATE ROLE cv_agent LOGIN PASSWORD 'Xy7...your32chars';
   CREATE DATABASE cv_agent OWNER cv_agent;
   CREATE DATABASE cv_agent_test OWNER cv_agent;
   ```
3. The `POSTGRES_*` lines in `.env` are only read by Docker and can stay as they are; what matters
   is that `DATABASE_URL` and `TEST_DATABASE_URL` match the role and password you just created.

## 3. Create the tables

```powershell
uv run alembic upgrade head          # cvs, analyses (Alembic migrations)
uv run cv-agent setup-checkpointer   # LangGraph checkpoint tables
uv run cv-agent doctor               # should end with "status: ok"
```

Both commands are safe to run again; they only apply what is missing. Run `alembic upgrade head`
again whenever someone adds a migration.

## 4. Check it works end to end

```powershell
uv run pytest -q                     # all tests, including the ones that need the database
uv run cv-agent serve                # API on http://localhost:8000/docs (leave it running)
```

In a second terminal, add two sample analyses (English and Arabic) through the real API using the
built-in `fake` provider, so no model is needed:

```powershell
uv run python scripts/seed_db.py
```

Both lines should end in `completed`. Add `--provider ollama` once Ollama is set up to seed with
real model output instead.

## 5. Look at the data

- From the container: `docker compose exec db psql -U cv_agent -d cv_agent`, then for example
  `\dt` (tables), `SELECT id, status, provider, created_at FROM analyses ORDER BY created_at DESC;`,
  `\q` to quit.
- With a GUI: pgAdmin or DBeaver, host `localhost`, port `5432`, database `cv_agent`, user
  `cv_agent`, your password.

## Everyday commands

| Task | Command |
| --- | --- |
| Start the database | `docker compose up -d --wait db` |
| Stop it (keeps data) | `docker compose stop db` |
| Back up | `docker compose exec db pg_dump -U cv_agent -d cv_agent -Fc -f /tmp/cv_agent.dump` then `docker compose cp db:/tmp/cv_agent.dump .` |
| Restore a backup | `docker compose cp cv_agent.dump db:/tmp/` then `docker compose exec db pg_restore -U cv_agent -d cv_agent --clean --if-exists /tmp/cv_agent.dump` |
| Delete old CVs / checkpoints | `uv run cv-agent purge-cvs --days 30`, `uv run cv-agent prune-checkpoints --days 7` |
| Add a schema change | edit `src/cv_agent/db/models.py`, then `uv run alembic revision --autogenerate -m "what changed"`, review the file, `uv run alembic upgrade head` |

**Start over with an empty database** (deletes every CV and analysis; also needed after changing
`POSTGRES_USER`, `POSTGRES_PASSWORD` or `POSTGRES_DB`, which only apply to a brand-new volume):

```powershell
docker compose rm --stop --force db
docker volume rm cv_agent_pgdata
docker compose up -d --wait db
uv run alembic upgrade head
uv run cv-agent setup-checkpointer
```

## Running the whole stack in Docker

`docker compose up --build -d` builds the API image, runs a one-off `migrate` container
(`alembic upgrade head` and `setup-checkpointer`) against the `db` service, then starts the API on
port 8000. The containers reach the database as `db:5432` and use the same `POSTGRES_*`
credentials from `.env`. Do not run this and `uv run cv-agent serve` at the same time; both want
port 8000.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `set POSTGRES_PASSWORD in .env` | `.env` is missing or has no `POSTGRES_PASSWORD`; see step 1. |
| `password authentication failed for user "cv_agent"` | The password in `DATABASE_URL` differs from the one the volume was created with. Fix the URL, or start over (above) to apply the new password. |
| `connection refused` / `timeout` | The database is not running: `docker compose ps`, then `docker compose up -d --wait db`. Make sure Docker Desktop is started. |
| `database "cv_agent_test" does not exist` | The volume was created before this setup. Run `docker compose exec db createdb -U cv_agent cv_agent_test`. |
| `relation "analyses" does not exist` | Step 3 was skipped. |
| `checkpointer tables: missing` in `doctor` | Run `uv run cv-agent setup-checkpointer`. |
