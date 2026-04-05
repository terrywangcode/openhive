# OpenHive Release Workflow

This guide describes how to maintain a shipped OpenHive release while `main`
continues moving toward the next version.

The goal is simple:

- keep released versions stable
- keep `main` free to evolve
- move bug fixes between those lines in a controlled way

## Branch roles

Use these branch types consistently:

- `main` — active development for the next minor or major version
- `release/v0.1` — maintenance branch for all `v0.1.x` patches
- `hotfix/v0.1.x-<short-name>` — short-lived bug-fix branch cut from `release/v0.1`

For OpenHive, `main` is expected to carry larger runtime, sandbox, memory, and
platform changes that are not safe to push into a shipped patch release.

## Core rule

Treat the released line and the active development line separately.

- Fix released-user bugs on the release branch first
- Then forward-port the fix to `main`
- Do not merge `main` back into `release/v0.1`

This matters especially in OpenHive because `main` can contain unfinished
architecture work that should not leak into a patch release.

## Recommended flow after shipping `v0.1.0`

### 1. Tag the release

```bash
git checkout main
git pull --ff-only
git tag v0.1.0
git push origin main
git push origin v0.1.0
```

### 2. Create the maintenance branch

```bash
git checkout -b release/v0.1
git push origin release/v0.1
```

After this point:

- `main` continues toward `v0.2+`
- `release/v0.1` receives only patch-safe fixes

## Patch release workflow

When a `v0.1` bug is reported:

### 1. Start from the maintenance branch

```bash
git checkout release/v0.1
git pull --ff-only
git checkout -b hotfix/v0.1.1-fix-<short-name>
```

### 2. Make the smallest safe fix

A patch release should prefer:

- regression tests
- bug fixes
- doc corrections
- tiny compatibility fixes

Avoid bundling:

- refactors
- schema churn
- new features
- broad runtime or policy changes

### 3. Merge back into the maintenance branch

```bash
git checkout release/v0.1
git merge --no-ff hotfix/v0.1.1-fix-<short-name>
git push origin release/v0.1
```

### 4. Tag the patch release

```bash
git tag v0.1.1
git push origin v0.1.1
```

## Forward-port to `main`

After the release-branch fix is merged, copy it into `main`.

Prefer `cherry-pick` over merging the whole maintenance branch:

```bash
git checkout main
git pull --ff-only
git cherry-pick -x <fix-commit-sha>
git push origin main
```

Why `cherry-pick -x`:

- it moves only the bug fix
- it avoids pulling release-only decisions into `main`
- it leaves a trace back to the original commit

The `-x` flag records the source commit in the message so later audits are easy.

## Backporting from `main`

Sometimes a bug is discovered and fixed on `main` first.

Only backport that fix to `release/v0.1` if all of the following are true:

- the bug affects shipped `v0.1` users
- the fix does not depend on unreleased architecture
- the fix can land without bringing in risky behavior changes

If those conditions hold, use:

```bash
git checkout release/v0.1
git pull --ff-only
git cherry-pick -x <main-fix-commit-sha>
```

If the `main` fix depends on broader unreleased work, do not force it into the
release branch. Instead, implement a smaller release-safe fix directly on
`release/v0.1`.

## Decision rule for every bug

Ask two questions:

1. Does this affect the shipped release?
2. Can it be fixed safely on the old code path?

Use this matrix:

- **Yes / Yes** — fix `release/v0.1` first, then forward-port to `main`
- **No / n/a** — fix only `main`
- **Yes / No** — create a smaller release-safe fix on `release/v0.1`, keep the broader solution on `main`

## What is allowed on `release/v0.1`

Allowed:

- bug fixes
- regression tests
- documentation corrections
- tiny build or packaging fixes

Not allowed unless there is a release-blocking reason:

- new features
- API contract changes
- broad refactors
- sandbox/runtime architecture work
- container-orchestration or multi-IM expansion work

For OpenHive `v0.1`, this means issues in the active runtime and sandbox tracks
stay on `main` unless they directly block a `v0.1.x` patch.

## PR and issue hygiene

For every patch fix:

- note whether it targets `v0.1.x`, `main`, or both
- link the bug report or issue
- state whether the change still needs a forward-port or backport
- include the regression test when practical

Useful conventions:

- PR title: `hotfix(v0.1): fix dashboard login redirect`
- Branch: `hotfix/v0.1.1-fix-login-redirect`
- Follow-up PR: `forward-port: login redirect fix from release/v0.1`

## Release checklist for patch versions

Before tagging `v0.1.x`:

- relevant regression tests pass
- `cd web && npm test` passes if the fix touches dashboard code
- `cd web && npm run build` passes if the fix touches dashboard code
- docs are updated if operator behavior changed
- the same fix has a tracked plan for `main`

## Anti-patterns to avoid

Avoid these:

- merging `main` into `release/v0.1`
- letting hotfix branches accumulate unrelated cleanup
- delaying the forward-port until the context is forgotten
- backporting a large `main` refactor just to get one small fix

## Minimal example

```bash
# release branch hotfix
git checkout release/v0.1
git pull --ff-only
git checkout -b hotfix/v0.1.2-fix-build-docs

# edit, test, commit
git commit -m "Fix v0.1 docs and dashboard build workflow"

git checkout release/v0.1
git merge --no-ff hotfix/v0.1.2-fix-build-docs
git tag v0.1.2
git push origin release/v0.1
git push origin v0.1.2

# forward-port to main
git checkout main
git pull --ff-only
git cherry-pick -x <hotfix-commit-sha>
git push origin main
```
