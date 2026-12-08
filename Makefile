.PHONY: run test lint format migrate db-backup

run:
	cd backend && uvicorn app.main:app --reload

test:
	cd backend && pytest

lint:
	cd backend && ruff check . && ruff format --check .

format:
	cd backend && ruff format .

migrate:
	cd backend && python -m app.infrastructure.migrations migrate

db-backup:
	cd backend && python -m app.infrastructure.migrations backup
