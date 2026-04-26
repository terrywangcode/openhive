# Structural Spec: Browser Built-In Extension Runtime Gating

## 1. Summary

- Problem:
  - OpenHive now models the governed browser capability as a first-party built-in extension (`plugin.governed.browser`), but the runtime still exposes the browser tool family by default.
  - That means the extension catalog, capability bundle, and discovery semantics are stronger than the actual runtime gating semantics.
- Desired outcome:
  - make browser exposure truly extension-gated at runtime while preserving the first-class tool contract, stable capability IDs, and truthful benchmark boundaries.
- Primary users/roles affected:
  - backend/runtime maintainers
  - extension and marketplace maintainers
  - operators enabling built-in capability packs for Keeper projects
- Assumptions:
  - the browser tool family remains first-class and scenario-agnostic
  - the current deterministic local browser proof remains the only claimed browser proof boundary
  - the built-in extension catalog remains the operator-facing control surface for optional browser activation
- Non-goals:
  - redesigning the browser tool contract
  - adding new browser actions or broadening browser proof to unrestricted external browsing
  - moving browser into a skill subprocess or business-specific plugin path

## 2. Classification

- Goal:
  - align runtime exposure with the new built-in browser extension packaging model
- Initiative:
  - optional built-in capability pack architecture for first-class tools
- Epic(s):
  - Epic A: extension-gated browser exposure
  - Epic B: runtime and policy truth alignment for browser capability state
- Existing backlog / issue / protocol references:
  - `docs/issue-drafts/browser-execution-model-spike.md`
  - `docs/issue-drafts/browser-tool-mvp-implementation-spec.md`
  - `docs/issue-drafts/browser-tool-mvp-implementation-checklist.md`
  - `docs/issue-drafts/browser-tool-mvp-file-plan.md`
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - commit `d544dc5` (`feat(browser): model governed browser as builtin extension`)

For each major item, classify as one of:

- story
- enabler
- bug
- spike

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/agent/tools/`
  - browser capability and policy wiring
  - extension-state-aware tool exposure logic
- Dashboard:
  - none required for the first runtime-gating slice unless API wording needs a tiny follow-up
- Shared contracts:
  - none expected
- Kubernetes/deploy:
  - none required
- Docs/protocol:
  - `docs/EXTENSIONS.md`
  - browser issue-draft specs if gating semantics change acceptance wording
- Public surfaces:
  - operator-facing extension catalog semantics for the governed browser pack
- External dependencies / environment:
  - Playwright remains the concrete backend dependency; this slice does not remove it

## 4. Scope Breakdown By Epic

### Epic: Extension-gated browser exposure

- Type:
  - feature epic
- Current status: `partially_done`
- Why it exists:
  - browser has already been modeled as a built-in extension, but runtime exposure still behaves like always-on core.
- In scope:
  - expose browser tools only when the built-in browser extension is installed and enabled for the relevant runtime target
  - preserve `discover_capabilities` recommendation flows when the extension is inactive
  - keep capability IDs and tool names stable
- Out of scope:
  - browser contract redesign
  - new benchmark authoring
  - external browsing product claims
- Dependencies:
  - current browser MVP implementation
  - current extension catalog and enablement flows
- Risks:
  - hiding browser tools too aggressively and breaking the already-proven benchmark setup
  - mismatching Keeper project-scoped enablement vs Scout agent-scoped exposure later
  - exposing extension state through docs without enforcing it in runtime policy
- Proof level required: `tested`
- Current truth / evidence already available:
  - browser tool family exists and is first-class
  - browser capability bundle exists (`bundle.web.browser`)
  - `plugin.governed.browser` is now present in the built-in catalog
  - capability discovery can already recommend the browser built-in extension
- Missing proof still required:
  - runtime schemas and executable tool set must reflect extension enablement state instead of default-on exposure
  - targeted regression coverage for hidden-vs-enabled browser tools

#### Stories

##### Story: Hide browser tools until the built-in browser extension is active

- As a platform operator:
- I want:
  - browser tools to be unavailable by default unless I install and enable the governed browser built-in extension
- So that:
  - browser automation behaves like an optional capability pack instead of implicit runtime core
- Acceptance criteria:
  - Keeper browser tools are absent from the exposed schema when `plugin.governed.browser` is not installed and enabled
  - `discover_capabilities` still recommends `plugin.governed.browser` when a browser-like request is made
  - after enablement, the browser tool family becomes available without renaming tools or capabilities
  - policy/audit output still uses the same browser capability IDs when the tools are active
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: Keep the deterministic browser benchmark lane compatible with extension gating

- As an eval maintainer:
- I want:
  - the deterministic Keeper browser proof lane to remain truthful and runnable under the new gating semantics
- So that:
  - runtime packaging changes do not silently invalidate the existing browser benchmark contract
- Acceptance criteria:
  - the browser benchmark setup explicitly ensures the browser built-in extension is enabled before the case runs
  - a benchmark run with browser disabled fails for the right reason instead of passing through stale visibility
  - no benchmark wording claims browser is core-always-on once gating is introduced
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Extension-aware tool exposure gate

- Purpose:
  - centralize the rule that some first-class tools are shipped but only exposed when a built-in extension is active
- Why needed:
  - the browser package now has catalog/discovery identity but not runtime enforcement parity
- Done when:
  - tool exposure logic can ask whether one built-in extension is active for the current scope
  - browser tools are marked optional-built-in and are hidden when their extension is inactive
  - the gate is narrow enough to be reused by live search next
- Likely files/surfaces:
  - `server/hive/agent/tools/bootstrap.py`
  - `server/hive/agent/tools/registry.py`
  - extension-state helpers under `server/hive/extensions/`
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Benchmark and starter-flow truth alignment

- Purpose:
  - make sure docs and benchmark setup encode the same browser activation semantics as runtime
- Why needed:
  - extension-modeled-but-default-on behavior invites overclaiming
- Done when:
  - benchmark setup or runtime fixture provisioning explicitly activates the browser extension where needed
  - docs distinguish packaged optionality from proven browser scope
- Likely files/surfaces:
  - `scripts/evals/run_live_benchmark.py`
  - browser sample or setup helpers only if activation is required there
  - browser docs under `docs/issue-drafts/`
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Add extension-state-aware filtering for optional built-in tools

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/agent/tools/bootstrap.py`
  - `server/hive/agent/tools/registry.py`
  - extension marketplace/state helpers
