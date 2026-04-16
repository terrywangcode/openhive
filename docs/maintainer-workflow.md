# OpenHive Maintainer Workflow

This document defines the default maintainer workflow for OpenHive after the
project is public.

The goals are:

- keep contribution intake predictable for outside contributors
- keep review quality high without turning every PR into a long design debate
- preserve OpenHive's architecture boundaries while the platform is still in
  `0.x`
- keep collaboration async-first so contributors across time zones can
  participate

Use this guide together with:

- [`AGENTS.md`](../AGENTS.md) for repo-wide rules and architecture constraints
- [`CONTRIBUTING.md`](../CONTRIBUTING.md) for the public contributor entry point
- [`docs/contribution-workflow.md`](contribution-workflow.md) for branch and PR
  conventions
- [`docs/triage-labels.md`](triage-labels.md) for the public label taxonomy
- [`docs/kubernetes-scope-guardrail.md`](kubernetes-scope-guardrail.md) for
  `area:k8s` scope checks and stop rules
- [`docs/release-workflow.md`](release-workflow.md) for shipped-version fixes
- [`docs/prompts/openhive-review-workflow.md`](prompts/openhive-review-workflow.md)
  for repeatable repo-grounded check/review prompts

## Maintainer roles

Use a small-core model.

- **Maintainers** own triage, review, merge, release decisions, and architecture
  enforcement.
- **Contributors** propose changes through issues and pull requests.
- **Subject reviewers** may review a specific area such as `server/`, `web/`,
  or `packages/shared/` even if they do not merge regularly.

Recommended operating assumption for the first public phase:

- 2-4 active maintainers
- one maintainer on triage rotation each week
- one core maintainer approval required for architecture-sensitive changes

## Communication model

OpenHive should be managed as an async-first project.

- Use GitHub Issues for bugs, tasks, and concrete feature requests.
- Use GitHub Discussions for Q&A, design exploration, and community support.
- Use PR comments for review decisions and change requests.
- If chat is used later, treat it as a convenience channel, not the source of
  truth.

All decisions that affect code, product behavior, or roadmap must be written
back to GitHub so contributors in other time zones can follow the context.

## What can be merged directly vs discussed first

Contributors may usually open a PR directly for:

- typo and wording fixes
- documentation improvements
- test-only fixes
- small bug fixes with clear scope
- narrow CI or tooling fixes

Contributors should open an issue or discussion first for:

- new features
- API contract changes
- changes under `packages/shared/`
- architecture refactors
- sandbox, scope, auth, or gateway behavior changes
- anything that changes the public roadmap or release expectations

## Weekly maintainer rhythm

Recommended lightweight cadence:

- check new issues and PRs once per business day
- do a deeper triage sweep 2-3 times per week
- keep a weekly pass over roadmap and milestone alignment
- close or re-scope stale items when the current direction has moved on

Suggested response targets:

- first maintainer response to new issue or PR: within 2 business days
- first full review on ready PRs: within 3 business days
- explicit merge / revise / reject decision after review rounds: within 5
  business days

These are operating targets, not guarantees, but publishing them sets healthy
expectations for global contributors.

## Issue intake and triage SOP

When a new issue arrives:

1. Confirm the report is understandable and reproducible enough to act on.
2. Apply labels for area, type, and priority.
3. Decide whether it belongs on `main`, a release branch, or the backlog only.
4. Link the relevant roadmap or backlog item when one already exists.
5. Decide whether an outside contributor can safely pick it up.

Recommended labels for public operation:

- area: `area:dashboard`, `area:channels`, `area:extensions`,
  `area:workspace`, `area:sandbox`, `area:policy`, `area:audit`, `area:k8s`
- type: `type:bug`, `type:feature`, `type:docs`, `type:test`, `type:hardening`
- priority: `P0`, `P1`, `P2`
- contribution state: `good first issue`, `help wanted`, `needs design`,
  `needs reproduction`, `blocked`, `release-impact`

