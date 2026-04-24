# Structural Spec: Governed Post-Run Review Candidates

Status note:

- The initial governed post-run review foundation and closure work described by
  `OH-PRR-01` through `OH-PRR-05` and
  `docs/issue-drafts/governed-post-run-review-closure-spec.md` is now present
  in the public repo.
- This document remains useful as historical issue-shaping context and as a
  baseline for future expansion beyond the shipped first operator loop.
- It reflects the current public-repo runtime and governance model as of April
  24, 2026.
- It should be read together with `docs/ARCHITECTURE.md`,
  `docs/runtime-contracts.md`, `docs/current-status.md`, and
  `docs/agent-local-skill-materialization-spec.md`.

## 1. Summary

- Problem:
  - OpenHive already has durable memory layers, compaction-time durable fact
    flush, project-local skill draft/evaluate/promote, installed local-copy
    editing, and PM-reviewable governed change application.
  - What it does not yet have is a generic, runtime-native post-run review path
    that turns one completed run into bounded, typed improvement candidates.
  - Current "learning-like" behavior is split across two unrelated lanes:
    compaction-time memory flushing and project-specific evolution plugins.
  - This leaves a gap between "the runtime observed something worth keeping"
    and "the governed system can review and apply a concrete improvement."
- Desired outcome:
  - Add one governed post-run review contract that can generate bounded
    improvement candidates after a completed run without silently mutating
    project-durable state.
  - Keep the runtime scenario-agnostic by emitting generic candidate objects
    rather than business-specific decisions.
  - Route candidate application through existing OpenHive governance surfaces:
    approval, audit, rollback, and typed proposal state.
  - Prefer installed local-copy patch evolution over template mutation when a
    candidate proposes procedural improvement.
- Primary users/roles affected:
  - PM
  - Keeper
  - Scout
  - maintainers working on runtime governance and hook hardening
- Assumptions:
  - OpenHive remains a governed runtime, not an unguided self-evolving agent.
  - `server/hive/` stays business-agnostic.
  - Gateway remains LLM-free except for already documented relay paths.
  - New memory-like surfaces must be classified before they become part of the
    supported contract.
- Non-goals:
  - automatic direct mutation of `MEMORY.md`, `IDENTITY.md`, or promoted skill
    templates after each run
  - a hidden parallel evolution path outside `agent_changes` / approval
    semantics
  - business-specific ranking or policy logic inside generic runtime code
  - broad autonomous skill creation in the first slice

## 2. Why This Matters Now

OpenHive's current public direction already prefers governed continuous
improvement over unbounded autonomy. The repo also lists hook bus and runtime
hardening as an active workstream.

That means there is now a narrow, repo-aligned next step:

- not "make agents self-improving"
- but "make post-run learning candidates explicit, typed, reviewable, and
  auditable"

This fills a real contract gap between:

- runtime context governance
- installed local-copy skill governance
- PM review and apply flows

without weakening current review boundaries.

## 3. Current Gap

### 3.1 What OpenHive already has

- durable memory surfaces and explicit memory classification
- session scratch and persisted session summaries as runtime continuity state
- compaction-time durable fact extraction into `memory/YYYY-MM-DD.md`
- project-local skill draft -> evaluate -> promote
- installed local-copy edit evaluation and PM-reviewable proposal persistence
- signal-driven evolution hooks for project-specific plugins

### 3.2 What is missing

- a generic trigger that runs after a completed agent turn or run, rather than
  only under compaction pressure
- a typed candidate object for "this durable fact is worth review" or "this
  installed local copy likely needs a patch"
- one bounded persistence format for those candidates
- a first-class promotion path from candidate -> approved runtime/project state
- lifecycle metadata that helps operators see whether candidate generation is
  useful or noisy

### 3.3 Why existing lanes are not enough

- compaction-time memory flush is about loss prevention under token pressure,
  not post-run reflection quality
- project-specific evolution plugins are useful, but they are not a generic
  runtime contract and the public repo intentionally ships no built-in business
  evolution plugin
- whole-file installed skill edit proposals are governed, but they are still a
  coarse mutation unit for post-run procedural improvement

