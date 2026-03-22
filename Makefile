.PHONY: run test lint format migrate dev-web build-web sync-types dev install

# === Backend ===
run:
	cd server && uvicorn hive.main:app --reload --port 8080

test:
	cd server && pytest tests/ -v --tb=short

lint:
	cd server && ruff check hive/ tests/
	cd web && npx next lint

format:
	cd server && ruff format hive/ tests/

migrate:
	cd server && alembic upgrade head

migrate-new:
	cd server && alembic revision --autogenerate -m "$(msg)"

# === Frontend ===
dev-web:
	cd web && npm run dev

build-web:
	cd web && npm run build

# === Shared types ===
sync-types:
	@echo "TODO: generate api_types.ts from packages/shared/api_types.py"
	@echo "MVP: manual sync is fine"

# === Full stack ===
dev:
	make run & make dev-web

install:
	cd server && pip install -e ".[dev]"
	cd web && npm install
