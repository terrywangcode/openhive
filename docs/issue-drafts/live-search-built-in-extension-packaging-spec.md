# Structural Spec: Live Search Built-In Extension Packaging

## 1. Summary

- Problem:
  - `search_live` is a first-class governed tool with deterministic and provider-backed proof, but it is not yet modeled as a built-in optional capability pack the way governed browser now is.
  - That leaves browser and search with inconsistent packaging and discovery semantics.
- Desired outcome:
  - package `search_live` as a first-party built-in extension and capability bundle while preserving the current first-class tool contract and truthful proof boundary.
- Primary users/roles affected:
  - backend/runtime maintainers
  - extension catalog maintainers
  - operators enabling live-search capability for Scout and later Keeper flows
- Assumptions:
  - `search_live` remains a first-class tool under `server/hive/agent/tools/`
  - provider-backed Tavily proof remains the current truthful proof lane for live search
  - search should not be downgraded into a skill subprocess or MCP-only contract
- Non-goals:
  - changing Tavily/provider implementation details
  - redesigning the search result schema
  - claiming fixture-backed proof as provider-backed proof

## 2. Classification

- Goal:
  - align live search with the optional built-in capability pack model used for governed browser
- Initiative:
  - optional built-in capability pack architecture for first-class tools
- Epic(s):
  - Epic A: built-in extension packaging for `search_live`
  - Epic B: capability discovery and catalog truth for live search
- Existing backlog / issue / protocol references:
  - `docs/issue-drafts/live-search-contract-spike.md`
  - `docs/issue-drafts/live-search-tool-mvp-implementation-spec.md`
  - `docs/issue-drafts/live-search-tool-mvp-implementation-checklist.md`
  - `docs/issue-drafts/live-search-tool-mvp-file-plan.md`
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `evals/samples/README.md`
  - commit `017f954` (`feat(search): prove provider-backed live benchmark`)

For each major item, classify as one of:

- story
- enabler
- bug
- spike

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/agent/tools/bootstrap.py`
  - `server/hive/agent/tools/registry.py`
  - extension catalog and capability bundle wiring
- Dashboard:
  - none required for the packaging slice unless catalog wording needs tiny follow-up
- Shared contracts:
  - none expected
- Kubernetes/deploy:
  - none required
- Docs/protocol:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `evals/samples/README.md`
  - live-search issue-draft docs if packaging affects acceptance wording
- Public surfaces:
  - operator-facing Extension Hub listing and built-in capability-pack language for live search
- External dependencies / environment:
  - Tavily remains the real provider-backed proof dependency

## 4. Scope Breakdown By Epic

### Epic: Built-in extension packaging for `search_live`

- Type:
  - feature epic
- Current status: `partially_done`
- Why it exists:
  - search runtime and benchmark proof are real, but packaging/discovery semantics lag behind browser.
- In scope:
  - add a built-in extension manifest for live search
  - add a capability bundle that points to the live-search extension
  - add starter/discovery semantics for live search
- Out of scope:
  - provider backend changes
  - dashboard UI redesign
  - benchmark contract redesign
- Dependencies:
  - current `search_live` tool and capability wiring
  - current extension marketplace infrastructure
- Risks:
  - creating a packaging layer that drifts from real runtime exposure
  - confusing fixture-backed contract proof with provider-backed proof in docs/discovery
- Proof level required: `tested`
- Current truth / evidence already available:
  - `search_live` exists as a first-class tool
  - `web.search.live` exists as a capability ID
  - deterministic fixture-backed coverage exists
  - provider-backed Tavily proof exists and is saved
- Missing proof still required:
  - built-in extension catalog entry
  - capability bundle and discovery recommendation coverage
  - consistent packaging semantics with browser

#### Stories

##### Story: Represent live search as a first-party built-in capability pack

- As a platform operator:
- I want:
  - `search_live` to appear as an installable built-in extension/capability pack
- So that:
  - optional first-class tool surfaces have one consistent operator model
- Acceptance criteria:
  - a built-in extension manifest exists for live search
  - a capability bundle exists for the live-search capability pack
  - the built-in catalog exposes the live-search extension with correct trust/runtime metadata
  - no first-class tool names or capability IDs change
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: Recommend live search through capability discovery when it is not yet active

- As a maintainer or operator:
- I want:
  - discovery to recommend the live-search built-in extension when a fresh-web-search request arrives
- So that:
  - optional first-class capability packs are discoverable in a consistent way
- Acceptance criteria:
  - discovery can recommend the live-search extension before activation
  - discovery marks it active once enabled
  - recommendation wording does not imply provider-backed proof from fixture-only state
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Live-search built-in manifest and bundle

- Purpose:
  - give `search_live` the same extension-system identity as browser
- Why needed:
  - current packaging semantics are inconsistent across first-class optional tools
- Done when:
  - `plugin.live.search` or equivalent is present under `extensions/builtin/`
  - a corresponding capability bundle resolves cleanly
  - catalog tests cover the new built-in entry
- Likely files/surfaces:
  - `extensions/builtin/`
  - `server/hive/capabilities/bundles.py`
  - extension catalog tests
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Live-search discovery parity with browser starter flows

- Purpose:
  - let discovery point operators to optional live-search activation the same way it already can for browser and presentation/document starters
- Why needed:
  - search is currently operationally real but packaging-blind in the starter model
- Done when:
  - starter recommendation logic can rank live-search requests toward the new search extension
  - active/inactive state is reflected cleanly
- Likely files/surfaces:
  - `server/hive/agent/tools/registry.py`
  - capability discovery tests
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Add a built-in live-search extension manifest and capability bundle

- Owner type needed: backend
- Files/surfaces likely affected:
  - `extensions/builtin/`
  - `server/hive/capabilities/bundles.py`
  - `server/tests/test_capabilities/test_bundles.py`
  - extension catalog tests
- Depends on:
  - existing live-search capability registry
- Done when:
  - the built-in catalog includes the new live-search extension and bundle metadata resolves
- Validation owner / lane:
  - backend catalog/capability tests

##### Task: Add discovery coverage for inactive and active live-search packaging

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/agent/tools/registry.py`
  - `server/tests/test_agent/test_tools/test_capability_discovery.py`