- Depends on:
  - current built-in browser extension manifest and catalog support
- Done when:
  - browser tool schemas and execution paths are hidden unless `plugin.governed.browser` is active for the current target
- Validation owner / lane:
  - backend contract tests

##### Task: Update browser discovery and benchmark setup around extension activation

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/tests/test_agent/test_tools/test_capability_discovery.py`
  - browser benchmark setup/tests
  - browser issue-draft docs if acceptance wording changes
- Depends on:
  - extension-aware filtering
- Done when:
  - discovery remains useful and the deterministic benchmark lane is explicit about required activation state
- Validation owner / lane:
  - backend and eval tests

## 5. Validation Plan

### Unit / Contract

- Verify:
  - optional built-in browser tools are absent when the extension is inactive and present when active
- Minimum pass condition:
  - targeted registry/discovery pytest coverage passes
- Required for done: yes

### Integration

- Verify:
  - built-in extension install/enable state affects browser exposure consistently with marketplace records
- Minimum pass condition:
  - extension catalog/state tests and capability discovery tests pass together
- Required for done: yes

### E2E / Operator Workflow

- Verify:
  - operator can install and enable the built-in browser extension, then reach browser tool visibility in the intended lane
- Minimum pass condition:
  - deterministic local test coverage or API-level flow proves the transition
- Required for done: no

### Smoke / Deployment / Live Proof

- Verify:
  - existing deterministic browser proof remains runnable after the gating change
- Minimum pass condition:
  - no saved live rerun is required for this slice unless the benchmark setup changes materially
- Required for done: no
- Environment-gated items:
  - rerunning live browser proof is optional unless the runtime activation path changes benchmark behavior

## 6. Definition Of Done

- Source done means:
  - browser runtime exposure is extension-aware and docs reflect the intended packaging model
- Tested done means:
  - targeted tests prove browser tools are hidden when inactive, exposed when active, and discovery still recommends the pack
- Live proven means:
  - only required if benchmark activation behavior changes enough to invalidate existing proof artifacts
- Still blocked if:
  - the runtime has no reliable way to resolve built-in extension enablement for agent/project scope

## 7. Recommended Delivery Order

1. Add the extension-aware tool exposure gate.
2. Apply it to the browser tool family only.
3. Tighten benchmark/discovery/docs truth around the new activation rule.

Parallel-safe items:

- narrow docs updates after the runtime gate shape is settled

Must stay serial:

- runtime gating before any benchmark setup change

Do not start until:

- current extension-state lookup semantics for project-scoped built-ins are confirmed in code

Protocol / backlog updates required after each completed phase:

- `.artifacts/codex-run-state.md`
- `.artifacts/codex-verification-log.md`
- `.artifacts/codex-backlog-reconciliation.md`

## 8. Ticketization

- Initiative: Optional built-in capability pack architecture
  - Epic: Extension-gated browser exposure
    - Story / Enabler / Bug / Spike: Hide browser tools until the built-in browser extension is active
      - Task: Add extension-state-aware filtering for optional built-in tools
    - Story / Enabler / Bug / Spike: Keep the deterministic browser benchmark lane compatible with extension gating
      - Task: Update browser discovery and benchmark setup around extension activation

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - browser remains a governed first-class tool surface, not a skill subprocess
- Secret handling:
  - no new secret semantics are introduced; Playwright/runtime rules stay unchanged
- Workspace / filesystem boundaries:
  - this slice should not widen the runtime workspace contract
- Provider or network assumptions:
  - none beyond the existing Playwright/browser dependency
- Places people may overclaim completion:
  - saying browser is fully optional at runtime when only the catalog/discovery layer changed
  - saying browser is broadly external-web-proven because the extension gate was added
- Docs that must change if behavior changes:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - browser issue-draft docs if benchmark setup semantics change
