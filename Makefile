.PHONY: run test lint format migrate migrate-new dev-web build-web sync-types dev install db db-stop stop restart k8s-validate

# === Backend ===
run:
	cd server && uv run uvicorn hive.main:app --reload --port 8080

test:
	cd server && uv run pytest tests/ -v --tb=short -m "not integration"

test-e2e:
	cd server && uv run pytest tests/test_e2e/ -v --tb=short -m integration

lint:
	cd server && uv run ruff check hive/ tests/
	cd web && npx eslint src/

format:
	cd server && uv run ruff format hive/ tests/

migrate:
	cd server && uv run alembic upgrade head

migrate-new:
	cd server && uv run alembic revision --autogenerate -m "$(msg)"

# === Database (local dev) ===
db:
	docker compose up -d postgres

db-stop:
	docker compose stop postgres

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
stop:
	@echo "Stopping backend and frontend..."
	@-pkill -f 'uvicorn hive.main:app' 2>/dev/null || true
	@-pkill -f 'next dev' 2>/dev/null || true
	@sleep 1

restart: stop dev

dev:
	make run & make dev-web

install:
	cd server && uv sync --all-extras
	cd web && npm install

k8s-validate:
	kubectl kustomize deploy/k8s/base >/dev/null
	kubectl kustomize deploy/k8s/overlays/sandbox-whitelist-example >/dev/null
	sh scripts/k8s/verify-bootstrap.sh