- Depends on:
  - built-in manifest and bundle
- Done when:
  - discovery recommends live search pre-activation and reflects active state post-enable
- Validation owner / lane:
  - backend discovery tests

## 5. Validation Plan

### Unit / Contract

- Verify:
  - live-search bundle and built-in manifest resolve correctly
- Minimum pass condition:
  - targeted capability and extension catalog tests pass
- Required for done: yes

### Integration

- Verify:
  - discovery and catalog state behave consistently for the new live-search built-in extension
- Minimum pass condition:
  - targeted discovery and marketplace API tests pass
- Required for done: yes

### E2E / Operator Workflow

- Verify:
  - operator can see/install/enable the live-search pack through the existing extension flows
- Minimum pass condition:
  - API-level install/enable workflow is covered where feasible
- Required for done: no

### Smoke / Deployment / Live Proof

- Verify:
  - no new provider-backed live proof is required if runtime behavior does not change
- Minimum pass condition:
  - existing `OH-BGAP-05` proof remains the truthful proof reference
- Required for done: no
- Environment-gated items:
  - rerun Tavily proof only if the packaging change alters benchmark setup or tool exposure semantics

## 6. Definition Of Done

- Source done means:
  - live search has a built-in extension identity, bundle metadata, and discovery wiring
- Tested done means:
  - targeted tests prove catalog, bundle, and discovery behavior for the live-search pack
- Live proven means:
  - only required if the runtime activation path changes enough to invalidate current provider-backed proof
- Still blocked if:
  - packaging semantics imply activation guarantees that runtime exposure does not actually enforce

## 7. Recommended Delivery Order

1. Add the live-search built-in extension manifest.
2. Add the capability bundle and catalog coverage.
3. Add discovery recommendation and active-state coverage.

Parallel-safe items:

- docs wording after the manifest/bundle IDs are final

Must stay serial:

- manifest and bundle before discovery recommendation

Do not start until:

- the extension ID naming convention for built-in first-class tool packs is confirmed

Protocol / backlog updates required after each completed phase:

- `.artifacts/codex-run-state.md`
- `.artifacts/codex-verification-log.md`
- `.artifacts/codex-backlog-reconciliation.md`

## 8. Ticketization

- Initiative: Optional built-in capability pack architecture
  - Epic: Built-in extension packaging for `search_live`
    - Story / Enabler / Bug / Spike: Represent live search as a first-party built-in capability pack
      - Task: Add a built-in live-search extension manifest and capability bundle
    - Story / Enabler / Bug / Spike: Recommend live search through capability discovery when it is not yet active
      - Task: Add discovery coverage for inactive and active live-search packaging

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - `search_live` remains a governed first-class tool, not a skill subprocess
- Secret handling:
  - provider secrets remain env/gateway-managed; packaging must not imply secrets move into extension manifests
- Workspace / filesystem boundaries:
  - no new runtime workspace mutability should be introduced
- Provider or network assumptions:
  - provider-backed truth still depends on Tavily/network access; packaging work alone does not create new live proof
- Places people may overclaim completion:
  - saying live search is extension-gated if it is only catalog-modeled
  - saying the built-in package itself proves provider-backed retrieval
- Docs that must change if behavior changes:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `evals/samples/README.md`
