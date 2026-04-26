# Structural Spec: Extension Hub Capability-Pack UX Alignment For Browser And Live Search

## 1. Summary

- Problem:
  - browser and live search are moving toward an optional built-in capability-pack architecture, but operator-facing wording and extension-hub semantics can still imply either hidden core behavior or over-broad product claims.
- Desired outcome:
  - align API/docs/operator wording so built-in browser and live-search packs are presented consistently, with explicit proof boundaries and no overclaiming.
- Primary users/roles affected:
  - operators using the Extension Hub
  - maintainers writing public and repo-facing docs
  - future Codex sessions resuming built-in capability-pack work
- Assumptions:
  - the runtime/browser/search packaging work may land before all UI wording is polished
  - API-level catalog wording is an acceptable first step if full dashboard UI work is broader than this slice
- Non-goals:
  - redesigning the full dashboard extension UI
  - introducing a new marketplace taxonomy beyond existing plugin/skill_pack/bundle/blueprint types
  - broadening proof claims beyond currently saved evidence

## 2. Classification

- Goal:
  - make the Extension Hub and related docs tell the truth about optional first-class capability packs
- Initiative:
  - optional built-in capability pack architecture for first-class tools
- Epic(s):
  - Epic A: operator-facing terminology and catalog semantics
  - Epic B: proof-boundary wording alignment across docs and prompts
- Existing backlog / issue / protocol references:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `evals/samples/README.md`
  - `docs/prompts/openhive-structural-spec.md`
  - the new browser and live-search packaging specs in `docs/issue-drafts/`

For each major item, classify as one of:

- story
- enabler
- bug
- spike

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - minimal API metadata only if needed
- Dashboard:
  - Extension Hub wording and any helper text or labels if touched
- Shared contracts:
  - possible shared API metadata only if dashboard needs explicit capability-pack markers
- Kubernetes/deploy:
  - none expected
- Docs/protocol:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `evals/samples/README.md`
  - fresh-session prompt companions if useful
- Public surfaces:
  - extension catalog wording, built-in plugin descriptions, and proof claims around browser/search
- External dependencies / environment:
  - none expected

## 4. Scope Breakdown By Epic

### Epic: Operator-facing terminology and catalog semantics

- Type:
  - feature epic
- Current status: `open`
- Why it exists:
  - without explicit wording, operators can misread browser/search as either hidden core features or broader-proof surfaces than the repo actually demonstrates.
- In scope:
  - capability-pack wording in docs and, if needed, catalog/API metadata
  - clear operator-facing distinction between installed/enabled built-in packs and always-on runtime core
  - truth-preserving browser/search descriptions
- Out of scope:
  - full dashboard IA redesign
  - unrelated marketplace taxonomy changes
- Dependencies:
  - browser and live-search packaging IDs and manifests need to be settled enough to reference cleanly
- Risks:
  - docs drifting ahead of runtime semantics
  - wording that implies browser has unrestricted external proof
  - wording that implies live search proof exists without provider-backed evidence
- Proof level required: `tested`
- Current truth / evidence already available:
  - browser has built-in extension packaging and deterministic local proof only
  - live search has first-class runtime proof and provider-backed Tavily proof, but may not yet have equivalent built-in packaging
- Missing proof still required:
  - operator-facing wording and API semantics that reflect those distinctions accurately

#### Stories

##### Story: Show browser and live search as built-in capability packs without overclaiming their proof scope

- As an operator:
- I want:
  - the Extension Hub and adjacent docs to explain what browser and live-search built-ins are, and what they are not
- So that:
  - I do not mistake deterministic local browser proof for unrestricted web browsing, or fixture-backed search tests for provider-backed retrieval
- Acceptance criteria:
  - browser wording states it is a governed built-in capability pack and keeps the deterministic-local proof caveat
  - live-search wording states whether the pack is provider-backed or still only fixture-backed, depending on current runtime truth
  - extension descriptions and docs use consistent built-in capability-pack language
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: Give fresh Codex sessions one clear repo-native handoff package for the three follow-up phases

- As a maintainer launching a fresh Codex session:
- I want:
  - repo-native spec docs that explain the remaining browser/search/UX work in OpenHive terms
- So that:
  - follow-up work resumes from current truth instead of rediscovering the architecture direction
- Acceptance criteria:
  - issue-draft structural specs exist for browser runtime gating, live-search built-in packaging, and extension-hub UX alignment
  - the docs cross-reference each other where needed
  - no spec reopens already-completed proof work
- Proof level required:
  - `source_only`
- Status:
  - `open`

#### Enablers

##### Enabler: Catalog/API metadata review for capability-pack wording

- Purpose:
  - determine whether current extension catalog fields are enough for the desired operator wording
