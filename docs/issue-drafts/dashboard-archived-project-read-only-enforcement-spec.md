# Structural Spec: Archived Project Read-Only Enforcement

## 1. Summary

- Problem:
  - the dashboard now presents archived projects as inspection-only, but the backend still lets archived projects execute project-scoped mutations because `_get_project_for_user()` only checks existence and ownership.
  - as a result, archived projects can still mint Keeper pairing codes, open Local Chat rooms, approve prompt/dev-task/governed review items, mutate channels/scouts/skills, and otherwise behave like active workspaces when hit directly through the API.
- Desired outcome:
  - archived becomes an authoritative backend-enforced lifecycle state: project reads remain available when scope allows, but project mutations reject with a typed lifecycle error until a future restore flow is explicitly approved.
- Status note:
  - truthful active-only Projects behavior is already restored by commit `72aaa7d`.
  - archived project read-only dashboard surfaces are already in place from commit `35ec764`.
  - this follow-up spec covers the remaining backend and contract gaps needed to make those UX promises authoritative.
- Primary users/roles affected:
  - admins inspecting archived or orphaned projects
  - PMs with bookmarked or stale project routes
  - maintainers validating that lifecycle state is enforced at the actual security and runtime boundary
- Assumptions:
  - `archived` means read-only / non-operational, not merely hidden from the active scheduler.
  - PM scope isolation continues to apply before lifecycle rules are considered.
  - read-only inspection routes such as project detail, sessions, runs, usage, audit, prompt/dev-task history views, and settings snapshots remain allowed when data exists.
- Non-goals:
  - implementing project restore.
  - deleting archived runtime files or project rows.
  - redesigning paused semantics.
  - reintroducing archived list filters in Projects.

## 2. Classification

- Goal:
  - make archived project lifecycle state truthful at the backend boundary.
- Initiative:
  - dashboard operator UX hardening.
- Epic(s):
  - Epic A: lifecycle-aware project access helper.
  - Epic B: archived mutation route seal.
  - Epic C: lifecycle error contract and dashboard handling.
- Existing backlog / issue / protocol references:
  - companion backlog draft: `docs/issue-drafts/dashboard-project-lifecycle-visibility-spec.md` in the source working tree.
  - follow-up lifecycle closure draft: `docs/issue-drafts/dashboard-project-lifecycle-closure-follow-up-spec.md`.
  - completed frontend inspection slice logged in `.artifacts/dashboard-admin-ux-hardening-ledger.md` with commit `35ec764`.
  - review findings on archived mutation leakage from the latest dashboard review handoff.

For each major item, classify as one of:

