# Structural Spec: OH-BGAP-03 Governed Browser Tool MVP

## 1. Summary

- Problem:
  - `OH-BGAP-02` settled the execution-model question, but `OH-BGAP-03` still has no implementation-ready plan for a truthful browser surface.
  - OpenHive currently proves local HTML inspection, not stateful browser automation.
  - Benchmark packs cannot truthfully cover navigation, waits, or interaction until the runtime exposes a real browser tool path.
- Desired outcome:
  - Add the smallest governed browser surface that Scout or Keeper can call through the real OpenHive runtime.
  - Keep the first benchmark proof deterministic by using local fixture pages served through repo-native flows.
  - Make later live-site expansion optional instead of required for the MVP.
- Primary users/roles affected:
  - backend/runtime maintainers
  - eval maintainers
  - operators running Keeper or Scout live benchmark packs
- Assumptions:
  - `OH-BGAP-01` remains the baseline cleanup contract for repeated live runs.
  - `OH-BGAP-02` remains the governing architecture decision.
  - `HiveAgent` remains the only agent runtime.
  - The first truthful proof for browser automation should stay local and deterministic.
  - Browser execution should be sandbox-backed or otherwise isolated from the long-running gateway/runtime process.
- Non-goals:
  - unrestricted internet browsing
  - general website scraping as a skill-side subprocess
  - downloads, uploads, clipboard, multi-tab orchestration, or arbitrary JavaScript execution
  - claiming parity with Codex-native or upstream Playwright tooling

## 2. Classification

- Goal:
  - close the truthful browser-automation benchmark gap without overclaiming current local HTML inspection
- Initiative:
  - benchmark surface gap closure
- Epic(s):
  - Epic A: governed browser runtime surface
  - Epic B: deterministic browser benchmark proof lane
  - Epic C: browser docs and benchmark truth alignment
- Existing backlog / issue / protocol references:
  - `docs/issue-drafts/benchmark-surface-gap-closure.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-implementation-draft.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`
  - `docs/issue-drafts/browser-execution-model-spike.md`
  - `evals/samples/README.md`

Major item types in this spec:

- story:
  - deliver a real browser session workflow to Keeper or Scout
  - add deterministic benchmark proof for that workflow
- enabler:
  - runtime adapter, capability gating, typed schema, audit, cleanup, fixture host
- spike:
  - none required before implementation; `OH-BGAP-02` already closed the design spike
