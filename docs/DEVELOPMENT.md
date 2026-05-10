# OpenHive Development Guide

This document defines the canonical local development and validation commands
for OpenHive contributors and coding agents.

For environment pitfalls and confirmed fixes, also read
[`LESSONS.md`](../LESSONS.md).

## Prerequisites

- Python 3.12 via the backend virtualenv at `server/.venv/`
- `uv` for backend dependency management
- Node.js 20.9+ and `npm` for the dashboard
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

Dashboard scripts in `web/package.json` run through `web/scripts/with-node.sh`,
which prefers `OPENHIVE_NODE_BIN`, then PATH `node`, then local `fnm` / Volta /
asdf installs so `npm run test` and `npm run build` do not silently fall back to
an older system Node.

### Optional Sandbox

If you want the Keeper dev-task workflow locally, start the sandbox API in a
second terminal. The fastest source-local loop is:

```bash
make run-sandbox
```

Equivalent source-local command:

```bash
cd server && uv run uvicorn hive.container.sandbox_entrypoint:app --reload --port 8091
```

For a local run that is closer to the production sandbox image, use the Docker
Compose sandbox profile instead:

```bash
make run-sandbox-container
```

Notes:

- set `HIVE_SANDBOX_URL=http://127.0.0.1:8091` in your local env or `.env`
- `make run-sandbox` is the recommended source-local developer loop because it
  can directly use local paths and the source checkout
- `make run-sandbox-container` builds `Dockerfile.sandbox` and starts the
  profiled `sandbox` service from `docker-compose.yml`; this is better for
  image-parity checks, but host workspace paths may require archive seeding or
  an apply relay when the container cannot see the same filesystem path
- source-local sandbox startup falls back to `.runtime/sandbox/` for task and
  command state when container-only `/sandbox` storage is not writable
- the canonical current sandbox coding path is the default
  `HIVE_SANDBOX_CODING_BACKEND=codex_cli` mode
- by default, the `codex_cli` path still keeps provider keys scrubbed from the
  child process; set `HIVE_SANDBOX_CODEX_AUTH_MODE=env` plus
  `HIVE_SANDBOX_CODEX_ENV_ALLOWLIST=OPENAI_API_KEY,...` only when you
  intentionally want the sandbox `codex` subprocess to receive specific
  provider env vars from the sandbox runtime env
- the sandbox defaults to `HIVE_SANDBOX_CODEX_MODEL=qwen3-max`; override that
  env var when your actual Codex provider only supports a different model such
  as `gpt-5.4`
- `HIVE_SANDBOX_CODING_BACKEND=relay_helper` is an explicit opt-in path for
  relay-backed sandbox proof and validation work, not the default local loop
- `HIVE_SANDBOX_CODING_BACKEND=deterministic_proof` is only for Docker/local
  verification of the Work Run control loop. It writes deterministic proof
  output instead of calling an LLM, so proof claims must stay limited to
  sandbox orchestration, checkpoint, artifact, and resume behavior.
- the env-auth path is operationally useful for real `codex_cli` execution, but
  it is still a direct-env path, not the future relay/token flow
- if you do not need Keeper dev-task workflows, you can skip the sandbox
  process entirely

Docker-backed Work Run resume proof:

```bash
make verify-work-run-resume-docker
```

This starts the sandbox Docker Compose profile with the source-mounted
deterministic proof backend, creates a sandbox-backed Work Run from an
archive-seeded workspace, forces the first attempt stale in the local database,
resumes it in place, and writes a non-secret proof summary under
`.artifacts/work-run-resume-docker-live/`.

## Validation Entry Points

Use the unified validation script from the repo root:

```bash
python3 scripts/validate.py quick
python3 scripts/validate.py full
python3 scripts/validate.py quick --profile ci
python3 scripts/validate.py full --profile release --scope frontend
python3 scripts/validate.py full --profile release --include-live-backend
python3 scripts/validate.py full --profile release --include-live-backend --include-live-user-flow
make validate-release-scan
python3 scripts/validate.py full --profile release \
  --trust-boundary-scan-path /path/to/log-or-artifact-dir
```

Modes:

- `quick` — architecture lint, backend Ruff, backend unit tests, frontend lint,
  frontend unit tests, and shared API contract sync
- `full` — everything in `quick` plus the production frontend build

Profiles:

- `local` — default contributor baseline
- `ci` — `local` plus frontend `tsc` and the credential-boundary acceptance slice
- `release` — `ci` plus release-oriented executable checks such as frontend
  build, fixture-backed Playwright dashboard regression, trust-boundary
  verification, and Kubernetes manifest validation. For `backend` or `all`
  scope, the release profile also requires `--include-live-backend`. Add
  `--include-live-user-flow` when you also want the real dashboard + sandbox
  acceptance lane.

