# Structural Spec: Governed Post-Run Review Closure

## 1. Summary

- Problem:
  - The `OH-PRR-01` through `OH-PRR-05` backend slices are implemented, but
    the workstream is not yet closed as a PM/operator product flow.
  - Runtime storage, emission, governance translation, and lifecycle helpers
    now exist, but there is no project/API/dashboard path for a human to see,
    review, approve, reject, or monitor the resulting candidates.
  - The procedural-improvement lane is only half closed: runtime governance can
    translate an `installed_skill_patch` candidate, but the default emitter
    never creates one.
  - Lifecycle decay is modeled in code, but no operator-facing queue surface or
    scheduled expiry path currently uses it.
- Desired outcome:
  - Close the post-run review feature as one end-to-end governed experience:
    runtime emits bounded candidates, PM/operator can inspect them in the
    dashboard and API, governed actions are explicit and auditable, and stale
    queues decay without silent accumulation.
  - Preserve the current architectural rules: runtime-managed continuity state
    stays separate from durable project memory, template skills are not mutated
    directly, and durable mutations remain behind reviewed governance flows.
- Primary users/roles affected:
  - PM
  - operator / maintainer
  - Keeper
  - Scout
- Assumptions:
  - The current backend implementation on branch `feat/oh-prr-workstream` is
    the source of truth for completed foundational slices.
  - Existing project governance surfaces under `agent_changes` remain the
    preferred audit/apply lane.
  - Dashboard changes must use `packages/shared/` contracts rather than
    ad hoc types.
- Non-goals:
  - hidden auto-apply of durable-fact or skill-patch candidates
  - prompt-injecting candidate queues into active runs
  - broad business-specific ranking logic in `server/hive/`
  - reopening the already-completed backend foundation work unless a closure
    bug requires it

## 2. Classification

- Goal:
  - Make governed post-run review a complete operator-visible product loop
    rather than a backend-only primitive.
- Initiative:
  - Governed post-run review productization and closure
- Epic(s):
  - API and shared-contract closure
  - dashboard review queue and review actions
  - runtime/governance semantic hardening
  - lifecycle operation and proof closure
- Existing backlog / issue / protocol references:
  - `docs/issue-drafts/governed-post-run-review-candidates.md`
  - `.artifacts/openhive-autonomy-loop.md`

For each major item below, use:

- story for PM/operator-visible value
- enabler for backend and contract support work
- bug for expected-vs-actual closure gaps
- spike only where uncertainty remains high

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/runtime/post_run_review.py`
  - `server/hive/agent/runtime.py`
  - `server/hive/governance/post_run_review.py`
  - `server/hive/governance/change_control.py`
  - `server/hive/db/models.py`
  - `server/hive/db/queries.py`
- Dashboard:
  - `web/src/` review, runs, and audit surfaces
- Shared contracts:
  - `packages/shared/api_types.py`
  - generated OpenAPI / dashboard types
- Kubernetes/deploy:
  - none required for the first closure pass
- Docs/protocol:
  - `docs/runtime-contracts.md`
  - `docs/dashboard-api-contracts.md`
  - this closure spec
- Public surfaces:
  - dashboard UX and contributor-facing runtime docs
- External dependencies / environment:
  - no external provider proof required for the first closure pass

## 4. Scope Breakdown By Epic

### Epic: Post-run review API and contract closure

- Type:
  - story + enabler
- Current status:
  - `partially_done`
- Why it exists:
  - The runtime now persists and updates candidate rows, but no supported API
    or shared dashboard contract exposes them.
- In scope:
  - candidate list/detail endpoints
  - approve/reject endpoints for durable-fact and installed-skill-patch review
  - queue summary endpoint with lifecycle stats
  - shared Pydantic/OpenAPI models and dashboard type regeneration
- Out of scope:
  - bulk-edit admin console redesign
  - public unauthenticated review access
- Dependencies:
  - completed backend slices `OH-PRR-01` through `OH-PRR-05`
- Risks:
  - exposing raw internal payloads without shaping them for UI review
  - leaking filesystem details that should remain backend-only
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - typed candidate storage and lifecycle helpers are implemented
  - governance services for durable-fact and skill-patch review are implemented
- Missing proof still required:
  - API tests and shared-contract sync for real read/review paths

#### Stories

##### Story: PM can inspect post-run review candidates for one project

- As a PM:
  - I want a project-scoped candidate list and detail view
- So that:
  - I can understand what the runtime wants to preserve before approving any
    durable mutation
- Acceptance criteria:
  - project API can list candidates filtered by status, type, run, and stale
    state
  - project API can return one candidate detail with evidence refs and typed
    payload preview
  - queue summary includes pending, stale, expired, and promotion-rate stats
  - shared API types cover all new response shapes
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: PM can explicitly approve or reject a candidate through the API

- As a PM:
  - I want explicit review actions on candidates
- So that:
  - durable memory writes and local-copy proposals stay governed
- Acceptance criteria:
  - durable-fact candidate review endpoint routes through governed promotion
  - installed-skill-patch candidate review endpoint creates or rejects the
    underlying local-copy proposal path
  - review response includes resulting candidate state plus related
    `agent_changes` linkage
  - duplicate or already-reviewed actions fail cleanly with typed responses
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Add post-run review API models to shared contracts

- Purpose:
  - expose typed candidate and queue-summary shapes to dashboard consumers
- Why needed:
  - current shared contracts stop at runs, artifacts, and generic change
    records
- Done when:
  - `packages/shared/api_types.py` contains candidate list/detail/review
    models and generated artifacts are in sync
- Likely files/surfaces:
  - `packages/shared/api_types.py`
  - `packages/shared/dashboard_openapi.json`
  - `server/scripts/generate_dashboard_api_types.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