- bug:
  - any browser-session leak, stale session reuse, or idle-state cleanup failure discovered during implementation should be tracked as follow-on bugs, not folded into benchmark judge looseness

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/agent/tools/`
  - new scenario-agnostic browser service code under `server/hive/`
  - sandbox or container-facing execution boundary under `server/hive/container/` or `server/hive/sandbox/`
  - runtime policy / capability gating
- Dashboard:
  - none required for the first benchmark slice unless operator setup needs explicit diagnostics
- Shared contracts:
  - optional if dashboard-visible capability metadata or tool schemas become API-visible
- Kubernetes/deploy:
  - likely follow-up only; local source proof comes first
- Docs/protocol:
  - `evals/samples/README.md`
  - `docs/CAPABILITIES.md`
  - browser benchmark truth docs under `docs/issue-drafts/`
- Public surfaces:
  - no public product-claim expansion until live proof exists beyond local deterministic fixtures
- External dependencies / environment:
  - Playwright or an equivalent browser engine/runtime dependency
  - a local fixture HTTP host for deterministic benchmark pages
  - optional future browser binary provisioning for container/K8s lanes

## 4. Scope Breakdown By Epic

### Epic A: Governed browser runtime surface

- Type:
  - feature epic
- Current status:
  - `open`
- Why it exists:
  - OpenHive needs a real browser session capability before any browser benchmark can be truthful.
- In scope:
  - browser session lifecycle
  - navigation
  - bounded waits
  - structured extraction
  - bounded interaction
  - cleanup and audit
  - capability gating
- Out of scope:
  - arbitrary browser scripting
  - file downloads/uploads
  - multi-tab orchestration
  - remote arbitrary-origin browsing by default
- Dependencies:
  - `OH-BGAP-01`
  - `OH-BGAP-02`
- Risks:
  - session leaks
  - unstable selectors or stale element references
  - overexposing a general browser control channel
  - runtime/container image drift from browser binaries
- Proof level required:
  - `tested` for mergeable runtime implementation
  - `live_proven` for the local deterministic benchmark slice
- Current truth / evidence already available:
  - local HTML reading exists and is benchmarked
  - benchmark harness already supports live Keeper/Scout runs with post-run idle-state checks
  - `OH-BGAP-02` already chose a governed runtime surface instead of a skill subprocess
- Missing proof still required:
  - browser-tool contract tests
  - runtime cleanup tests
  - one real live benchmark run against deterministic local fixture pages

#### Stories

##### Story: Open one governed browser session through the real runtime

- As a benchmarked Keeper or Scout runtime:
  - I want a typed browser session surface
  - So that I can navigate and inspect real rendered pages instead of static local files
- Acceptance criteria:
  - a first-class browser tool family is registered in `server/hive/agent/tools/`
  - browser execution happens through a governed runtime boundary, not a skill subprocess
  - browser sessions are represented by explicit `session_id` values with TTL and explicit close
  - tool responses are typed and serializable
  - origin policy is enforced at session open and navigation time
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: Interact with page elements without guessing unstable raw selectors

- As a benchmarked agent:
  - I want a stable page-inspection contract
  - So that I can safely interact with buttons, inputs, and links across multiple steps
- Acceptance criteria:
  - the runtime exposes a structured page snapshot or extraction mode that yields stable element references for the current DOM state
  - interaction tools accept either runtime-issued element refs or a narrow selector fallback
  - the contract clearly requires a fresh snapshot after navigation or meaningful DOM change
  - stale element refs fail loudly with a typed error instead of silently clicking a wrong target
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Browser service and typed contracts

- Purpose:
  - provide the scenario-agnostic backend contract behind the tool layer
- Why needed:
  - browser lifecycle should not live inside prompt text or ad hoc tool code
- Done when:
  - typed request/response models exist for session open, navigate, wait, snapshot, interact, and close
  - runtime errors map to stable failure codes
  - service boundary can be fixture-backed in tests
- Likely files/surfaces:
  - `server/hive/browser/` or equivalent new package
  - `server/hive/agent/tools/`
  - `server/hive/errors.py` or typed browser error module
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Capability gating and role exposure

- Purpose:
  - ensure the browser surface is intentionally exposed
- Why needed:
  - browser automation is materially stronger than the current local HTML skill
- Done when:
  - one or more new capability IDs are documented and wired to the browser tools
  - the runtime policy can enable the browser tool family only for the intended role/profile
  - default benchmark setup only exposes the surface where the benchmark profile explicitly expects it
- Likely files/surfaces:
  - `docs/CAPABILITIES.md`
  - capability registry and bundle wiring under `server/hive/capabilities/`
  - `server/hive/agent/tools/registry.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Audit and cleanup pipeline

- Purpose:
  - keep stateful browser work from leaking across runs
- Why needed:
  - repeated live benchmark stability is part of the benchmark truth contract
- Done when:
  - every browser action emits an auditable event with session id, action type, and redacted target metadata
  - sessions are closed on explicit close, TTL expiry, and run failure
  - repeated contract tests prove session cleanup and idle-state recovery
- Likely files/surfaces:
  - browser runtime service
  - runtime event sink integration
  - `server/tests/test_runtime/test_eval_harness.py`
  - new browser cleanup tests
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Introduce a minimal browser tool family

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - `server/hive/agent/tools/base.py`
  - `server/hive/agent/tools/registry.py`
  - new browser tool module under `server/hive/agent/tools/`
- Depends on:
  - browser service type definitions
- Done when:
  - the runtime exposes the tool names below with typed args/results:
    - `browser_open_session`
    - `browser_navigate`
    - `browser_wait_for`
    - `browser_snapshot`
    - `browser_interact`
    - `browser_close_session`
- Validation owner / lane:
  - backend contract tests

##### Task: Adopt a snapshot-plus-element-ref interaction model

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - browser service types
  - browser tool implementations
  - benchmark prompts and judges
- Depends on:
  - minimal browser tool family
- Done when:
  - `browser_snapshot` returns a compact typed page summary plus stable element refs for interactive elements
  - `browser_interact` accepts `element_ref` for the benchmark path
  - selector fallback, if kept, is marked non-preferred in docs and tests
