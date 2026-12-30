# Run CV Insight on Windows, step by step

This is the shortest way to run the project on a Windows computer without Docker. Type the
commands in PowerShell, inside the project folder (the one that contains `README.md`).

## 1. Install these programs once

| Program | Where | Note |
|---|---|---|
| Python 3.13 | https://www.python.org/downloads/ | keep the "py launcher" option ticked |
| PostgreSQL 17 | https://www.postgresql.org/download/windows/ | keep port 5432 and remember the `postgres` password |
| Ollama | https://ollama.com/download | runs the AI model on your computer |

Two more are optional: LibreOffice reads old `.doc` files, and Tesseract reads scanned PDFs (see
[ocr-setup.md](ocr-setup.md)).

## 2. Install the project

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -e .
```

## 3. Create the database

Open **SQL Shell (psql)** from the Start menu, press Enter until it asks for the `postgres`
password, then run these lines. Choose your own password, letters and digits only.

```sql
CREATE ROLE cv_agent LOGIN PASSWORD 'YourPassword123';
CREATE DATABASE cv_agent OWNER cv_agent;
CREATE DATABASE cv_agent_test OWNER cv_agent;
```

## 4. Create the settings file

```powershell
Copy-Item .env.example .env
notepad .env
```

In `.env`, replace `change-me-to-a-long-random-string` with the database password in all three
places, and change `API_KEYS` to any long random text. Save the file.

## 5. Create the tables and the admin account

```powershell
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m cv_agent.cli setup-checkpointer
.venv\Scripts\python.exe -m cv_agent.cli create-user --email admin@example.com --first-name Site --last-name Admin --role admin
```

The last command asks for a password: at least 8 characters, with a number and a special character.

## 6. Download the AI model

```powershell
ollama pull qwen3.5:4b
.venv\Scripts\python.exe -m cv_agent.cli doctor
```

The check should end with `status: ok`. To look at the website without the model, set
`LLM_PROVIDER=fake` in `.env`. The reports are then ready-made examples, not real results.

## 7. Start the website

```powershell
.venv\Scripts\python.exe -m cv_agent.cli serve
```

Open http://localhost:8000 and sign in, or create a job seeker or HR account on the sign-up page.
Press Ctrl+C in PowerShell to stop. Next time, only this step is needed.

There are sample CVs to try in `tests/fixtures`: `cv_en.pdf` (English) and `cv_ar_word.pdf` (Arabic).

## 8. Run the tests (optional)

```powershell
.venv\Scripts\python.exe -m pip install --group dev
.venv\Scripts\python.exe -m pytest -q
```

## If something goes wrong

| Message | What to do |
|---|---|
| `password authentication failed` | the password in `.env` is not the one from step 3 |
| `connection refused` on port 5432 | start the `postgresql-x64-17` service in the Windows Services app |
| `relation "analyses" does not exist` | run step 5 |
| `doctor` says the model is not pulled | run `ollama pull qwen3.5:4b` |
| an "Application Control policy" error | Windows Smart App Control blocked a file; use the commands above, which start everything through `python.exe` |