### Epic: Dashboard review queue and UX closure

- Type:
  - story
- Current status:
  - `open`
- Why it exists:
  - the user story is incomplete until PMs can discover candidates from the
    dashboard, inspect context, and take action without dropping to code or SQL
- In scope:
  - review queue entry point from runs/governance surfaces
  - candidate list, detail, and review action UI
  - visible lifecycle status and stale/expired cues
  - linking back to run detail, artifacts, and related audit rows
- Out of scope:
  - a new standalone governance product area unrelated to current dashboard IA
- Dependencies:
  - post-run review API and shared contracts
- Risks:
  - surfacing raw JSON instead of operator-legible summaries
  - making review feel disconnected from existing runs/audit surfaces
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - run pages and change/audit surfaces already exist and can be linked
- Missing proof still required:
  - frontend implementation, fixture-backed E2E, and UX copy review

#### Stories

##### Story: PM sees candidate review as part of the run/governance journey

- As a PM:
  - I want candidate review to feel like a continuation of run review
- So that:
  - the feature closes the user story instead of becoming a hidden backend lane
- Acceptance criteria:
  - run detail can link to emitted post-run review candidates when present
  - project governance or review page can filter candidates by pending/stale
  - candidate detail shows summary, rationale, evidence refs, typed payload,
    and linked run/trace context
  - review actions show resulting memory/change outcome clearly
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: Operator can tell whether the queue is useful or noisy

- As an operator:
  - I want queue health visibility
- So that:
  - I can monitor whether candidate generation is bounded and worth keeping on
- Acceptance criteria:
  - dashboard summary surface shows pending, stale, expired, promotion rate,
    and type distribution
  - stale or expired candidates are visually distinct from fresh pending items
  - empty-state copy distinguishes “feature inactive” from “no current
    candidates”
- Proof level required:
  - `tested`
- Status:
  - `open`

### Epic: Runtime and governance semantic hardening

- Type:
  - enabler + bug
- Current status:
  - `partially_done`
- Why it exists:
  - the foundational code exists, but there are semantic mismatches that would
    make API/UI closure misleading or incomplete
- In scope:
  - dedicated audit semantics for memory promotion
  - runtime emission path for installed-skill-patch candidates
  - payload shaping to avoid exposing unstable internal-only details
- Out of scope:
  - generic self-editing or template-skill mutation
- Dependencies:
  - none beyond the completed backend foundation
- Risks:
  - overloading `prompt_update` semantics
  - shipping a UI for candidate classes the runtime never actually emits
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - runtime emits `durable_fact` and `continuity_note`
  - governance can translate `installed_skill_patch` if such a candidate exists
- Missing proof still required:
  - source and tests proving semantic parity between emitted classes and
    reviewable classes

#### Bugs

