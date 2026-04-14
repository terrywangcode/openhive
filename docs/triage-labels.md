# OpenHive Triage Labels

This document defines the recommended public label set for OpenHive.

The goals are:

- keep issue triage fast and predictable
- make contributor-friendly work easy to find
- keep roadmap, release, and review signals legible
- avoid an oversized label set during the first public phase

Use this guide together with:

- [`docs/maintainer-workflow.md`](maintainer-workflow.md)
- [`docs/ISSUE-DRAFTS.md`](ISSUE-DRAFTS.md)
- [`docs/kubernetes-scope-guardrail.md`](kubernetes-scope-guardrail.md) for
  `area:k8s` triage and review rules
- [`.github/ISSUE_TEMPLATE/bug_report.md`](../.github/ISSUE_TEMPLATE/bug_report.md)
- [`.github/ISSUE_TEMPLATE/feature_request.md`](../.github/ISSUE_TEMPLATE/feature_request.md)

## Labeling rules

Use labels sparingly.

Recommended default for a normal issue:

- 1 `type:` label
- 1 `P` priority label
- 1-2 `area:` labels
- 0-2 workflow labels only when they add real coordination value

For pull requests, use labels only when they clarify routing, release handling,
or contributor state.

## Area labels

Area labels describe the subsystem or product surface involved.

- `area:dashboard` - Next.js dashboard UI and related UX
- `area:channels` - provider-neutral channel model and messaging integrations
- `area:extensions` - plugins, skill packs, bundles, blueprints, and extension
  loading
- `area:workspace` - governed workspace tasks, commands, and artifacts
- `area:sandbox` - execution isolation, profiles, and runtime boundaries
- `area:policy` - permissions, governance, approvals, and policy mapping
- `area:audit` - lineage, review history, audit trail, and traceability
- `area:capabilities` - capability registry, capability metadata, and tool
  capability mapping
- `area:identity` - users, auth, workspace identity, and trust model surfaces
- `area:marketplace-local` - local extension install, sync, and operator-facing
  marketplace flows
- `area:marketplace-community` - separate community marketplace contract and
  publication flow
- `area:docs` - docs-only work, onboarding docs, release notes, and operator
  guides
- `area:tooling` - CI, repo automation, linting, code generation, and dev
  workflow tooling
- `area:k8s` - Kubernetes deployment, runtime backends, install packaging, and
  operator-facing cluster readiness

## Type labels

Type labels describe the kind of work.

- `type:bug` - incorrect behavior, regression, or broken expected flow
- `type:feature` - new end-user, operator, or platform capability
- `type:docs` - documentation-only change or documentation gap
- `type:test` - test-only change or missing test coverage
- `type:api` - API contract, endpoint, or request/response shape work
- `type:data-model` - schema, model, migration, or contract-structure work
- `type:ui` - UI-focused behavior or presentation work
- `type:hardening` - reliability, safety, operability, or security hardening
- `type:epic` - umbrella planning issue that coordinates multiple child tasks

## Priority labels

Use exactly one priority label on active issues.

- `P0` - release-blocking, security-sensitive, or system-critical
- `P1` - important near-term work for the active milestone
- `P2` - useful but not urgent; can stay in the backlog

## Contributor workflow labels

Use these to guide outside contributors.

- `good first issue` - isolated, low-risk, and suitable for a first external PR
- `help wanted` - maintainers welcome outside contribution, but some repo
  context is still needed
- `needs design` - do not start implementation until maintainers agree on the
  approach
- `needs reproduction` - maintainer needs a clearer repro before work starts
- `blocked` - waiting on another issue, design decision, or external condition

## Release and maintenance labels

Use these when shipped or preview users are affected.

- `release-impact` - affects released or preview users, not just `main`
- `needs-forward-port` - release-branch fix still needs to be cherry-picked to
  `main`
- `needs-backport` - `main` fix should also land on the active release branch

## Examples

Typical bug on the active development line:

- `type:bug`
- `P1`
- `area:dashboard`

Contributor-friendly docs issue:

- `type:docs`
- `P2`
- `area:docs`
- `good first issue`

Architecture-sensitive runtime task:

- `type:feature`
- `P0`
- `area:workspace`
- `area:sandbox`
- `needs design`

Shipped preview hotfix:

- `type:bug`
- `P0`
- `area:channels`
- `release-impact`
- `needs-forward-port`

Kubernetes productization task:

- `type:feature`
- `P0`
- `area:k8s`
- one product surface label when useful, such as `area:dashboard` or
  `area:extensions`
- `needs design` until the scope check in
  [`docs/kubernetes-scope-guardrail.md`](kubernetes-scope-guardrail.md) is
  answered

## First public label set

If maintainers want the smallest useful initial set, start with:

- areas:
  - `area:dashboard`
  - `area:channels`
  - `area:extensions`
  - `area:workspace`
  - `area:sandbox`
  - `area:policy`
  - `area:audit`
  - `area:docs`
  - `area:tooling`
  - `area:k8s`
- types:
  - `type:bug`
  - `type:feature`
  - `type:docs`
  - `type:test`
  - `type:hardening`
- priorities:
  - `P0`
  - `P1`
  - `P2`
- workflow:
  - `good first issue`
  - `help wanted`
  - `needs design`
  - `release-impact`

Add the broader label set only when triage volume justifies it.
