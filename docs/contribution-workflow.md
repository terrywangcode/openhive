# OpenHive Contribution Workflow

This guide defines the everyday branch, PR, and commit conventions for
OpenHive contributors.

Use it together with:

- [`CONTRIBUTING.md`](../CONTRIBUTING.md) for the quick contributor rules
- [`docs/release-workflow.md`](release-workflow.md) for shipped-version maintenance

## Branch strategy

Do not develop directly on `main`.

Use these rules instead:

- `main` stays as the integration branch for the next release
- `release/0.9-preview` is only for shipped `0.9.x` preview maintenance
- everyday work happens on short-lived topic branches

### Branch source

Start from `main` when the work is:

- a new feature
- a non-release bug fix
- documentation
- refactoring
- tests
- engineering or CI work

Start from `release/0.9-preview` when the work is:

- a shipped `0.9.x` preview bug fix
- a patch-only doc/build fix for released users

### Branch naming

Use:

```text
<type>/<short-topic>
```

Recommended branch types:

- `feat/` — new feature
- `fix/` — normal bug fix on the active development line
- `hotfix/` — patch fix for a shipped release
- `chore/` — CI, tooling, dependency, or engineering maintenance
- `docs/` — documentation-only work
- `refactor/` — internal restructuring without feature intent
- `test/` — test-focused work

### Examples

From `main`:

- `feat/prompt-review-ui`
- `feat/runtime-ts-contracts`
- `fix/dashboard-project-create`
- `chore/openapi-ts-generation`
- `docs/feishu-setup`

From `release/0.9-preview`:

- `hotfix/0.9.1-preview-playwright-config`
- `hotfix/0.9.1-preview-login-timeout`
- `hotfix/0.9.2-preview-project-create`

## PR titles

Use:

```text
<type>: <summary>
```

Recommended PR title types:

- `feat:`
- `fix:`
- `hotfix:`
- `chore:`
- `docs:`
- `refactor:`
- `test:`

### Examples

- `feat: add prompt review comparison page`
- `fix: handle empty project usage response`
- `hotfix: fix preview Playwright webServer config`
- `chore: add OpenAPI-based TypeScript generation`
- `docs: add release maintenance workflow`

For release-branch PRs, make the scope obvious:

- `hotfix: fix preview dashboard login flow`
- `hotfix: fix preview Ruff and Playwright CI failures`

## PR description checklist

Keep PR descriptions lightweight but structured.

Use these sections:

```md
## What
What changed.

## Why
Why the change is needed.

## Validation
- ...
- ...

## Notes
- release/0.9-preview only
- needs-forward-port
```

The important thing is to make branch intent and validation obvious.

## Commit messages

Use the same style as PR titles:

```text
<type>: <summary>
```

### Examples

- `feat: add runtime event schema support`
- `fix: handle admin users query fallback safely`
- `hotfix: use process.execPath in Playwright config`
- `docs: align getting-started flow with bootstrap admin`
- `chore: switch dashboard build to webpack`
- `test: add regression coverage for tool orchestration`

## Commit sizing

Prefer one of these two patterns:

- one commit for one clear fix
- a small set of commits when each commit is independently meaningful

Good split example:

- `fix: remove unused AsyncSession import`
- `fix: sort Ruff import blocks in gateway tests`
- `hotfix: use process.execPath in Playwright config`

Good single-commit example:

- `hotfix: fix preview CI lint and Playwright config`

Avoid mixing unrelated cleanup into the same branch or commit.

## Day-to-day rules

- Keep `main` clean
- Keep topic branches short-lived
- One branch should represent one task
- One PR should have one clear purpose
- Release fixes should stay on release branches first, then be forward-ported as needed

If the work affects shipped users, follow [`docs/release-workflow.md`](release-workflow.md).