##### Bug: Procedural-improvement lane is not end-to-end

- Expected:
  - post-run review can emit and route procedural local-copy improvements
- Actual:
  - runtime emitter currently only creates `durable_fact` and
    `continuity_note`
- Repro / trigger:
  - inspect `PostRunReviewEmitter._build_requests`
- Likely root cause:
  - `installed_skill_patch` translation was added in governance, but no runtime
    candidate-construction heuristic or hook input was added for it
- Fix direction:
  - add a bounded procedural-improvement heuristic with strict targeting and
    patch-shaping rules, or explicitly mark it as deferred and hide it from the
    first UI pass
- Regression test needed:
  - yes
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Bug: Durable-memory promotion is indistinguishable from generic prompt updates

- Expected:
  - audit and UI can distinguish memory promotion from ordinary prompt edits
- Actual:
  - durable-fact promotion is currently persisted as `prompt_update`
- Repro / trigger:
  - inspect durable-fact governance translation
- Likely root cause:
  - reuse of the existing prompt-update apply lane without a dedicated
    `memory_promotion` semantic type
- Fix direction:
  - add a dedicated change type and review metadata for memory promotion
- Regression test needed:
  - yes
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Add bounded installed-skill-patch emission policy

- Purpose:
  - close the runtime-to-governance loop for procedural improvement
- Why needed:
  - governance support alone is not a complete feature if runtime never emits
    the candidate class
- Done when:
  - runtime can emit a tightly scoped installed-skill patch candidate or the
    candidate class is explicitly hidden from operator surfaces until later
- Likely files/surfaces:
  - `server/hive/runtime/post_run_review.py`
  - `server/hive/agent/runtime.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Introduce dedicated memory-promotion audit semantics

- Purpose:
  - preserve honest audit semantics and clean UI rendering
- Why needed:
  - `prompt_update` is too generic for long-term review UX
- Done when:
  - memory promotion uses a distinct `change_type` or equivalent typed
    discriminator and project/admin APIs serialize it cleanly
- Likely files/surfaces:
  - `server/hive/governance/post_run_review.py`
  - `server/hive/db/models.py`
  - `packages/shared/api_types.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

### Epic: Lifecycle operation and proof closure

- Type:
  - story + enabler
- Current status:
  - `partially_done`
- Why it exists:
  - lifecycle metadata is stored and helper methods exist, but there is no real
    operator workflow or scheduled path using them
- In scope:
  - queue summary exposure
  - scheduled or explicit expiry execution
  - tests for operator-facing stale/expired behavior
- Out of scope:
  - cross-cluster cron orchestration
- Dependencies:
  - API closure
- Risks:
  - claiming queue decay exists operationally when it is still library-only
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - lifecycle fields and helper methods are implemented in the runtime module
- Missing proof still required:
  - real caller wiring plus API/UI proof

#### Stories

##### Story: Stale candidates expire through an explicit operational path

- As an operator:
  - I want stale review candidates to decay without hidden buildup
- So that:
  - continuity state remains bounded over time
- Acceptance criteria:
  - one explicit job, admin action, or scheduler path calls candidate expiry
  - expiry emits bounded audit/runtime events
  - API/UI can distinguish pending, stale, and expired candidates
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Wire queue summary and expiry into a caller path

- Purpose:
  - move lifecycle logic from library-only to operationally used
- Why needed:
  - current queue summary and expiry helpers are not invoked by production code
- Done when:
  - at least one supported API/admin/scheduler path uses the lifecycle service
- Likely files/surfaces:
  - `server/hive/runtime/post_run_review.py`
  - `server/hive/gateway/api/projects.py`
  - optional scheduler/admin surfaces
- Proof level required:
  - `tested`
- Status:
  - `open`

## 5. Validation Plan

### Unit / Contract

- Verify:
  - candidate API serializers, review action routing, dedicated memory-promotion
    semantics, lifecycle stats calculations, and patch-emission policy
- Minimum pass condition:
  - targeted `pytest` and `ruff` pass for touched backend/shared modules
- Required for done:
  - yes

### Integration

- Verify:
  - project API can list/detail/review candidates against real governance
    services and `agent_changes`
- Minimum pass condition:
  - backend API tests cover list/detail/review/expiry flows
- Required for done:
  - yes