- Validation owner / lane:
  - backend contract tests and deterministic live benchmark

### Epic B: Deterministic browser benchmark proof lane

- Type:
  - feature epic
- Current status:
  - `open`
- Why it exists:
  - the implementation is not done until the real runtime can pass a truthful browser benchmark.
- In scope:
  - deterministic local fixture app
  - benchmark cases
  - tool-contract judge assertions
  - saved live artifacts
- Out of scope:
  - live external-site browsing claims
  - news/search freshness assertions
- Dependencies:
  - Epic A
- Risks:
  - prompts that can be answered from static fixture memory without tool use
  - overfitting to brittle DOM details
- Proof level required:
  - `live_proven`
- Current truth / evidence already available:
  - existing live benchmark harness can run Keeper or Local Chat cases and capture tool traces
  - idle-state recovery reporting already exists in `scripts/evals/run_live_benchmark.py`
- Missing proof still required:
  - local deterministic fixture host
  - browser sample cases
  - live proof artifacts saved under `.artifacts/evals/`

#### Stories

##### Story: Benchmark real browser navigation against deterministic local pages

- As an eval maintainer:
  - I want one browser benchmark lane that never depends on internet freshness
  - So that the repo can truthfully prove browser automation behavior
- Acceptance criteria:
  - the benchmark case requires at least one session open, one snapshot, one interaction, and one navigation or post-interaction wait
  - the judge fails if the required browser tools are absent from the trace
  - saved artifacts include the run directory and platform health report
  - fixture pages are served locally through a repo-native script or harness helper
- Proof level required:
  - `live_proven`
- Status:
  - `open`

#### Enablers

##### Enabler: Fixture browser app

- Purpose:
  - provide a deterministic render-and-interact target for the first proof lane
- Why needed:
  - external websites would blur browser capability proof with live-site instability
- Done when:
  - the repo contains a local fixture app with at least:
    - a start page
    - a form or button flow that changes the DOM
    - a second page or route
  - the harness can start or assume a local fixture host during proof runs
- Likely files/surfaces:
  - `evals/samples/`
  - `.artifacts/` for local proof captures
  - helper script under `scripts/evals/`
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Browser tool-contract judge support

- Purpose:
  - ensure the benchmark measures runtime behavior instead of answer text alone
- Why needed:
  - the main risk is accidental acceptance of memory-only answers
- Done when:
  - benchmark cases can declare required browser tool invocations
  - the runner captures browser traces using existing run detail / trace detail plumbing
  - the judge validates both final answer and tool trace requirements
- Likely files/surfaces:
  - `scripts/evals/judges/tool_contract.py`
  - `evals/samples/benchmark-sources/`
  - existing live runners
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Author the first browser sample case

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - `evals/samples/benchmark-sources/`
  - `evals/samples/README.md`
- Depends on:
  - fixture browser app
  - browser tool-contract judge support
- Done when:
  - one case proves a multi-step browser flow that cannot be completed truthfully with the local HTML reader
- Validation owner / lane:
  - live benchmark lane

### Epic C: Browser docs and benchmark truth alignment

- Type:
  - enabler epic
- Current status:
  - `open`
- Why it exists:
  - OpenHive must remain explicit about the difference between local HTML reading and browser automation.
- In scope:
  - capability docs
  - benchmark docs
  - issue-draft references
- Out of scope:
  - marketplace or public product marketing claims
- Dependencies:
  - Epic A for exact tool names
  - Epic B for exact proof path
- Risks:
  - overclaiming "web browsing" before unrestricted or remote-site proof exists
- Proof level required:
  - `source_only` for doc updates paired with implementation
- Current truth / evidence already available:
  - multiple repo docs already warn that HTML inspection is not browser automation
- Missing proof still required:
  - docs that name the new browser tool surface precisely once it exists

#### Enablers

##### Enabler: Capability and benchmark truth docs

- Purpose:
  - update repo truth after the browser MVP exists
- Why needed:
  - implementers and benchmark readers need one consistent claim surface
- Done when:
  - `docs/CAPABILITIES.md` documents the new capability ids
  - `evals/samples/README.md` distinguishes deterministic local browser proof from unrestricted external browsing
  - the browser spike doc links to the implementation spec or follow-on issue
- Likely files/surfaces:
  - `docs/CAPABILITIES.md`
  - `evals/samples/README.md`
  - `docs/issue-drafts/browser-execution-model-spike.md`