- Why needed:
  - docs-only wording may be insufficient if the dashboard/API cannot distinguish optional built-in capability packs clearly
- Done when:
  - maintainers know whether description text alone is enough or a small metadata field should be added later
- Likely files/surfaces:
  - `server/hive/gateway/api/extensions.py`
  - `docs/MARKETPLACE-API.md`
  - extension API tests
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Proof-boundary wording alignment

- Purpose:
  - synchronize extension, marketplace, and benchmark docs so browser/search truth claims line up
- Why needed:
  - built-in packaging can make capability scope sound broader than the saved proof actually is
- Done when:
  - browser/search wording is consistent across extension and benchmark docs
  - no doc claims more than the saved artifact evidence supports
- Likely files/surfaces:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `evals/samples/README.md`
  - relevant built-in extension READMEs
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Review whether catalog/API fields need a small capability-pack marker

- Owner type needed: backend
- Files/surfaces likely affected:
  - extension API surfaces and tests only if needed
- Depends on:
  - browser/search packaging IDs being stable enough to evaluate
- Done when:
  - maintainers can decide whether this slice stays docs-only or needs small API metadata follow-up
- Validation owner / lane:
  - backend/API tests if code changes are made

##### Task: Update extension/marketplace/benchmark docs for browser and live-search capability-pack truth

- Owner type needed: docs
- Files/surfaces likely affected:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `evals/samples/README.md`
  - built-in extension READMEs
- Depends on:
  - runtime packaging semantics for browser and search being settled enough to describe accurately
- Done when:
  - the operator-facing docs tell one consistent story with explicit proof caveats
- Validation owner / lane:
  - doc review and any API smoke coverage touched

## 5. Validation Plan

### Unit / Contract

- Verify:
  - only needed if API metadata changes are introduced
- Minimum pass condition:
  - targeted API tests pass
- Required for done: no

### Integration

- Verify:
  - extension catalog/API responses still match documented semantics if wording-related metadata changes are made
- Minimum pass condition:
  - extension API test coverage passes
- Required for done: no

### E2E / Operator Workflow

- Verify:
  - operators can infer the correct browser/search activation and proof scope from the Extension Hub and docs
- Minimum pass condition:
  - manual doc/catalog review or lightweight UI/API spot check
- Required for done: no

### Smoke / Deployment / Live Proof

- Verify:
  - no new live proof is required for wording-only alignment
- Minimum pass condition:
  - docs remain consistent with current saved artifacts
- Required for done: no
- Environment-gated items:
  - none expected

## 6. Definition Of Done

- Source done means:
  - docs/specs exist and operator-facing wording is aligned to current runtime truth
- Tested done means:
  - any touched API/test surfaces pass and doc wording is internally consistent
- Live proven means:
  - not required for this epic unless a later UI/API change modifies actual behavior
- Still blocked if:
  - runtime semantics are still unsettled enough that wording would immediately become stale

## 7. Recommended Delivery Order

1. Finalize runtime/browser/search packaging semantics first.
2. Decide whether catalog/API metadata needs a small follow-up.
3. Align Extension Hub and docs wording once semantics are stable.

Parallel-safe items:

- drafting docs after extension IDs and proof boundaries are clear

Must stay serial:

- do not finalize wording before the browser and search packaging decisions are settled

Do not start until:

- browser runtime gating and live-search built-in packaging directions are stable enough to document

Protocol / backlog updates required after each completed phase:

- `.artifacts/codex-run-state.md`
- `.artifacts/codex-verification-log.md`
- `.artifacts/codex-backlog-reconciliation.md`

## 8. Ticketization

- Initiative: Optional built-in capability pack architecture
  - Epic: Operator-facing terminology and catalog semantics
    - Story / Enabler / Bug / Spike: Show browser and live search as built-in capability packs without overclaiming their proof scope
      - Task: Update extension/marketplace/benchmark docs for browser and live-search capability-pack truth
    - Story / Enabler / Bug / Spike: Give fresh Codex sessions one clear repo-native handoff package for the three follow-up phases
      - Task: Review whether catalog/API fields need a small capability-pack marker

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - docs must keep browser/search as governed first-class tools, not skill subprocesses
- Secret handling:
  - wording must not imply provider secrets live in extension manifests or public docs
- Workspace / filesystem boundaries:
  - none expected beyond current runtime workspace contract
- Provider or network assumptions:
  - live-search wording must distinguish provider-backed Tavily proof from fixture-backed deterministic coverage
- Places people may overclaim completion:
  - calling browser unrestricted-web-ready because it appears in Extension Hub
  - calling live search fully extensionized if only docs changed
- Docs that must change if behavior changes:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `evals/samples/README.md`