## 4. Proposed Contract

### 4.1 One new runtime concept

Add a **post-run review candidate** contract.

This is a bounded, typed record generated after a safe response boundary that
describes one possible durable improvement discovered from the just-finished
run.

### 4.2 Candidate classes in the first slice

- `durable_fact`
  - a stable project fact, preference, constraint, or decision that may be
    worth promoting into project-durable memory
- `installed_skill_patch`
  - a minimal patch candidate against one installed agent-local skill copy
- `continuity_note`
  - a lower-trust continuity hint that should remain runtime-managed unless
    later promoted explicitly

The first slice should avoid direct runtime support for generic template-skill
creation. That is a broader governance step and should not be bundled into the
initial hook contract.

### 4.3 Ownership and classification

Post-run review candidates are **runtime-managed continuity state**, not
project-durable memory by default.

That means:

- they must not silently enter prompt-protected durable memory surfaces
- they must not silently mutate installed skills
- they may be observed, reviewed, promoted, rejected, or expire

### 4.4 Trigger point

The runtime should generate candidates only after a safe response boundary,
such as:

- after a completed assistant response
- after a run reaches a stable terminal turn boundary
- optionally after a tool-heavy run completes successfully

It should not run:

- during every token streaming step
- recursively from review-generated follow-up work
- before the user-visible response path is settled

### 4.5 Candidate shape

Each candidate should carry bounded typed metadata such as:

- `candidate_id`
- `project_id`
- `agent_id`
- `run_id`
- `trace_id`
- `candidate_type`
- `summary`
- `rationale`
- `evidence_refs`
- `target_surface`
- `confidence`
- `source_message_count`
- `source_tool_result_count`
- `status`

For `installed_skill_patch`, also include:

- `target_agent_id`
- `skill_name`
- `local_path`
- `patch_preview` or equivalent typed diff payload

For `durable_fact`, also include:

- `suggested_destination`
- `fact_category`
- `promotion_risk`

## 5. Architecture Fit

### 5.1 Runtime layer

The runtime owns:

- deciding whether post-run review runs
- building a bounded review input
- persisting typed candidate records
- exposing observability

The runtime does **not** own:

- business-specific prioritization logic
- silent durable promotion
- bypassing PM review for procedural changes

### 5.2 Governance layer

The governance layer owns:

- approval and rejection state
- application of procedural candidates to installed local copies
- audit metadata
- rollback-friendly apply semantics

### 5.3 Memory contract fit

This proposal should preserve the current memory contract boundary:

- project files remain explicit durable surfaces
- runtime continuity state remains separate
- candidate generation must not turn session scratch into durable project
  memory by accident

### 5.4 Skill governance fit

Procedural post-run improvements should target the **installed local copy**
lane first, not promoted templates.

This stays aligned with current local-copy governance:

- runtime execution already prefers the agent-local materialized copy
- PM already has a governed review/apply path for installed local-copy edits

## 6. Proposed Storage And Review Path

### 6.1 Persistence

Use one bounded storage lane that keeps candidate state reviewable without
creating a new prompt-injected file contract.

Preferred shape:

- candidate summary row in the database
- optional detailed artifact payload through the existing bounded artifact or
  runtime metadata lane

Avoid introducing a new always-loaded Markdown file surface in the first slice.

### 6.2 Promotion rules

- `durable_fact`
  - reviewed and promoted into `MEMORY.md` or a dated durable log lane through
    an explicit governed action
- `installed_skill_patch`
  - translated into the existing installed local-copy governed proposal/apply
    flow
- `continuity_note`
  - stays runtime-managed unless later promoted by an explicit operator action

### 6.3 Failure mode

If candidate generation fails:

- the user-visible response still succeeds
- the failure is observable in bounded runtime events
- no partial durable mutation occurs

## 7. Phased Follow-Up Slices