GitHub Actions reuses `python3 scripts/validate.py quick` as the shared CI
baseline and then adds CI-only checks such as frontend `tsc`, Playwright, and
Kubernetes manifest validation. The hosted workflow also runs the
credential-boundary acceptance slice from the `--profile ci` contract, while
backend `pyright` remains a separate advisory job until the existing type debt
is burned down.

Live backend release lane:

```bash
python3 scripts/validate.py full --profile release --include-live-backend
python3 scripts/validate.py full --profile release --include-live-backend --include-live-user-flow
```

`--include-live-backend` expects a running backend server plus the release smoke
environment such as `TEST_ADMIN_TOKEN`. The backend or all-scope release
profile fails closed without this flag so the live-server lane cannot be
treated as optional release proof. Live validation subprocesses load repo-root
`.env` values for missing environment keys without printing them, so operators
can keep smoke credentials such as `TEST_ADMIN_TOKEN` and local URLs in `.env`;
already exported shell variables take precedence.

`--include-live-user-flow` adds the real browser-based activation, project
creation, Keeper chat, dev-task approve/reject, and PM auth-denial flow from
`scripts/verify/live_user_flow_acceptance.mjs`. It also requires a running
dashboard and sandbox, and currently assumes local URLs unless you override
`HIVE_API_BASE_URL`, `HIVE_DASHBOARD_BASE_URL`, `HIVE_SANDBOX_URL`,
`HIVE_LIVE_ACCEPTANCE_ADMIN_USERNAME`, or
`HIVE_LIVE_ACCEPTANCE_ADMIN_PASSWORD`.

Business Operations closed-loop readiness:

```bash
python3 scripts/verify/business_ops_readiness.py --strict
python3 scripts/validate.py quick --include-business-ops-readiness
python3 scripts/verify/business_ops_readiness.py --strict --lane dingtalk_source_ingestion
```

Use this gate before publishing Business Operations live-proof claims. The
readiness helper loads the repo `.env` and generated
`.artifacts/business-operations-platform-live-proof/business-ops-proof.env`
metadata by default, reports required environment key names only, and never
prints configured values. It also scans proof artifacts for configured
secret-like environment values such as tokens, credentials, passwords, and API
keys; any match fails the command without rendering the secret value.

