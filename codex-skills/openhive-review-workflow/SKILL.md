---
name: openhive-review-workflow
description: "Review, audit, and check OpenHive changes against the repository's actual harness, architecture boundaries, validation profiles, release hardening plans, and maintainer workflow. Use when Codex needs to: (1) review a PR or diff for bugs, regressions, security, or missing tests, (2) audit whether a feature or workstream matches OpenHive's AI-first harness direction, (3) check repo/doc/CI alignment, or (4) turn review conclusions into concrete follow-up issues, docs, or validation tasks."
---

# OpenHive Review Workflow

Use this skill for repository-grounded review work. Treat the repo as the source
of truth. Do not review OpenHive from generic software advice alone.

## Read Order

Before reviewing or checking anything, read in this order:

1. `AGENTS.md`
2. `LESSONS.md`
3. the nearest scoped `AGENTS.md` for the files under review
4. the smallest set of supporting docs needed for the task

For most OpenHive review tasks, the highest-signal supporting docs are:

- `docs/ARCHITECTURE.md`
- `docs/DEVELOPMENT.md`
- `docs/maintainer-workflow.md`
- `docs/current-status.md`
- `docs/release-acceptance-test-plan.md`
- `docs/credential-isolation-validation-plan.md`
- `docs/sandbox-validation-plan.md`

If the task is a code review, also inspect the changed files and their closest
relevant tests before drawing conclusions.

## Review Modes

Choose one mode before acting.

### 1. `pr-review`

Use for a PR, diff, or local uncommitted changes.

Focus order:

1. correctness and behavioral regressions
2. architecture boundary violations
3. security and trust-boundary regressions
4. missing or weak validation
5. docs or workflow drift

Output findings first. Order by severity. Cite file paths and line references
when possible. Keep summaries brief.

### 2. `harness-check`

Use when the question is whether OpenHive's development and operating model is
properly encoded in docs, CI, validation scripts, and repo structure.

Look for:

- soft rules that should be mechanical checks
- duplicated or stale validation paths
- CI/release/docs drift
- gaps between claimed workflow and executable workflow
- places where agents still depend on prompt memory instead of repo rules

### 3. `release-hardening`

Use for release readiness, trust-boundary validation, and quality gates.

Ground the review in:

- `python3 scripts/validate.py quick`
- `python3 scripts/validate.py quick --profile ci`
- `python3 scripts/validate.py full --profile release`
- `scripts/verify/trust_boundary.py`
- `docs/release-acceptance-test-plan.md`

Separate what is already enforced mechanically from what still depends on human
execution or environment-specific checks.

### 4. `issue-shaping`

Use when turning review conclusions into GitHub issues, follow-up slices, or
workstream recommendations.

Prefer narrow issues with:

- one problem
- why it matters now
- acceptance criteria
- validation evidence or target checks
- explicit boundaries on what is out of scope

### 5. `review-and-follow-through`

Use when the user wants one pass that:

1. reviews a diff, repo state, or workstream
2. extracts the highest-signal findings
3. turns actionable findings into narrow follow-up issues or doc tasks

This is the default escalation path when a review uncovers multiple real gaps
and the user wants execution-ready next steps instead of commentary only.

## OpenHive-Specific Review Heuristics

Always check the repo's core invariants:

- `HiveAgent` remains the only agent runtime.
- `server/hive/` stays scenario-agnostic.
- scoped database access goes through `ScopedDB`.
- gateway flows remain LLM-free except for documented relay paths.
- reusable secrets do not leak into logs, prompts, tests, or committed files.
- agent lifecycle work goes through `AgentPool` abstractions.
- `packages/shared/` changes stay synchronized across server and web.

Also review against the current OpenHive execution direction:

- prefer harness improvements over prompt-only fixes
- prefer one repo-root validation path over fragmented commands
- prefer deterministic CI/release profiles over ad hoc checklists
- prefer explicit trust-boundary proof over architecture intent
- prefer issue-sized hardening slices over broad rewrites
- prefer status docs and issue threads that reflect actual repo state now, not
  historical plans that already moved on

## Change Review Checklist

When reviewing a change, walk this checklist:

1. Confirm the scope matches one clear purpose.
2. Confirm the implementation lives in the right layer.
3. Confirm the change does not bypass OpenHive architecture rules.
4. Confirm error paths stay explicit and typed.
5. Confirm tests cover the real regression or contract.
6. Confirm docs changed if public behavior, validation, or release claims changed.
7. Confirm validation matches the touched area.
8. Confirm security, credential, and sandbox assumptions still hold.

