# OpenHive Agent Guide

This file is the canonical instruction layer for all coding agents working in this
repository, including Codex and Claude Code.

## Read Order

Before making changes, read in this order:

1. This `AGENTS.md`
2. `LESSONS.md`
3. The nearest scoped `AGENTS.md` in the directory you will edit
4. The private companion docs repo, usually exposed through `OPENHIVE_INTERNAL_DOCS_ROOT` or a sibling checkout described in `docs/private-docs-boundary.md`, when the task depends on unpublished architecture or product context

Instruction precedence is:

1. Nearest scoped `AGENTS.md`
2. Root `AGENTS.md`
3. `LESSONS.md`
4. Tool-specific entry files such as `CLAUDE.md`

Tool-specific files must not redefine repo policy.

## Project Overview

OpenHive is a general-purpose business Agent platform. The core runtime is
scenario-agnostic; business behavior is injected through Plugins and Skills.

Quick links:

- `docs/ARCHITECTURE.md` — concise architecture rules and boundaries
- `docs/DEVELOPMENT.md` — canonical install, run, and validation commands
- `docs/project-layout.md` — repository map
- `codex-skills/openhive-codex-workflow/SKILL.md` — umbrella Codex workflow for routing, decomposition, and serial/parallel task orchestration
- `codex-skills/openhive-implementation-workflow/SKILL.md` — repo-grounded implementation and bug-fix workflow
- `codex-skills/openhive-review-workflow/SKILL.md` — repo-grounded review workflow
- `codex-skills/openhive-public-surfaces/SKILL.md` — public docs, website, and marketplace sync workflow
- `docs/prompts/README.md` — copy-paste prompt index for repo-local workflows

Monorepo layout:

- `server/` — Python backend (FastAPI + HiveAgent runtime)
- `web/` — Next.js dashboard
- `packages/shared/` — shared API types
- `docs/` — public technical docs
- private companion docs repo — maintainer-only notes and KB, kept outside the public repo checkout

Current implementation priority is backend correctness first. Frontend work must
still preserve API contracts and shared types.

## Non-Negotiable Architecture Rules

- `HiveAgent` is the only agent runtime. Keeper, Scout, and Queen are configured instances, not separate agent classes.
- All scoped database access must go through `ScopedDB`. Do not bypass scope isolation.
- Code under `server/hive/` must remain scenario-agnostic. Business-specific logic belongs in plugins or skills.
- Gateway code is LLM-free. Do not add LLM calls to gateway flows or the Gateway Bot.
- Real secrets may only exist in gateway process memory. Never expose secrets in logs, prompts, tests, or committed files.
- Agent lifecycle operations must go through the `AgentPool` abstraction, not a concrete pool type.
- Breaking changes to `packages/shared/` require coordinated server and web updates in the same change.

## Working Rules

- Repo-facing text is English: code comments, docstrings, logs, commit messages, `AGENTS.md`, `SKILL.md`, README, and docs.
- Prefer explicit, readable code over compact cleverness.
- Fail loudly with typed exceptions. Do not swallow errors or return `None` to signal failure.
- Use strict typing. Avoid `Any`, untyped variadics, and bare dict/list payloads across boundaries.
- Use Pydantic v2 at external boundaries. Do not mutate Pydantic models after construction; use `model_copy(update=...)`.
- Keep abstractions minimal. Build only what the current task requires.
- Public-repo changes must remain understandable without private companion docs; promote contributor-relevant conclusions into `docs/`.
- Put local runtime byproducts such as screenshots, ad hoc logs, traces, and debug captures under `.artifacts/` instead of the repo root or other source directories.
- When Claude/Codex scripts need a default output location for local debugging artifacts, prefer scoped subdirectories such as `.artifacts/screenshots/`, `.artifacts/logs/`, or `.artifacts/traces/`.
- Treat repo-local runtime state as instance data, not source code. Runtime-generated project files, extension state, uploads, logs, and other mutable workspace contents must live under the configured runtime workspace root (for source-based local development, prefer a dedicated path such as `.runtime/`) and must not be committed to Git.
- Versioned defaults for runtime state must live outside the runtime workspace as seeds or templates. Files such as `GLOBAL.md`, platform memory stubs, default project scaffolds, and similar bootstrap content should be copied into the runtime workspace only when missing; once materialized there, the runtime copies are mutable instance state and must remain out of Git.