`--strict` without `--lane` enforces the default release proof set and still
reports future ecosystem lanes such as DingTalk, Gmail, CRM, and social/review
feeds as non-blocking environment blockers. Passing one or more `--lane` values
makes those explicitly requested lanes blocking, so expansion-lane live-proof
claims still fail closed until their environment and artifacts exist.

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
python3 scripts/verify/business_ops_readiness.py --strict --format text
```

### Frontend

```bash
cd web && npm run lint
cd web && npm run test
cd web && npm run build
cd web && npm run test:e2e
```

## Evaluation Harness

Use the repo-native eval harness when you want repeatable OpenHive scorecards
and longitudinal records under `.artifacts/evals/`:

```bash
make eval-core
python3 scripts/evals/run.py --pack evals/packs/openhive-core-smoke.json
make eval-customer-delivery-risk
make eval-live
make eval-report pack=openhive-core-offline
python3 scripts/evals/generate_benchmark_pack.py --benchmark gaia --source /path/to/export.jsonl --profile evals/profiles/gaia.local-chat.template.json
python3 scripts/evals/run_live_benchmark.py --benchmark gaia --source /path/to/export.jsonl --project-id proj_demo
python3 scripts/evals/run.py --pack evals/packs/openhive-core-offline.json --label baseline
python3 scripts/evals/report.py --pack-id openhive-core-offline
```

- `eval-core` runs the checked-in offline pack backed by acceptance tests and
  shadow/sandbox regression slices
- `eval-customer-delivery-risk` runs the AI-native wedge regression pack:
  deterministic Customer & Delivery Risk scoring plus external-system outcome
  simulator checks; scorecards are written under `.artifacts/evals/`
- `eval-live` runs the live operator pack and will auto-start missing local
  backend, dashboard, and sandbox services before the run
- `eval-report` renders the persisted history index into a markdown trend report
- benchmark sandbox runners can use `HIVE_BENCH_WORKSPACE_MAP=/path/to/map.json`
  to resolve case ids or repo ids to local repo checkouts deterministically

See `docs/evaluation-harness.md` and `evals/README.md` for the schema, record
layout, and extension workflow.

### External-System Test Lanes

Use three layers for integrations such as Feishu, DingTalk, CRM, and outcome
tracking:

- versioned fixtures under `server/tests/fixtures/external_systems/` for stable
  request/response and webhook payload shapes
- stateful simulators under `server/tests/simulators/` for idempotency, webhook
  duplication, orphan reconciliation, polling/webhook races, and named upstream
  failures without live credentials
- real sandbox smoke tests only for release/nightly proof, because they need
  external accounts, credentials, and provider-specific quotas

Run the current reusable simulator lane directly with:

```bash
cd server && .venv/bin/python -m pytest tests/test_external_systems -q
```

## Local Artifacts

Keep local runtime byproducts out of the repo root.

- Put screenshots, debug logs, traces, and similar ad hoc outputs under
  `.artifacts/`.
- Prefer scoped subdirectories such as `.artifacts/screenshots/`,
  `.artifacts/logs/`, and `.artifacts/traces/`.
- When writing one-off Claude/Codex helper scripts for local debugging, use
  `.artifacts/` as the default output root unless the task already has a more
  specific repo-owned artifact location.

## Recommended Workflow

For most changes:

1. run a narrow test while iterating
2. run `python3 scripts/validate.py quick`
3. if you want to run the stricter intended CI profile locally, run
   `python3 scripts/validate.py quick --profile ci`
4. if the change affects release behavior or dashboard packaging, run
   `python3 scripts/validate.py full`
5. if you are preparing a release-oriented verification pass, run
   `python3 scripts/validate.py full --profile release --scope frontend`
6. if the change touches live API flows, auth, routing, or other critical
   integration paths, or if you need backend/all-scope release proof, add
   `--include-live-backend` when the environment is ready

## Review Workflow

For repository-grounded review or check work, use the repo-local workflow file:

- `codex-skills/openhive-review-workflow/SKILL.md`

Copy-paste prompts live in:

- `docs/prompts/openhive-review-workflow.md`

The `codex-skills/` files are checked into this repo as workflow guides. In the
current Codex CLI, they are not auto-discoverable `$skill-name` aliases, so
open the `SKILL.md` file directly when you want to use one.

Use this workflow when you want review output tied to:

- repo architecture and scoped `AGENTS.md` rules
- the canonical `scripts/validate.py` profiles
- release-hardening and trust-boundary docs
- actionable follow-up issues or doc updates instead of generic review notes

## Implementation Workflow

For repository-grounded implementation and bug-fix work, use the repo-local
workflow file:

- `codex-skills/openhive-implementation-workflow/SKILL.md`

Use this workflow when you want implementation tied to:

- bug-fix proof via regression tests first
- narrow validation loops before broader repo-root validation
- synchronized `packages/shared/`, server, and web updates when contracts change
- OpenHive-specific runtime, gateway, and scope-isolation constraints

## Public-Surface Workflow

For repository-grounded website, marketplace, and public-doc maintenance, use
the repo-local workflow file:

- `codex-skills/openhive-public-surfaces/SKILL.md`

Copy-paste prompts live in:

- `docs/prompts/openhive-public-surfaces.md`

Use this workflow when you want public-surface output tied to:

- `docs/public-context/` as the shared public-truth layer
- `scripts/update_public_surfaces.py` for scan, validate, sync, and all-in-one runs
- conservative claims aligned with architecture and marketplace boundaries
- explicit downstream follow-through for `openhive-site` and `openhive-marketplace`

## Notes

- Backend tests should use `server/.venv/bin/python`, not `python3.14`.
- `tests/test_e2e/` require a live server; they are intentionally not part of
  the default quick loop.
- `--profile ci` now matches the repo's required CI-profile contract; backend
  `pyright` remains a separate advisory job in `.github/workflows/ci.yml`.
- `--profile release` runs heavier checks and expects local Playwright/browser
  and Kubernetes tooling to be available; backend or all-scope release runs
  additionally require `--include-live-backend`.
- `scripts/verify/trust_boundary.py` is the current executable entrypoint for
  release-oriented secret-boundary checks; it runs a targeted pytest suite and
  can optionally scan supplied log or artifact paths for leak patterns.
- `--trust-boundary-scan-path` on `scripts/validate.py` passes one or more
  paths through to the release-profile trust-boundary helper so a release run
  can check generated logs or artifacts without a separate manual command.
- `make validate-release-scan` now runs the release profile against the
  repo-shipped clean fixture under
  `scripts/verify/fixtures/trust_boundary_scan/clean/`; set `scan_path=...`
  to override it with a real log or artifact directory.
- `server/scripts/check_api_contracts.py` fails when `packages/shared/`
  generated artifacts drift from the backend schema. Regenerate them with
  `make sync-types`.
- sandbox-facing review and trust-boundary work should keep the default
  `codex_cli` path and the opt-in `relay_helper` path clearly distinguished in
  both docs and validation notes.
- The architecture lint is intentionally small and high-signal. If a rule needs
  to be added, prefer updating the lint script rather than relying on a new
  prompt reminder.