- story
- enabler
- bug
- spike

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/gateway/api/projects.py`
  - project gateway tests under `server/tests/`
  - any helper modules used by project mutation endpoints
- Dashboard:
  - `web/src/app/projects/[id]/**` only where archived mutation failures need explicit operator copy
  - possibly `web/src/lib/api.ts` if typed lifecycle errors need normalized handling
- Shared contracts:
  - `packages/shared/api_types.py` only if lifecycle rejection payloads are made explicit
- Kubernetes/deploy:
  - none expected
- Docs/protocol:
  - `docs/dashboard-api-contracts.md`
  - `.artifacts/dashboard-admin-ux-hardening-ledger.md`
- Public surfaces:
  - none expected
- External dependencies / environment:
  - none

## 4. Scope Breakdown By Epic

### Epic A: Lifecycle-aware project access helper

- Type:
  - enabler epic.
- Current status: `open`
- Why it exists:
  - the current helper `_get_project_for_user()` enforces auth scope but not lifecycle state, so archived mutation guardrails are easy to miss route by route.
- In scope:
  - define one shared helper pattern for project routes that distinguishes read access from mutable access.
  - keep auth and lifecycle failures semantically separate.
  - make route intent obvious in code review.
- Out of scope:
  - adding a general policy engine.
  - cross-project admin bulk operations.
- Dependencies:
  - agreement on archived mutation rejection semantics.
- Risks:
  - accidentally blocking read-only archived inspection routes.
  - mixing lifecycle failure with auth failure and making debugging harder.
- Proof level required: `tested`
- Current truth / evidence already available:
  - `_get_project_for_user()` returns archived projects to all calling routes once ownership/admin access passes.
  - frontend archived views already assume inspection-only behavior.
- Missing proof still required:
  - deterministic tests that reads still pass while mutations fail for archived projects.

#### Enablers

##### Enabler: Split read access from mutable access for project routes

- Purpose:
  - give project APIs one canonical way to say “caller may read this project” versus “caller may mutate this project”.
- Why needed:
  - a single permissive helper currently fans into dozens of routes, making lifecycle leaks likely.
- Done when:
  - project route helpers make mutable intent explicit.
  - archived project mutation attempts raise one typed lifecycle error consistently.
  - archived read routes continue to work for authorized callers.
- Likely files/surfaces:
  - `server/hive/gateway/api/projects.py`
  - project gateway tests
  - `docs/dashboard-api-contracts.md`
- Proof level required: `tested`
- Status: `open`

### Epic B: Archived mutation route seal

- Type:
  - bug epic.
- Current status: `open`
- Why it exists:
  - archived projects still accept writes through direct API calls, which breaks the safety model promised by the dashboard lifecycle UX.
- In scope:
  - reject project-scoped mutations when `Project.status == "archived"`.
  - inventory and cover every project mutation family that currently depends on `_get_project_for_user()`.
  - preserve read-only history access.
- Out of scope:
  - new archive-only maintenance mutations.
  - paused-state restrictions unless explicitly required.
- Dependencies:
  - lifecycle-aware helper from Epic A.
- Risks:
  - partial route coverage leaves hidden escape hatches.
  - overly broad blocking breaks harmless reads or test probes.
- Proof level required: `tested`
- Current truth / evidence already available:
  - mutation families currently route through `_get_project_for_user()` without lifecycle enforcement.
  - known live examples include Keeper pairing code creation and Local Chat room creation.
- Missing proof still required:
  - regression coverage across all mutation families and at least one read route proving archived inspection still works.

#### Bugs

##### Bug: Archived projects still accept project-scoped mutations

- Expected:
  - archived projects reject project mutations until a future restore flow explicitly reactivates them.
- Actual:
  - direct API callers can still mutate archived workspaces.
- Repro / trigger:
  - archive a project, then call project mutation endpoints such as pairing-code creation or Local Chat room creation directly.
- Likely root cause:
  - route handlers rely on `_get_project_for_user()` without a lifecycle gate.
- Fix direction:
  - apply a shared archived-mutation guard to every project mutation family.
- Regression test needed:
  - targeted backend tests covering both “read allowed” and “mutation rejected” paths for archived projects.
- Proof level required: `tested`
- Status: `open`

#### Stories

##### Story: Archived projects are sealed at the backend mutation boundary

- As an operator:
  - I want archived projects to reject writes even if a stale client or bookmarked route still calls the API.
- So that:
  - lifecycle state stays truthful and archived workspaces remain safe to inspect without accidentally reactivating them.
- Acceptance criteria:
  - archived projects reject mutation routes for:
    - governed change review
    - post-run review candidate decisions
    - prompt test approve/reject
    - dev-task create and approval
    - project AI settings updates
    - Keeper pairing code creation
    - Keeper session creation and message posting
    - Local Chat room creation and room message posting
    - channel create/update/delete/test/set-Keeper
    - Scout create/update/delete
    - skill policy updates, install, upgrade, remove, and draft saves
  - archived rejection does not rely on frontend hiding alone.
  - authorized archived reads still work for detail, sessions, runs, usage, prompt/dev-task history inspection, and settings read-only views.
  - rejection semantics are consistent across PM and admin callers.
- Proof level required: `tested`
- Status: `open`

#### Tasks

##### Task: Produce a mutation route inventory with archived expectations

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/gateway/api/projects.py`
  - backend tests
- Depends on:
  - none
- Done when:
  - every project route is classified as read-only or mutable and the archived expectation is explicit in tests.
- Validation owner / lane:
  - backend

##### Task: Add archived rejection tests for representative write families

- Owner type needed: backend
- Files/surfaces likely affected:
  - backend tests mirroring project gateway route groups
- Depends on:
  - route inventory
- Done when:
  - at least one regression test exists for each mutation family and one archived read path stays green.
- Validation owner / lane:
  - backend

### Epic C: Lifecycle error contract and dashboard handling

- Type:
  - story epic.
- Current status: `open`
- Why it exists:
  - once the backend rejects archived mutations, stale clients need explicit feedback instead of generic failure copy.
- In scope:
  - choose the archived mutation status code and error shape.
  - document the contract.
  - surface archived lifecycle errors clearly in the dashboard where stale actions can still race.
- Out of scope:
  - broad toast/notification redesign.
- Dependencies:
  - backend guard behavior from Epic B.
- Risks:
  - generic 500-like handling makes lifecycle failures look like infrastructure bugs.
  - using 403 could blur auth and lifecycle semantics.
- Proof level required: `tested`
- Current truth / evidence already available:
  - frontend already renders archived views and can branch on operator-facing lifecycle copy.
  - no explicit archived lifecycle error contract is documented today.
- Missing proof still required:
  - documented and tested operator-facing failure handling for stale mutation attempts.

#### Spikes

##### Spike: Choose archived mutation rejection semantics

- Unknown:
  - whether archived mutation attempts should return `409 Conflict`, `423 Locked`, or another explicit lifecycle status/detail shape.
- Question to answer:
  - what contract best preserves clear auth semantics while remaining easy for dashboard clients to handle consistently?
- Timebox:
  - 0.5 day.
- Output expected:
  - one chosen status/detail contract documented in `docs/dashboard-api-contracts.md` and referenced by tests.
- Follow-up decision:
  - whether to model this as a typed API error helper in `web/src/lib/api.ts`.
- Exit criteria:
  - maintainers can implement backend guards without route-by-route guesswork.

#### Stories

##### Story: Dashboard operators get explicit archived mutation failures from stale clients

- As a PM or admin:
  - I want stale mutation attempts on archived projects to fail with lifecycle-specific copy.
- So that:
  - I understand that the workspace is archived, not that the platform randomly failed.
- Acceptance criteria:
  - archived mutation failures return one documented status/detail contract.
  - dashboard mutation handlers that can race with stale state surface archived-specific copy where practical.
  - generic “request failed” copy is not the only operator signal for archived lifecycle rejection.
- Proof level required: `tested`
- Status: `open`

## 5. Validation Plan

### Unit / Contract

- Verify:
  - archived project helper behavior distinguishes read versus mutate.
  - every covered mutation family rejects archived projects with the documented lifecycle contract.
  - authorized reads remain available.
- Minimum pass condition:
  - targeted backend pytest coverage passes.
- Required for done: yes

### Integration

- Verify:
  - dashboard archived views continue to load against the guarded backend.
  - stale mutation handlers surface lifecycle-specific errors where implemented.
- Minimum pass condition:
  - relevant web unit tests and backend/frontend type consumers pass.
- Required for done: yes

### E2E / Operator Workflow

- Verify:
  - an archived project can still be opened for inspection, but direct mutation attempts fail.
- Minimum pass condition:
  - fixture-backed UI/API flow or equivalent deterministic integration proof.
- Required for done: no

### Smoke / Deployment / Live Proof

- Verify:
  - a real archived project rejects writes in a live environment without breaking inspection routes.
- Minimum pass condition:
  - operator proof captured only if a safe archived fixture project exists.
- Required for done: no
- Environment-gated items:
  - real archived project lifecycle proof is `blocked_by_environment` unless a non-production archived fixture exists.

## 6. Definition Of Done

- Source done means:
  - archived project mutation guards are implemented and the route inventory is covered.
- Tested done means:
  - targeted backend tests pass and any dashboard stale-error handling tests pass.
- Live proven means:
  - a real archived fixture project was inspected and mutation rejection evidence was captured.
- Still blocked if:
  - archived inspection works only because the frontend hides actions while the backend still accepts direct writes.

## 7. Recommended Delivery Order

1. Decide and document archived mutation rejection semantics.
2. Introduce shared read-versus-mutate project access helpers.
3. Seal high-risk mutation families first: pairing, Local Chat, channels/scouts, AI settings, and skill governance.
4. Seal review and approval families: governed changes, post-run review candidates, prompt tests, and dev-task approval.
5. Add stale-client dashboard error handling only where backend guard failures remain user-visible.

Parallel-safe items:

- backend route inventory and dashboard stale-error copy audit

Must stay serial:

- helper design before broad route migration
- contract documentation before frontend-specific error handling

Do not start until:

- archived lifecycle semantics are confirmed as read-only / non-operational

Protocol / backlog updates required after each completed phase:

- `.artifacts/dashboard-admin-ux-hardening-ledger.md`

## 8. Ticketization

- Initiative: Dashboard operator UX hardening
  - Epic: Archived project read-only enforcement
    - Enabler: Split read access from mutable access for project routes
      - Task: Produce a mutation route inventory with archived expectations
    - Bug: Archived projects still accept project-scoped mutations
    - Story: Archived projects are sealed at the backend mutation boundary
      - Task: Add archived rejection tests for representative write families
    - Story: Dashboard operators get explicit archived mutation failures from stale clients
      - Spike: Choose archived mutation rejection semantics

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - backend authorization remains the actual security/runtime boundary; frontend hidden actions are only UX.
- Secret handling:
  - archived channel/config mutations must not leak or echo secrets while failing.
- Workspace / filesystem boundaries:
  - archived projects may already have missing runtime files; the enforcement layer must fail before routes try to recreate or mutate runtime state accidentally.
- Provider or network assumptions:
  - none for the core guard behavior.
- Places people may overclaim completion:
  - sealing only pairing or Local Chat while leaving channels/scouts/skills/dev-tasks writable.
  - proving frontend copy without backend route coverage.
- Docs that must change if behavior changes:
  - `docs/dashboard-api-contracts.md`
  - lifecycle issue drafts and `.artifacts/dashboard-admin-ux-hardening-ledger.md`
