# OpenHive Preview Release Checklist

This document defines the intended `0.9.0-preview` release shape for OpenHive.

## Release positioning

`0.9.0-preview` is a **public OSS platform preview** for a **self-hosted**
OpenHive deployment. Feishu is the current baseline messaging integration, not
the public product positioning.

The release goal is:

- a new user can clone the repo
- start PostgreSQL locally
- run backend and dashboard from source
- log in with the bootstrapped admin account
- create and inspect a project without extra infrastructure

## In scope for preview

- FastAPI backend with the current `HiveAgent` runtime
- dashboard login with username/password session cookies
- project creation from the dashboard
- project detail, sessions, runs, traces, usage, admin, and settings pages
- optional Feishu channel/scout setup after the core dashboard flow works
- optional local sandbox startup for Keeper dev-task workflows after the core dashboard flow works
- backup script, health check, and source-based local setup docs

## Explicitly out of scope for preview

These remain valid backlog items, but they are not release blockers for
`0.9.0-preview`:

- fully hardened sandbox operator workflow and provider-neutral execution architecture beyond the current experimental local sandbox surface:
  `#100-104`, `#115-126`
- prompt/memory/runtime-policy expansion: `#70`, `#72-79`, `#82`, `#85`, `#96-99`
- v2 container orchestration and multi-IM expansion: `#83`, `#84`, `#86`, `#88`, `#89`
- higher-order review and analytics UX: `#90`, `#95`

## Release gates

Before cutting `0.9.0-preview`, verify all of the following:

- `make test`
- `cd web && npm test`
- `cd web && npm run build`
- `python3 scripts/validate.py full --profile release --scope frontend`
- `python3 scripts/validate.py full --profile release --include-live-backend`
- `README.md`, `docs/getting-started.md`, and `.env.example` all describe the same login/bootstrap flow
- `docs/pre-public-checklist.md` has been run before changing repository
  visibility or announcing a public preview
- the source-based local path uses `HIVE_WORKSPACE=.runtime`
- sandbox-facing docs describe one consistent local operator story:
  - sandbox is optional and experimental in `preview_local`
  - `HIVE_SANDBOX_URL` defaults to `http://127.0.0.1:8091`
  - `make run-sandbox` and `curl http://localhost:8091/healthz` are the documented local smoke checks
- preview docs describe the current secret boundary honestly:
  - encrypted-at-rest channel secrets are shipped
  - relay-backed sandbox model access keeps vendor secrets in the gateway
  - the in-process `LocalAgentPool` path is not yet described as a completed
    gateway-only vendor-secret boundary
  - the isolated runtime proof path stays referenced explicitly in
    `docs/credential-isolation-validation-plan.md` and
    `docs/release-acceptance-test-plan.md`
- first-run smoke test succeeds:
  - copy `.env.example` to `.env`
  - `docker compose up -d postgres`
  - `cd server && uv sync --all-extras && uv run alembic upgrade head`
  - run backend and dashboard
  - log in with `HIVE_ADMIN_USERNAME` / `HIVE_ADMIN_PASSWORD`
  - create a project from the Dashboard

Proof taxonomy for these gates:

- the Playwright lane is fixture-backed dashboard regression, not live backend acceptance
- the live backend release lane is the required server-backed smoke proof
- release notes and docs must keep those two proof levels distinct

## Messaging guardrails

Use these phrases in release notes and repo copy:

- "preview"
- "platform preview"
- "baseline Feishu integration"
- "self-hosted"
- "source-based local setup"
- "optional experimental sandbox workflow"

Avoid promising:

- provider-neutral sandbox execution
- a fully hardened sandbox operator workflow in `preview_local`
- gateway-only vendor-secret residency for the in-process `LocalAgentPool`
  runtime before the relay/separated-runtime work lands
- production-grade container orchestration
- multi-IM support
- complete v2 runtime architecture