### E2E / Operator Workflow

- Verify:
  - PM can enter from a run, inspect a candidate, approve/reject it, and see
    the resulting status/audit update in the dashboard
- Minimum pass condition:
  - fixture-backed dashboard test covers one durable-fact review and one
    rejected or pending skill-patch path
- Required for done:
  - yes

### Smoke / Deployment / Live Proof

- Verify:
  - none required for the first closure pass beyond deterministic repo proof
- Minimum pass condition:
  - n/a
- Required for done:
  - no
- Environment-gated items:
  - if later tied to real operator notification channels, mark as
    `blocked_by_environment` until real channel proof exists

## 6. Definition Of Done

- Source done means:
  - backend, shared contracts, dashboard, and docs all reflect the same
    post-run review story
- Tested done means:
  - targeted backend tests, contract sync, frontend tests/build, and at least
    one fixture-backed dashboard flow pass
- Live proven means:
  - not required for the first closure pass
- Still blocked if:
  - candidates exist only in backend storage without a PM/operator review path
  - installed-skill patch review is presented in UI but never emitted by
    runtime
  - stale/expired semantics exist only as helper functions with no caller

## 7. Recommended Delivery Order

1. Add API + shared-contract closure for candidate list/detail/review/summary.
2. Add dedicated memory-promotion semantics and decide whether
   `installed_skill_patch` is first-class in the first UI pass or explicitly
   deferred.
3. Add dashboard review queue, run links, and PM review actions.
4. Wire lifecycle summary/expiry into a supported operator path.
5. Add fixture-backed dashboard E2E and final doc alignment.

Parallel-safe items:

- shared-contract model work and backend serializer scaffolding
- dashboard visual exploration once API shape is stable

Must stay serial:

- API contract before dashboard implementation
- semantic hardening before UX copy finalization

Do not start until:

- closure direction for `installed_skill_patch` emission vs explicit deferral is
  decided

Protocol / backlog updates required after each completed phase:

- `.artifacts/openhive-autonomy-loop.md` or successor execution ledger if the
  work continues in an autonomous loop

## 8. Ticketization

- Initiative: Governed post-run review productization
  - Epic: Post-run review API and contract closure
    - Story: PM can inspect post-run review candidates for one project
      - Task: add candidate list/detail/query endpoints
      - Task: add queue summary endpoint
      - Task: add shared Pydantic/OpenAPI models
    - Story: PM can explicitly approve or reject a candidate through the API
      - Task: add durable-fact review endpoint
      - Task: add installed-skill-patch review endpoint
  - Epic: Dashboard review queue and UX closure
    - Story: PM sees candidate review as part of the run/governance journey
      - Task: add review queue page or panel
      - Task: add run-to-candidate linking
      - Task: add candidate detail and action UI
    - Story: Operator can tell whether the queue is useful or noisy
      - Task: add lifecycle summary cards and stale/expired states
  - Epic: Runtime and governance semantic hardening
    - Bug: Procedural-improvement lane is not end-to-end
      - Task: emit installed-skill-patch candidates or defer/hide them
    - Bug: Durable-memory promotion is indistinguishable from generic prompt updates
      - Task: add dedicated `memory_promotion` semantics
  - Epic: Lifecycle operation and proof closure
    - Story: Stale candidates expire through an explicit operational path
      - Task: add caller wiring for lifecycle summary/expiry
      - Task: add API/UI status proof

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - candidate payloads may reference internal workspace paths or artifacts; API
    exposure must sanitize or deliberately shape those references
- Secret handling:
  - do not expose raw tool outputs or internal prompts as unbounded candidate
    evidence
- Workspace / filesystem boundaries:
  - installed-skill patch review must remain local-copy-only and must not imply
    direct template mutation
- Provider or network assumptions:
  - none required for first closure
- Places people may overclaim completion:
  - “post-run review is done” while it remains backend-only
  - “queues expire automatically” while expiry is still library-only
  - “procedural improvement is closed-loop” while runtime never emits
    `installed_skill_patch`
- Docs that must change if behavior changes:
  - `docs/runtime-contracts.md`
  - `docs/dashboard-api-contracts.md`
  - `docs/issue-drafts/governed-post-run-review-candidates.md` if follow-up
    slices are spun out into new public issues