## Backend Commands

Run backend commands from `server/` unless noted otherwise:

- Install deps: `uv sync --all-extras`
- Run dev server: `uv run uvicorn hive.main:app --reload --port 8080`
- Run tests: `uv run pytest tests/ -v --tb=short -m "not integration"`
- Run e2e tests: `uv run pytest tests/test_e2e/ -v --tb=short -m integration`
- Lint: `uv run ruff check hive/ tests/`
- Format: `uv run ruff format hive/ tests/`
- Migrate DB: `uv run alembic upgrade head`
- Architecture lint: `.venv/bin/python scripts/lint_architecture.py`

Important environment notes live in `LESSONS.md`. Follow them exactly for Python version, venv, mirrors, and test pitfalls.

## Frontend Commands

Run frontend commands from `web/`:

- Install deps: `npm install`
- Run dev server: `npm run dev`
- Build: `npm run build`
- Lint: `npm run lint`
- Unit tests: `npm run test`
- E2E tests: `npm run test:e2e`

Repo-root validation:

- `python3 scripts/validate.py quick`
- `python3 scripts/validate.py full`

Frontend work must import shared API types from `packages/shared/` and use the project API layer instead of raw per-component fetch logic.

## Testing Workflow

- For bug fixes, add a failing regression test first, then implement the fix.
- Mock only external I/O boundaries such as LLM APIs, Feishu APIs, databases, or network calls.
- Do not mock internal code you own unless there is no safer alternative.
- Backend test files should mirror source layout where practical.
- Pay special attention to scope isolation, auth boundaries, and multi-channel message routing.

## Doc Roles

- `AGENTS.md` files define operating rules and local architectural constraints.
- `LESSONS.md` stores confirmed environment quirks, migration traps, and non-obvious fixes.
- `README.md` is for human onboarding, not agent policy.
- `codex-skills/` stores repo-local workflows that agents should prefer over ad hoc prompt memory for repeated tasks.
- `docs/prompts/` stores copy-paste prompt companions for those repo-local workflows.
- the private companion docs repo stores maintainer-only planning notes and the LLM KB; it is not the public source of truth.
- `CLAUDE.md` is a compatibility shim for Claude Code and must defer to `AGENTS.md`.

## Repo-Local Workflows

Prefer the repo-local workflow files when the task matches them:

- `codex-skills/` entries are checked-in workflow files for this repo, not
  auto-registered Codex CLI `$skill-name` shortcuts. Open the matching
  `SKILL.md` file directly instead of relying on `$...` syntax.

- Use `codex-skills/openhive-codex-workflow/SKILL.md` when starting a large,
  ambiguous, or multi-lane OpenHive task and you need repo-grounded routing,
  decomposition, or sub-agent orchestration.
- Use `codex-skills/openhive-review-workflow/SKILL.md` for reviews, audits, release-hardening checks, and issue shaping.
- Use `codex-skills/openhive-implementation-workflow/SKILL.md` for multi-file implementation, bug fixes, shared-contract changes, and dashboard changes that need repo-specific validation rules.
- Use `codex-skills/openhive-public-surfaces/SKILL.md` for public docs, website, marketplace, and shared-context maintenance.
- Use `docs/prompts/README.md` when you need copy-paste prompt entrypoints instead of free-form prompting.

## When Editing

- Check for a nearer scoped `AGENTS.md` before changing files in a subdirectory.
- Reuse established commands and patterns from this repo instead of introducing parallel workflows.
- If a private design note changes public behavior or contributor expectations, update the relevant file under `docs/` in the same change.
- Do not create duplicate policy in multiple agent-facing files; update the canonical source and keep references pointing to it.