- Proof level required:
  - `source_only`
- Status:
  - `open`

## 5. Stories / Enablers / Bugs / Spikes

### Stories

- Story: expose a governed browser session through the real runtime
- Story: support snapshot-driven interaction with stable element refs
- Story: prove one deterministic browser benchmark path through Keeper or Scout

### Enablers

- Enabler: browser service types and adapter boundary
- Enabler: browser capability gating and tool registration
- Enabler: audit, TTL, and cleanup integration
- Enabler: deterministic fixture app and tool-contract judge support
- Enabler: benchmark truth docs

### Bugs

- Bug bucket: stale session cleanup or repeated-run idle-state regression discovered during implementation
- Bug bucket: stale element ref behavior that can cause wrong-target interactions

### Spikes

- No new spike is required before the first implementation slice.
- If browser binaries or fixture hosting prove materially different between source-local and containerized proof lanes, open a narrow follow-on spike instead of widening the MVP contract.

## 6. Validation Plan

### Unit / Contract

- Verify:
  - typed browser service request/response models
  - session open/close semantics
  - stale-ref and policy-blocked failures
- Minimum pass condition:
  - new targeted backend tests pass for tool contract, browser service, and cleanup semantics
- Required for done:
  - yes
- Likely commands:
  - `cd server && .venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
  - `cd server && .venv/bin/python -m pytest tests/test_agent/ -q`
  - `cd server && uv run ruff check hive/ tests/`

### Integration

- Verify:
  - the tool registry exposes browser tools only when the intended capability/profile is enabled
  - browser actions emit auditable runtime events
- Minimum pass condition:
  - targeted integration tests prove role gating and event emission
- Required for done:
  - yes

### E2E / Operator Workflow

- Verify:
  - one Keeper or Scout conversation completes a multi-step browser task against a local fixture host
  - the trace shows the required browser tool sequence
- Minimum pass condition:
  - the live eval runner produces a green case result plus trace output with required tool invocations
- Required for done:
  - yes

### Smoke / Deployment / Live Proof

- Verify:
  - repeated deterministic local browser runs do not leak sessions and the platform returns to idle
- Minimum pass condition:
  - at least one saved run directory under `.artifacts/evals/` contains a passing case, history report, and `platform-health.json`
- Required for done:
  - yes
- Environment-gated items:
  - container or K8s browser-binary provisioning can remain deferred if the local deterministic proof lane is already real and saved

## 7. Definition Of Done

- Source done means:
  - browser tools, service boundary, fixture app, and benchmark case exist in repo-native locations
- Tested done means:
  - targeted contract and integration tests pass
  - cleanup and idle-state regression coverage exists
- Live proven means:
  - a real Keeper or Scout live benchmark run passes against deterministic local fixture pages
  - the saved artifacts show the actual browser tool trace and idle recovery
- Still blocked if:
  - the only passing path relies on Codex-native browsing, a skill subprocess, or a fixture that can be solved without the browser tools

## 8. Recommended Delivery Order

1. Add the browser service types, runtime boundary, and typed tool family.
2. Add capability gating, audit, TTL, and cleanup coverage.
3. Add the deterministic fixture app and contract tests for snapshot-driven interaction.
4. Add one browser benchmark case and live-proof it through the existing eval runner.
5. Update capability and benchmark truth docs after the proof exists.

Parallel-safe items:

- fixture app authoring can run in parallel with service-type modeling
- docs drafting can run in parallel once tool names and capability ids are stable

Must stay serial:

- benchmark case authoring must wait until the real browser tool trace exists
- broader browser claim updates must wait until the first live proof exists

Do not start until:

- the runtime boundary for the browser tool is chosen in implementation, not re-debated from scratch
- the first tool contract includes explicit cleanup semantics

Protocol / backlog updates required after each completed phase:

- `.artifacts/benchmark-gap-closure-ledger.md`
- `.artifacts/codex-verification-log.md` when live proof is captured
- relevant issue-draft ticket references if scope or blockers change

## 9. Ticketization

- Initiative: Benchmark surface gap closure
  - Epic: Governed browser runtime surface
    - Story: expose a governed browser session through the real runtime
      - Task: add browser service models and backend adapter boundary
      - Task: add browser tools and registry wiring
      - Task: add capability ids and policy gating
      - Task: add TTL, close, and audit integration
    - Story: support snapshot-driven interaction with stable element refs
      - Task: add `browser_snapshot` result schema
      - Task: add `browser_interact` support for runtime-issued element refs
      - Task: add stale-ref regression tests
  - Epic: Deterministic browser benchmark proof lane
    - Enabler: local fixture browser app
      - Task: seed local fixture routes/pages
      - Task: add harness helper to start or point to the fixture host
    - Story: prove one deterministic browser benchmark path
      - Task: author the first browser benchmark case
      - Task: extend tool-contract judge assertions for browser tools
      - Task: run one live benchmark and save artifacts
  - Epic: Browser docs and benchmark truth alignment
    - Enabler: capability and benchmark truth docs
      - Task: update `docs/CAPABILITIES.md`
      - Task: update `evals/samples/README.md`
      - Task: link this spec from the browser spike or ticket draft

## 10. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - the browser process should stay outside the long-running gateway process
  - the agent sees typed results, not direct browser runtime control channels
- Secret handling:
  - browser sessions must not inherit unrelated provider or gateway secrets
  - any future authenticated browsing flow needs separate secret-mediation design; it is out of scope for this MVP
- Workspace / filesystem boundaries:
  - fixture pages and browser artifacts belong in repo-native eval or `.artifacts/` paths
  - downloaded files remain out of scope to avoid uncontrolled filesystem writes
- Provider or network assumptions:
  - the first proof lane should require only local HTTP fixture hosting and local browser binaries
  - external-site access must remain a follow-on proof lane, not a hidden assumption of the MVP
- Places people may overclaim completion:
  - equating `document-reader-html` with browser automation
  - claiming unrestricted web browsing from a local deterministic fixture proof
  - claiming browser support if only a dev-task sandbox workflow, not Keeper or Scout runtime, can reach it
- Docs that must change if behavior changes:
  - `docs/CAPABILITIES.md`
  - `evals/samples/README.md`
  - browser issue-draft docs referencing current truth

## Recommended Contract Details

### Tool family

- `browser_open_session`
  - input:
    - `start_url` or `fixture_id`
    - `allowed_origins`
    - `timeout_seconds`
  - output:
    - `session_id`
    - `current_url`
    - `page_title`
    - `origin`
    - `opened_at`
- `browser_navigate`
  - input:
    - `session_id`
    - `url`
  - output:
    - `session_id`
    - `current_url`
    - `page_title`
    - `navigation_status`
- `browser_wait_for`
  - input:
    - `session_id`
    - `condition`
    - optional `element_ref`
    - optional `timeout_seconds`
  - output:
    - `session_id`
    - `wait_status`
    - `current_url`
- `browser_snapshot`
  - input:
    - `session_id`
    - `include_visible_text`
    - `max_elements`
  - output:
    - `session_id`
    - `current_url`
    - `page_title`
    - `visible_text_summary`
    - `elements`: ordered list of objects with:
      - `element_ref`
      - `role`
      - `name`
      - `text`
      - `form_value` when applicable
      - `enabled`
- `browser_interact`
  - input:
    - `session_id`
    - `action`
    - `element_ref`
    - optional `value`
  - output:
    - `session_id`
    - `interaction_status`
    - `current_url`
    - `page_title`
    - `dom_changed`
- `browser_close_session`
  - input:
    - `session_id`
  - output:
    - `closed`
    - `closed_at`

### Typed failure codes

- `browser_policy_blocked`
- `browser_session_not_found`
- `browser_origin_not_allowed`
- `browser_timeout`
- `browser_element_ref_stale`
- `browser_element_not_interactable`
- `browser_runtime_unavailable`

### Capability recommendation

- recommended new capability ids:
  - `web.browser.session.manage`
  - `web.browser.page.read`
  - `web.browser.page.interact`
- map tool exposure conservatively:
  - open/close/navigate/wait -> session.manage
  - snapshot -> page.read
  - interact -> page.interact

### Implementation note from upstream references

- The OpenAI curated Playwright skill is useful as inspiration for one specific pattern: open page, snapshot the current interactive state, act using stable element refs, then snapshot again after navigation or DOM change.
- OpenHive should borrow that interaction pattern, but not its CLI-first packaging or skill-based execution model.
