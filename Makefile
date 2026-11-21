.PHONY: dev test test-unit lint fmt typecheck migrate revision setup-checkpointer up down fixtures

dev:            ## run the API with reload
	uv run cv-agent serve --reload

test:           ## full test suite (integration tests need TEST_DATABASE_URL)
	uv run pytest -q

test-unit:      ## fast tests only
	uv run pytest -q -m "not integration and not live"

lint:
	uv run ruff check . && uv run ruff format --check .

fmt:
	uv run ruff format . && uv run ruff check --fix .

typecheck:
	uv run mypy

migrate:        ## apply Alembic migrations (uses DATABASE_URL_DIRECT when set)
	uv run alembic upgrade head

revision:       ## autogenerate a migration: make revision m="add thing"
	uv run alembic revision --autogenerate -m "$(m)"

setup-checkpointer:
	uv run cv-agent setup-checkpointer

up:             ## local stack via docker compose (postgres + api; add --profile ollama)
	docker compose up --build -d

down:
	docker compose down

fixtures:       ## regenerate synthetic CV fixtures
	uv run python scripts/make_fixtures.py
