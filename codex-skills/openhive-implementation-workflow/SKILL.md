---
name: openhive-implementation-workflow
description: "Implement or fix OpenHive code using repo-local architecture rules, narrow validation loops, and OpenHive-specific proof expectations. Use when Codex needs to build a multi-file change, land a bug fix with a regression test, update shared contracts across server and web, or make dashboard changes without violating gateway, runtime, or scope-isolation constraints."
---

# OpenHive Implementation Workflow

Use this skill for repository-grounded implementation work. Treat the repo as
the source of truth. Do not implement OpenHive changes from generic engineering
advice alone.

## Read Order

Before editing code, read in this order:

1. `AGENTS.md`
2. `LESSONS.md`
3. the nearest scoped `AGENTS.md` for the files you will edit
4. the smallest set of supporting docs needed for the change

For most implementation tasks, the highest-signal supporting docs are:

- `docs/ARCHITECTURE.md`
- `docs/DEVELOPMENT.md`
- `docs/project-layout.md`
- one relevant issue draft, spec, or protocol file if the task continues an
  active workstream

If the task is tied to an existing implementation plan, also inspect the
relevant tests before editing code.

## When To Use

Use for requests like:

- "implement this feature"
- "fix this bug"
- "make this dashboard change"
- "wire this shared contract through server and web"
- "land the next slice of this workstream"

Do not use when the task is primarily about:

- shaping rough requirements - use `codex-skills/openhive-structural-spec/SKILL.md`
- review or release-hardening checks - use `codex-skills/openhive-review-workflow/SKILL.md`
- public docs, website, or marketplace maintenance - use `codex-skills/openhive-public-surfaces/SKILL.md`
- crafting a copy-paste execution prompt - use `codex-skills/openhive-prompt-crafter/SKILL.md`

## Workflow Modes

Choose one mode before acting.

### 1. `multi-file-implementation`

Use when the change touches more than one file or crosses a boundary.

Workflow:

1. identify the smallest reachable slice
2. inspect the current source and the closest relevant tests
3. implement the narrowest complete change
4. run a narrow validation loop immediately
5. expand only after the slice is green

Prefer thin vertical slices over broad rewrites.

### 2. `bug-fix`

Use when expected behavior differs from actual behavior.

Workflow:

1. reproduce the bug
2. add or update a regression test first
3. make the test fail for the right reason
4. implement the fix
5. rerun the narrow test and then the repo-level validation path

Do not treat "seems fixed" as proof.

### 3. `shared-contract-change`

Use when the change touches `packages/shared/`, API response models, or typed
frontend/backend boundaries.

Workflow:

1. identify the contract that changes
2. update the shared type or boundary model deliberately
3. update server and web in the same change
4. verify serialization, validation, and consumer usage all still match
5. run the narrow surface tests plus repo-root validation

Breaking changes to `packages/shared/` are not complete until both sides are
updated together.

### 4. `dashboard-change`

Use for Next.js dashboard pages, components, and dashboard API consumption.

Workflow:

1. preserve the existing dashboard information architecture unless the task
   explicitly changes it
2. use shared API types and the project API layer
3. avoid raw per-component fetch logic
4. validate with targeted frontend tests or build checks
5. if behavior depends on browser runtime, add a browser verification step when
   the environment is available

Keep frontend work aligned with backend contracts and dashboard i18n patterns.

### 5. `implementation-and-follow-through`

Use when the user wants one pass that:

1. implements the next reachable slice
2. validates it
3. updates contributor-facing docs if public repo expectations changed
4. summarizes the remaining reachable backlog or proof gaps

This is the default escalation path when implementation uncovers small doc or
workflow follow-through that belongs in the same change.

## OpenHive-Specific Invariants

Always preserve these rules while implementing:

- `HiveAgent` remains the only agent runtime.
- `server/hive/` remains scenario-agnostic.
- scoped database access goes through `ScopedDB`.
- gateway flows remain LLM-free unless the docs explicitly describe a bounded
  relay path.
- reusable secrets do not leak into logs, prompts, tests, or committed files.
- agent lifecycle work goes through `AgentPool` abstractions.
- `packages/shared/` changes stay synchronized across server and web.

Also preserve the repo working rules:

- use strict typing and avoid `Any`
- fail loudly with typed exceptions
- use Pydantic v2 at external boundaries
- do not mutate Pydantic models after construction
- put local debugging byproducts under `.artifacts/`

## Validation Expectations

Use the narrowest useful loop while iterating, then finish with the repo-root
path that matches the change.

Typical validation choices:

- backend narrow loop:
  - `cd server && .venv/bin/python -m pytest tests/... -v --tb=short -m "not integration"`
  - `cd server && uv run ruff check hive/ tests/`
- frontend narrow loop:
  - `cd web && npm run test`
  - `cd web && npm run build`
- repo-root validation:
  - `python3 scripts/validate.py quick`
  - `python3 scripts/validate.py quick --profile ci`
  - `python3 scripts/validate.py full` when the change affects release behavior

If live API flows, auth, routing, or other critical integration paths changed,
use the stronger validation path described in `docs/DEVELOPMENT.md` when the
environment is ready.

## Implementation Heuristics

Prefer these patterns:

- reuse existing commands and structure instead of inventing parallel workflows
- update the nearest tests along with the code
- keep abstractions minimal and task-driven
- add contributor-facing docs when repo expectations changed materially

Avoid these failure modes:

- changing gateway code in ways that introduce LLM calls
- bypassing scoped DB access
- touching `packages/shared/` without checking both consumers
- fixing bugs without a regression test
- broad cleanup unrelated to the requested slice

## Output Shape

When using this skill, report:

1. chosen mode
2. the slice implemented or fixed
3. validation run
4. any remaining proof gaps or environment-bound follow-up