Use these triage rules:

- **`good first issue`**: isolated, low-risk, no architecture decision needed
- **`help wanted`**: contributor-friendly but may need some repo context
- **`needs design`**: do not let implementation start before agreement
- **`release-impact`**: affects shipped users or preview release quality

For `area:k8s` issues:

- require the Kubernetes scope check from
  [`docs/kubernetes-scope-guardrail.md`](kubernetes-scope-guardrail.md)
- confirm the issue improves at least one current focus outcome before adding
  it to an active milestone
- keep `area:k8s` paired with a concrete type and priority label

## Kubernetes milestone review

When a milestone contains `area:k8s` issues, run a lightweight anti-drift
review during the normal roadmap and milestone pass.

Review prompts:

- Which active `area:k8s` issues improve official templates, dogfooding,
  trust/governance, first-run credibility, or design-partner adoption?
- Are any K8s issues mostly packaging or polish while runtime-critical gaps are
  still open?
- Is any K8s-specific behavior leaking into core runtime layers?
- Has the local preview or dogfooding path become worse because of K8s work?
- Are we still describing OpenHive primarily as a governed control plane rather
  than cloud orchestration?

Stop and re-scope before continuing the milestone if either of these is true:

- no active `area:k8s` issue makes a real template or adoption workflow easier
- current K8s work is making the local preview path worse

## Pull request intake SOP

When a PR arrives:

1. Check whether the branch target is correct.
2. Check whether the PR title follows `<type>: <summary>`.
3. Check whether the PR description explains what changed, why, and how it was
   validated.
4. Check whether the scope is limited to one clear purpose.
5. Let CI finish before spending deep review time unless the direction is
   clearly wrong.

If a PR is too large or mixes unrelated changes:

- ask for a split before detailed review
- review the highest-risk part first
- avoid giving line-by-line feedback on code that should really be separated

Recommended default:

- encourage PRs under roughly 300 changed lines when practical
- ask contributors to separate refactors from bug fixes
- ask contributors to split server, web, and shared-contract changes when they
  are not tightly coupled

## Repeatable AI Review Workflow

When using Codex or another coding agent for repo-grounded review, prefer the
OpenHive review workflow instead of a generic "review this PR" prompt.

Primary entrypoints:

- `codex-skills/openhive-review-workflow/SKILL.md`
- `docs/prompts/openhive-review-workflow.md`

Recommended uses:

- `pr-review` for bug, regression, architecture, and validation review
- `harness-check` for docs/CI/validation alignment checks
- `release-hardening` for release and trust-boundary review
- `issue-shaping` or `review-and-follow-through` to turn findings into durable
  follow-up issues without creating duplicates

## Review checklist

Use this checklist for every non-trivial PR.

### 1. Scope and intent

- Is the change solving one clear problem?
- Does the PR description match the actual diff?
- Is there any hidden refactor, rename churn, or unrelated cleanup?
- Does the branch target match the intended release line?

### 2. Architecture boundaries

Verify the invariants from [`AGENTS.md`](../AGENTS.md) and
[`docs/ARCHITECTURE.md`](ARCHITECTURE.md):

- `HiveAgent` remains the only runtime
- scoped data access still goes through `ScopedDB`
- `server/hive/` remains scenario-agnostic
- gateway flows stay LLM-free except for the documented relay path
- real secrets are not exposed in logs, prompts, tests, or committed files
- agent lifecycle work still goes through the `AgentPool` abstraction
- shared contract changes keep backend and frontend in sync

### 3. Correctness and regressions

- Does the implementation handle the reported case?
- Is there a regression test when practical?
- Are error paths explicit and typed rather than silent?
- Are scope isolation, auth boundaries, and channel routing still correct?
- Does the change accidentally alter preview-era user behavior outside its
  stated scope?

### 4. Types, models, and boundaries

