.PHONY: dev test test-unit lint fmt typecheck migrate revision setup-checkpointer up down fixtures db-up db-down db-setup db-psql db-reset db-seed

dev:
	uv run cv-agent serve --reload

test:           ## full test suite (integration tests need TEST_DATABASE_URL)
	uv run pytest -q

test-unit:
	uv run pytest -q -m "not integration and not live"

lint:
	uv run ruff check . && uv run ruff format --check .

fmt:
	uv run ruff format . && uv run ruff check --fix .

typecheck:
	uv run mypy

migrate:
	uv run alembic upgrade head

revision:       ## autogenerate a migration: make revision m="add thing"
	uv run alembic revision --autogenerate -m "$(m)"

setup-checkpointer:
	uv run cv-agent setup-checkpointer

up:
	docker compose up --build -d

down:
	docker compose down

fixtures:
	uv run python scripts/make_fixtures.py

db-up:
	docker compose up -d --wait db

db-down:
	docker compose stop db

db-setup:
	uv run alembic upgrade head
	uv run cv-agent setup-checkpointer

db-psql:
	docker compose exec db sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

db-reset:       ## DELETES all local data: drop the volume, start fresh, recreate the tables
	docker compose rm --stop --force db
	docker volume rm cv_agent_pgdata
	$(MAKE) db-up db-setup

db-seed:
	uv run python scripts/seed_db.py
