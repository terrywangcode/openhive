# OpenHive Development Guide

This document defines the canonical local development and validation commands
for OpenHive contributors and coding agents.

For environment pitfalls and confirmed fixes, also read
[`LESSONS.md`](../LESSONS.md).

## Prerequisites

- Python 3.12 via the backend virtualenv at `server/.venv/`
- `uv` for backend dependency management
- Node.js and `npm` for the dashboard
- Docker for local PostgreSQL

## Install

From the repo root:

```bash
make install
```

This runs:

- `cd server && uv sync --all-extras`
- `cd web && npm install`

## Local Runtime Commands

### Backend

```bash
make db
make run
```

Equivalent backend commands:

```bash
cd server && uv run alembic upgrade head
cd server && uv run uvicorn hive.main:app --reload --port 8080
```

### Frontend

```bash
make dev-web
```

Equivalent frontend command:

```bash
cd web && npm run dev
```

## Validation Entry Points

Use the unified validation script from the repo root:

```bash
python3 scripts/validate.py quick
python3 scripts/validate.py full
```

Modes:

- `quick` — architecture lint, backend Ruff, backend unit tests, frontend lint,
  frontend unit tests, and shared API contract sync
- `full` — everything in `quick` plus the production frontend build

Optional end-to-end API smoke tests:

```bash
python3 scripts/validate.py full --include-e2e
```

`--include-e2e` expects a running backend server plus the normal integration
test environment such as `TEST_ADMIN_TOKEN`.

## Direct Commands

Use these when you want a narrower validation loop.

### Backend

```bash
cd server && .venv/bin/python scripts/check_api_contracts.py
cd server && .venv/bin/python scripts/lint_architecture.py
cd server && uv run ruff check hive/ tests/
cd server && .venv/bin/python -m pytest tests/ -v --tb=short -m "not integration"
cd server && .venv/bin/python -m pytest tests/test_e2e/ -v --tb=short -m integration
python3 scripts/verify/api_smoke.py
```

### Frontend

```bash
cd web && npm run lint
cd web && npm run test
cd web && npm run build
cd web && npm run test:e2e
```

## Recommended Workflow

For most changes:

1. run a narrow test while iterating
2. run `python3 scripts/validate.py quick`
3. if the change affects release behavior or dashboard packaging, run
   `python3 scripts/validate.py full`
4. if the change touches live API flows, auth, routing, or other critical
   integration paths, add `--include-e2e` when the environment is ready

## Notes

- Backend tests should use `server/.venv/bin/python`, not `python3.14`.
- `tests/test_e2e/` require a live server; they are intentionally not part of
  the default quick loop.
- `server/scripts/check_api_contracts.py` fails when `packages/shared/`
  generated artifacts drift from the backend schema. Regenerate them with
  `make sync-types`.
- The architecture lint is intentionally small and high-signal. If a rule needs
  to be added, prefer updating the lint script rather than relying on a new
  prompt reminder.