Use `docs/maintainer-workflow.md` for the longer checklist and approval policy.

## Validation Guidance

Choose the smallest validation path that still proves the claim.

- Docs-only or harness-doc updates: run the narrowest affected repo tests when
  they exist.
- Backend changes: prefer repo-root validation or targeted backend pytest.
- Frontend contract changes: include `npx tsc --noEmit` or the matching repo
  validation profile.
- CI/release changes: verify the workflow contract with repo tests and the
  relevant `scripts/validate.py` profile.
- Trust-boundary changes: include `scripts/verify/trust_boundary.py` and the
  most relevant runtime or acceptance tests.

If a check fails because of unrelated local worktree changes, say so explicitly
and avoid blaming the reviewed patch for that failure.

## Follow-Through Workflow

When using `review-and-follow-through`, use this sequence:

1. run the normal review first
2. keep only findings that are real, scoped, and worth tracking
3. group duplicates and split unrelated problems
4. decide the smallest durable outcome for each finding:
   - fix in current patch
   - repo doc update
   - validation hardening follow-up
   - GitHub issue
5. write issue-ready text only for items that still matter after de-duplication

Prefer follow-up issues that are:

- small enough to validate in one PR
- tied to a concrete repo contract or hardening gap
- explicit about why the issue matters now
- grounded in a real validation path

Avoid opening issues for:

- vague style preferences
- one-off nits with no durability value
- concerns already tracked elsewhere unless the new issue is a clearly narrower
  or sharper slice

When the repo already has related issue drafts or status docs, reuse their
terminology and boundaries instead of inventing a parallel taxonomy.

## Issue Drafting Rules

For OpenHive, issue drafts should usually include:

- a concrete title
- current problem
- why it matters now
- narrow scope
- acceptance criteria
- validation evidence or target checks
- non-goals when the area is prone to scope creep

When relevant, also suggest likely labels across:

- area
- type
- priority
- release impact or design state

Use `docs/maintainer-workflow.md`, `docs/current-status.md`, and the issue
draft docs under `docs/issue-drafts/` to keep wording aligned with the current
repo workflow.

## Output Format

### For `pr-review`

Respond with:

- findings first, ordered by severity
- one bullet per finding with path references
- open questions or assumptions
- a short change summary only after findings

If no findings are discovered, say that explicitly and note any residual risks
or testing gaps.

### For `harness-check` or `release-hardening`

Respond with:

- current state
- concrete gaps
- what is already enforced mechanically
- what still depends on humans or future work
- recommended next slices in priority order

### For `issue-shaping`

Produce issue-ready text with:

- title
- problem
- scope
- acceptance criteria
- validation evidence or target checks

### For `review-and-follow-through`

Respond with:

- findings first, ordered by severity
- a short follow-through section that sorts each finding into:
  - fix now
  - doc update
  - validation follow-up
  - issue draft
- issue-ready drafts only for the findings that survive de-duplication

If an existing issue already captures the problem, say whether it should be:

- updated
- narrowed
- superseded
- closed as stale or already covered

### For GitHub comments

When the user wants output they can paste directly into GitHub, prefer one of
these compact formats.

#### PR review summary comment

Use:

- `Summary`
- `Findings`
- `Validation`
- `Follow-ups`

Keep findings short, actionable, and explicit about whether they are blocking.

#### Issue comment / status update

Use:

- `Current state`
- `What changed`
- `What remains`
- `Suggested next step`

Prefer status comments that help maintainers decide whether to close, narrow,
or keep the issue open.

## Prompt Patterns

Use prompts like:

- `Use $openhive-review-workflow to review this diff for bugs, architecture drift, and missing validation.`
- `Use $openhive-review-workflow in harness-check mode to compare our docs, CI, and validation flow and identify the top 3 gaps.`
- `Use $openhive-review-workflow in release-hardening mode to check whether this change improves or weakens release-grade trust-boundary proof.`
- `Use $openhive-review-workflow in issue-shaping mode to turn the findings into small GitHub issues with acceptance criteria.`
- `Use $openhive-review-workflow in review-and-follow-through mode to review this work and turn the surviving findings into narrow follow-up issues or doc tasks.`

## References

Read these only when needed:

- `references/checklists.md` for compact review/check matrices
- `references/prompt-templates.md` for copy-paste prompts