### OH-PRR-01 - Add typed post-run review candidate models and storage

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:runtime`
  - `area:governance`
  - `type:data-model`
  - `P1`

Problem:

- the runtime has no generic typed object for post-run improvement candidates
- this forces memory-like learning behavior into ad hoc paths

Scope:

- define typed candidate models and statuses
- persist bounded summary metadata plus detailed payload references
- classify candidates as runtime-managed continuity state

Acceptance criteria:

- one run can persist a typed candidate without mutating project-durable files
- candidate rows expose stable identifiers and status values
- no new prompt-injected file surface is required

Validation targets:

- backend model tests
- API or service tests for create/read/list flows

### OH-PRR-02 - Add one post-run review hook that emits bounded candidates

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:runtime`
  - `area:hooks`
  - `type:feature`
  - `P1`

Problem:

- current runtime review-like behavior is tied to compaction pressure or
  project-specific signal plugins

Scope:

- add one safe post-run trigger
- build a bounded review input from the finished run
- emit `durable_fact` and `continuity_note` candidates first

Acceptance criteria:

- candidate generation runs only after a safe response boundary
- candidate generation failures do not fail the user response path
- observability shows whether review ran and what candidate types were emitted

Validation targets:

- runtime hook tests
- bounded event / metadata tests

### OH-PRR-03 - Add governed promotion for durable fact candidates

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:memory`
  - `area:governance`
  - `type:feature`
  - `P1`

Problem:

- there is no explicit governed bridge from a review candidate into durable
  project memory

Scope:

- add approve / reject semantics for `durable_fact` candidates
- support explicit promotion into the right durable memory destination
- keep audit metadata and bounded diff/preview visibility

Acceptance criteria:

- approved candidates can be promoted through an auditable path
- rejected candidates leave project-durable memory unchanged
- promotion preserves the current memory contract classification

Validation targets:

- governance service tests
- memory contract regression tests

### OH-PRR-04 - Add patch-based installed local-copy proposals from post-run review

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:extensions`
  - `area:governance`
  - `type:feature`
  - `P1`

Problem:

- current installed local-copy proposal tooling is governed, but coarse; it
  still expects full replacement content rather than a review-derived minimal
  patch

Scope:

- add a patch-oriented candidate payload for installed local-copy edits
- translate approved candidates into the existing proposal/apply path
- keep security scan and local-copy targeting semantics

Acceptance criteria:

- a post-run candidate can target one installed local copy
- the resulting proposal remains PM-reviewable and auditable
- no template lane is mutated directly

Validation targets:

- installed local-copy governance tests
- skill evolution regression coverage

### OH-PRR-05 - Add review-candidate lifecycle metadata and decay

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:runtime`
  - `type:hardening`
  - `P2`

Problem:

- candidate generation without lifecycle metadata risks becoming accumulation
  instead of governed improvement

Scope:

- add metadata such as `last_reviewed_at`, `review_count`, `promotion_rate`,
  and expiration/decay semantics
- expose enough visibility to identify noisy candidates or stale queues

Acceptance criteria:

- stale candidates are visible and can expire cleanly
- operators can distinguish useful candidate types from noisy ones
- review queues remain bounded over time

Validation targets:

- queue lifecycle tests
- dashboard/API status coverage when surfaced later

## 8. Observability Requirements

The first implementation should emit bounded signals for:

- whether post-run review executed
- why it ran or skipped
- how many candidates were emitted
- candidate types emitted
- whether promotion/apply later succeeded or failed

This keeps the feature aligned with the runtime-contract requirement that new
governance behavior be visible rather than magical.

## 9. Risks And Guardrails

### Risks

- noisy candidate generation that creates operator fatigue
- accidental leakage of session-local material into durable project memory
- hidden prompt-surface growth through unofficial file additions
- procedural candidates that overfit one run and degrade a local skill copy

### Guardrails

- candidates are continuity state first, not durable memory first
- no direct auto-apply for procedural changes
- no template mutation from the initial post-run lane
- bounded payloads and typed identifiers only
- failure must be fail-open for the user response path and fail-closed for
  durable mutation

## 10. Recommended Order

Implement in this order:

1. OH-PRR-01
2. OH-PRR-02
3. OH-PRR-03
4. OH-PRR-04
5. OH-PRR-05

This order adds the runtime contract first, then review generation, then
governed promotion, and only later patch-level procedural evolution and queue
lifecycle hardening.
