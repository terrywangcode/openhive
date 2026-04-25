# Closure Spec: Governed Post-Run Review

Status note:

- This document closes the remaining public-repo product gaps after the backend
  foundation landed in `OH-PRR-01` through `OH-PRR-05`.
- The closure slices in this document are now implemented on the active public
  development line; keep it as the canonical closure summary for the shipped
  first operator-facing post-run review flow.
- It should be read together with
  `docs/issue-drafts/governed-post-run-review-candidates.md`,
  `docs/runtime-contracts.md`, and `docs/current-status.md`.
- The scope here is closure work: typed API exposure, honest governance
  semantics, dashboard usability, lifecycle wiring, and contributor-facing
  contract truth.

## 1. Current foundation already present

The current branch already contains the backend foundation for governed
post-run review:

- typed candidate models and runtime continuity storage
- safe post-run emission for `durable_fact` and `continuity_note`
- governed durable-fact promotion bridge
- governed installed local-copy patch proposal bridge
- queue lifecycle summary and expiration helpers

This closure spec must reuse that foundation and avoid reimplementing it unless
concrete regressions are found.

## 2. Remaining closure gap

The feature is still incomplete from a real operator and contributor
perspective because:

- candidates are not yet exposed through a typed dashboard API and shared
  contract
- durable-fact promotion still needs more honest public semantics than the
  generic proposal wording currently implies
- installed-skill patch support is not yet surfaced honestly through the API
  and UI
- the dashboard cannot review, inspect, or act on candidates end to end
- lifecycle queue summary and expiry helpers do not yet have a real caller path
- docs and runtime-contract wording do not yet describe the lived behavior
  precisely enough

## 3. Closure slices

Proceed in dependency order unless a concrete dependency forces otherwise.

### PRR-C1 - Typed API and shared contract closure

Goal:

- expose post-run review candidates through project-scoped typed API routes and
  shared contracts
- include detail payloads, lifecycle metadata, queue summary, and typed review
  request/response models needed by the dashboard

Acceptance:

- PM/admin can list project candidates through one typed API
- PM/admin can inspect one candidate through one typed API
- the shared Python and TypeScript contracts stay in sync
- the web API client can consume the new routes without local shape redefinition

### PRR-C2 - Semantic hardening and runtime honesty

Goal:

- make durable-fact promotion semantics explicit as governed memory promotion,
  not a vague generic prompt update
- keep installed local-copy patch review semantics honest and bounded
- ensure candidate metadata, audit vocabulary, and review outcomes describe the
  real behavior operators are approving

Acceptance:

- durable-fact review metadata uses explicit memory-promotion language and
  target destination semantics
- installed-skill patch candidates never imply direct template mutation
- review outcomes and audit metadata are explicit enough for operator trust

### PRR-C3 - Dashboard queue, detail, and review actions

Goal:

- add a usable project review queue for post-run review candidates
- support empty, pending, approved, rejected, applied, failed, expired, and
  unavailable states
- expose review details, evidence, and review actions in a coherent operator
  flow

Acceptance:

- a PM/admin can find pending candidates from the dashboard
- one candidate detail view shows summary, rationale, evidence, lifecycle
  fields, and target surface
- review actions work for the supported candidate types and surface the result
- the UI copy stays honest about what happens next

### PRR-C4 - Lifecycle caller wiring

Goal:

- wire queue summary and expiration helpers into at least one real caller path
  that the product uses

Acceptance:

- queue summary is produced from a real server path
- stale or expired candidates can be reflected without ad hoc manual scripts
- the caller path stays bounded and observable

### PRR-C5 - Docs and runtime-contract closure

Goal:

- update docs so contributor-facing and operator-facing claims match the shipped
  behavior

Acceptance:

- runtime-contract docs describe candidate exposure, governance semantics, and
  lifecycle truthfully
- current-status or related docs no longer imply the feature stops at backend
  storage
- the closure spec and supporting docs reflect the shipped operator story

## 4. Recommended execution order

1. `PRR-C1`
2. `PRR-C2`
3. `PRR-C3`
4. `PRR-C4`
5. `PRR-C5`

## 5. Guardrails

- reuse the existing backend foundation instead of replacing it
- keep `server/hive/` scenario-agnostic
- route durable mutation through governed review/apply semantics
- prefer minimal patch or append semantics over whole-file blind replacement
- fail open for user response paths and fail closed for durable mutation
- do not add new always-loaded prompt-injected file surfaces for this closure