- Are external boundaries still using typed Pydantic v2 models?
- Did the author avoid `Any`, loose payloads, and ad hoc dict contracts?
- Are Pydantic models treated immutably with `model_copy(update=...)` where
  needed?
- If `packages/shared/` changed, were corresponding server and web updates made
  in the same PR?

### 5. Tests and validation

- Did CI pass?
- Were the right local checks run for the touched area?
- If backend code changed, was `make test` or the equivalent backend pytest path
  covered?
- If frontend code changed, were `npm test` and `npm run build` covered?
- If release behavior changed, were docs updated?

### 6. Operability and security

- Does the change affect migrations, deployment steps, or environment setup?
- Are logs useful without leaking secrets or private data?
- Does it expand capability surface, sandbox permissions, or extension trust
  assumptions?
- Does it create a new maintenance burden that should be documented now?

## Fast review rules

To keep review throughput healthy, use these rules:

- review for risk first, style second
- mark comments clearly as blocking or non-blocking
- prefer a short summary comment when the main issue is scope
- ask for one follow-up diff, not a stream of tiny patch rounds
- if a PR is directionally wrong, stop early and redirect instead of line-editing
  the whole patch

Suggested review language:

- **Blocking**: architecture violation, missing regression coverage for a bug
  fix, unsafe release impact, contract mismatch, scope bleed
- **Non-blocking**: naming, local simplification, comment wording, optional
  cleanup

## Merge policy

A PR is ready to merge when all of the following are true:

- CI is green or the remaining failure is understood and unrelated
- blocking review comments are resolved
- the change fits the agreed scope
- required docs are updated
- release handling is explicit when relevant

Recommended approval policy:

- docs-only or typo-only: one maintainer approval
- normal bug fix or feature: one maintainer approval plus green CI
- `packages/shared/`, auth, scope, gateway, sandbox, or architecture-sensitive
  change: one core maintainer approval, with a second reviewer when practical

## Post-merge follow-through

After merge, the maintainer who merges should confirm:

- whether the change needs release backport or forward-port handling
- whether release notes or preview notes need an update
- whether the original issue should be closed automatically or manually
- whether a new follow-up issue is needed for deferred work

If a bug fix lands on a release branch, follow
[`docs/release-workflow.md`](release-workflow.md) and use `git cherry-pick -x`
for forward-porting.

## Working with overseas contributors

Assume contributors are distributed across time zones.

- Write repo-facing guidance in English only.
- Keep decisions in GitHub threads, not private chat.
- Avoid relying on synchronous meetings for routine contribution flow.
- Be explicit about expected response times and what is blocking a PR.
- When rejecting an approach, explain the boundary, not just the conclusion.

Good async behavior from maintainers matters more than real-time availability.

## GitHub Discussions vs Discord

For the first public phase, GitHub should remain the primary collaboration
surface.

Recommended order:

1. Issues for actionable work
2. Discussions for Q&A and design talk
3. Optional Discord only after community volume justifies it

If Discord is introduced later:

- keep it for community chat, office hours, and lightweight support
- do not treat Discord as the system of record
- copy any design or policy conclusion back into GitHub

OpenHive should not require Discord in order to contribute successfully.

## Recommended repository settings before wider public launch

These settings are outside the codebase, but they make the workflow above much
easier to maintain:

- branch protection on `main`
- required CI checks before merge
- at least one approving review before merge
- `CODEOWNERS` for `server/`, `web/`, `packages/shared/`, and `docs/`
- GitHub Discussions enabled
- a small public label set aligned with this document

## Maintainer quick checklist

Use this condensed list during daily review:

- triage new issues and PRs
- run the K8s anti-drift review on active `area:k8s` milestone items
- confirm branch target, title, description, and validation
- wait for CI, then review scope before details
- enforce architecture invariants and shared-contract discipline
- require regression coverage for bug fixes when practical
- merge only after blocking comments are resolved
- record release handling and follow-up work
