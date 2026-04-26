# Benchmark Surface Gap Closure

This document captures the remaining truthful benchmark-surface gaps after the
current multi-step Scout, Keeper, and artifact-workflow benchmark expansion.

It is intentionally written as both:

- a repo-grounded structural spec for maintainers
- an issue-shaping source for the next implementation slices

Status:

- The current branch already ships and live-proves:
  - repeated GAIA, Keeper, and artifact-workflow live runs can return to their
    baseline idle agent count when run through the live benchmark harness, with
    fresh proof under:
    - `.artifacts/evals/gaia-gaia-smoke/20260424T031357.958699+0000-gaia-gaia-smoke-bgap01-gaia-clean-a`
    - `.artifacts/evals/keeper-web-keeper-web-smoke/20260424T031953.213307+0000-keeper-web-keeper-web-smoke-bgap01-keeper-clean-a`
    - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T032220.795295+0000-terminal-bench-terminal-bench-artifact-workflows-bgap01-artifact-clean-a`
  - expanded Scout Local Chat multi-step tool-use benchmarks
  - expanded Keeper web-session multi-step tool-use benchmarks
  - a sandbox-backed artifact-workflow benchmark slice, now including
    deterministic PPTX generation with fresh proof under:
    - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair`
  - builtin local HTML inspection, local workspace search, and local PPTX
    reading through current Scout and Keeper skill paths
  - a governed first-class local browser tool path for deterministic Keeper
    browser automation, with fresh proof under:
    - `.artifacts/evals/keeper-web-browser-tool-use/20260426T011518.190926+0000-keeper-web-browser-tool-use-bgap03-browser-local-proof-clean`
  - a governed first-class `search_live` path for Scout, with provider-backed
    live proof under:
    - `.artifacts/evals/gaia-live-search-provider-proof/20260426T050538.016753+0000-gaia-live-search-provider-proof-bgap05-search-provider-proof-clean`
- The remaining gaps are still real product/runtime gaps, not missing benchmark
  authoring:
  - no unrestricted remote browser-automation surface beyond the governed local
    deterministic browser MVP
  - no real Scout or Keeper end-to-end PPTX-generation surface
  - repeated live eval runs can still expose runtime lifecycle pressure if
    agent cleanup regresses, so fresh proof should keep attaching the saved
    `platform-health.json` evidence

Use it together with:

- `evals/samples/README.md`
- `docs/issue-drafts/builtin-local-research-skills.md`
- `docs/issue-drafts/browser-execution-model-spike.md`
- `docs/issue-drafts/live-search-contract-spike.md`
- `docs/issue-drafts/pptx-generation-path-decision.md`
- `scripts/evals/run_live_benchmark.py`
- `scripts/evals/runners/live_local_chat.py`
- `scripts/evals/runners/live_keeper_session.py`
- `server/tests/test_runtime/test_eval_harness.py`

## 1. Summary

- Problem: the benchmark suite now measures richer real OpenHive behavior, but
  several benchmark ideas requested by operators and maintainers still map to
  product surfaces OpenHive does not yet expose end to end.
- Desired outcome: close the remaining browser, live-search, and
  presentation-generation benchmark gaps truthfully by shipping the missing
  runtime surfaces first, then benchmarking them through repo-native eval
  flows.
- Primary users and roles affected:
  - benchmark maintainers
  - backend runtime maintainers
  - product and operator teams evaluating Scout and Keeper capability claims
- Assumptions:
  - benchmark packs must keep evaluating real OpenHive runtime behavior, not
    Codex-only capabilities
  - local HTML inspection, local workspace search, and local PPTX reading are
    already useful benchmarked surfaces, but they are not substitutes for
    browser automation, live internet search, or PPTX generation
  - upstream skill repos such as `anthropics/skills` and
    `openai/skills/.curated` may inform implementation details, but OpenHive
    must adapt them to its own governed runtime, tool contracts, and proof
    semantics
- Non-goals:
  - claiming the current benchmark suite already covers remote browsing, live
    search, or slide generation
  - adding fuzzy judges to mask stale state or missing runtime capability
  - introducing a parallel benchmark harness outside the existing OpenHive eval
    flows

## 2. Classification

- Goal: close the remaining benchmark-surface gaps without overstating product
  truth.
- Initiative: truthful benchmark surface expansion for Scout, Keeper, and
  sandbox-backed artifact workflows.
- Epic(s):
  - runtime stability hardening for repeated live benchmark runs
  - real browser automation surface for Scout and Keeper
  - real live search surface for Scout and Keeper
  - real presentation-generation surface for artifact workflows and, if later
    justified, Scout and Keeper
  - benchmark-pack expansion only after each runtime surface exists
- Existing backlog and evidence references:
  - `docs/issue-drafts/builtin-local-research-skills.md`
  - `evals/samples/README.md`
  - `.artifacts/evals/gaia-gaia-tool-use/20260423T134908.452475+0000-gaia-gaia-tool-use-gaia-tooluse-v11-builtin-local-research-reset`
  - `.artifacts/evals/keeper-web-keeper-web-tool-use/20260423T135247.032342+0000-keeper-web-keeper-web-tool-use-keeper-tooluse-v13-builtin-local-research-reset`
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260423T141537.875260+0000-terminal-bench-terminal-bench-artifact-workflows-artifact-workflow-v7-reset`

For each major item, classify as one of:

- story
- enabler
- bug
- spike

## 3. OpenHive Surfaces Affected

- Backend and runtime:
  - `server/hive/agent/`
  - `server/hive/agent/tools/`
  - `server/hive/skills/`
  - `server/skills/`
- Dashboard:
  - only if a new browser or search operator flow needs explicit session setup
    or operator controls
- Shared contracts:
  - typed tool schemas if new browser or search tools become first-class agent
    surfaces
- Kubernetes and deploy:
  - none for initial design, but real browser execution may require sandbox or
    container-runtime support
- Docs and protocol:
  - `docs/issue-drafts/`
  - `evals/samples/README.md`
  - release or acceptance docs if product claims change
- Public surfaces:
  - any future docs that describe agent browser, search, or PPTX workflows
- External dependencies and environment:
  - sandbox runtime for artifact-backed execution
  - possible browser engine dependency for governed automation
  - possible search-provider integration or internal retrieval backend

## 4. Scope Breakdown By Epic

### Epic: Live Benchmark Runtime Stability Hardening

- Type: bug
- Current status: `partially_done`
- Why it exists: repeated live benchmark runs can still accumulate lifecycle
  pressure and expose agent-pool cleanup regressions before the missing product
  surfaces are even attempted.
- In scope:
  - deterministic cleanup between live benchmark runs
  - explicit runtime proof for repeated GAIA, Keeper, and artifact-workflow
    slices in one backend session
  - preserving current stale-state normalization guarantees
- Out of scope:
  - new benchmark capabilities
  - weakening pass conditions to tolerate leaked runtime state
- Dependencies:
  - `AgentPool` lifecycle and session cleanup behavior
  - current benchmark reset logic in `scripts/evals/run_live_benchmark.py`
- Risks:
  - overfitting cleanup to one local environment
  - masking real leaks with forced process restarts
- Proof level required: `live_proven`
- Current truth and evidence already available:
  - current benchmark packs pass when the backend is healthy and benchmark
    reset logic runs
  - the live harness already resets Keeper benchmark-specific skills and can
    normalize room skill assignments and sample workspaces
- Missing proof still required:
  - repeated-run proof without manual backend restarts becoming the normal
    operator practice

#### Bug: Repeated live eval runs can saturate or pressure runtime lifecycle

- Expected: multiple live benchmark slices can run back to back with agent
  cleanup returning the runtime to a healthy idle state.
- Actual: stacked runs can still require a backend restart when lifecycle
  cleanup regresses or long-lived sessions accumulate.
- Repro and trigger:
  - run multiple live GAIA, Keeper, and sandbox slices sequentially against one
    backend and watch health or active-agent state after completion
- Likely root cause:
  - incomplete post-run cleanup across session, room, or agent-pool state
- Fix direction:
  - instrument cleanup paths, add targeted regression tests, and prove repeated
    live runs without manual intervention
- Regression test needed: yes
- Proof level required: `live_proven`
- Status: `open`

### Epic: Real Browser Automation Surface

- Type: enabler
- Current status: `partially_done`
- Why it exists: local HTML reading is now benchmarked, but operators still
  request truthful coverage for multi-step page navigation and interaction.
- In scope:
  - a real governed browser execution surface exposed to Scout and Keeper
  - typed tool contracts for navigation, DOM inspection, and bounded
    interaction
  - deterministic local benchmark fixtures for browser flows after the runtime
    surface exists
- Out of scope:
  - calling local HTML reading "browser automation"
  - unrestricted browsing against arbitrary external sites without governance
  - benchmark cases before the real runtime surface exists
- Dependencies:
  - runtime governance model for browser sessions
  - sandbox or container support for browser execution
  - typed tool registry integration
- Risks:
  - turning browser execution into an ungoverned arbitrary code channel
  - under-specifying session lifecycle and cleanup
  - overclaiming a local deterministic fixture as proof of internet browsing
- Proof level required: `live_proven`
- Current truth and evidence already available:
  - builtin HTML reading proves read-only local page inspection through today’s
    skill contract
  - Keeper now has a governed local browser tool surface with deterministic
    fixture proof under:
    - `.artifacts/evals/keeper-web-browser-tool-use/20260426T011518.190926+0000-keeper-web-browser-tool-use-bgap03-browser-local-proof-clean`
- Missing proof still required:
  - optional later proof for broader web access if policy allows it

#### Spike: Browser execution model and governance

- Unknown:
  - whether browser execution should land as a first-class governed tool, a
    sandbox-backed service, or a tightly scoped bridge exposed through existing
    tool surfaces
- Question to answer:
  - what is the minimal architecture that adds truthful browser navigation and
    interaction without breaking OpenHive’s runtime and security boundaries
- Timebox: one implementation-focused design slice
- Output expected:
  - an architecture note with lifecycle, credential, cleanup, and audit rules
  - a minimal contract proposal for browser actions and return payloads
- Follow-up decision:
  - approve or reject a browser MVP implementation lane
- Exit criteria:
  - the repo has a written design with explicit boundaries and proof targets

#### Enabler: Browser tool contract and backend

- Purpose: add a real runtime surface for navigation, DOM extraction, and
  bounded interaction.
- Why needed: benchmarks should only expand after Scout and Keeper can use a
  truthful browser capability through the actual runtime.
- Done when:
  - a governed browser tool surface is registered for the intended agent roles
  - typed inputs and outputs are documented and tested
  - cleanup and audit behavior are explicit
- Likely files and surfaces:
  - `server/hive/agent/tools/`
  - `server/hive/agent/config.py`
  - runtime support under `server/hive/` or sandbox-backed execution helpers
- Proof level required: `tested`
- Status: `closed`

### Epic: Real Live Search Surface

- Type: enabler
- Current status: `partially_done`
- Why it exists: seeded workspace search is now benchmarked, but the product
  still lacks a real Scout or Keeper live-search path with typed provenance.
- In scope:
  - a real search surface with typed citations and provider metadata
  - deterministic local or mocked proof that preserves result-shape semantics
  - live benchmark expansion only after the runtime surface is real
- Out of scope:
  - calling local corpus search "web search"
  - ad hoc network access from skill scripts without governance
  - prompts whose answers depend on external freshness before a real search tool
    exists
- Dependencies:
  - a governed provider or backend interface
  - source attribution and error semantics
  - policy for network use
- Risks:
  - provider instability leaking into core benchmark determinism
  - missing provenance fields making evaluation ambiguous
  - silent fallback to model memory
- Current truth and evidence already available:
  - Scout now has a governed first-class `search_live` surface with saved
    provider-backed proof under:
    - `.artifacts/evals/gaia-live-search-provider-proof/20260426T050538.016753+0000-gaia-live-search-provider-proof-bgap05-search-provider-proof-clean`
  - deterministic fixture-backed proof is also available when the backend
    itself is launched in fixture mode
- Missing proof still required:
  - optional broader role parity if Keeper later needs the same live-search
    surface
- Proof level required: `live_proven`

#### Spike: Search backend and contract

- Unknown:
  - whether OpenHive should back search through a provider API, an internal
    search service, or a governed adapter abstraction that supports both
- Question to answer:
  - what typed contract preserves provenance and supports deterministic testing
    while still allowing real live search in supported environments
- Timebox: one design slice
- Output expected:
  - contract proposal with result ordering, citations, and failure semantics
  - proof plan distinguishing deterministic test mode from live-provider proof
- Follow-up decision:
  - choose the first supported backend and the benchmark gating rules
- Exit criteria:
  - maintainers can implement one backend without ambiguity about contract or
    proof semantics

#### Enabler: Search tool with typed attribution

- Purpose: expose real search behavior to Scout and Keeper without routing
  through unguided skill subprocesses.
- Why needed: the benchmark suite should only claim search coverage once the
  product can execute a genuine search workflow end to end.
- Done when:
  - the runtime exposes a typed search surface
  - results carry source title, URL or canonical identifier, and snippet fields
  - deterministic tests prove contract behavior without relying on freshness
- Likely files and surfaces:
  - `server/hive/agent/tools/`
  - provider or adapter code under `server/hive/`
  - benchmark judges and runner plumbing
- Proof level required: `tested`
- Status: `closed`

### Epic: Real Presentation Generation Surface

- Type: story
- Current status: `blocked`
- Why it exists: local PPTX reading is already benchmarked, but maintainers
  still need a truthful path for generating presentation artifacts.
- In scope:
  - deciding whether PPTX generation belongs in sandbox-backed artifact
    workflows, Scout or Keeper tooling, or both
  - a real end-to-end generation path that writes artifacts through supported
    runtime channels
  - deterministic validation for generated PPTX outputs
- Out of scope:
  - calling PPTX reading "presentation generation"
  - introducing skill-side ad hoc file writes that bypass the governed runtime
  - external browser-to-slide automation claims without product support
- Dependencies:
  - artifact execution path and writable workspace policy
  - chosen PPTX library or renderer
  - deterministic output validation
- Risks:
  - binary-output flakiness
  - coupling presentation generation to the wrong runtime surface
  - choosing a skill contract that cannot manage file outputs safely
- Proof level required: `live_proven`
- Current truth and evidence already available:
  - sandbox-backed artifact workflows can already judge file outputs
  - local PPTX reading is real and benchmarked through builtin skills
  - no current Scout or Keeper product surface generates PPTX end to end
- Missing proof still required:
  - an approved architecture for PPTX creation
  - deterministic validator support
  - at least one real benchmark slice using the chosen path

#### Spike: PPTX generation execution path

- Unknown:
  - whether PPTX generation should be scoped to sandbox-backed artifact
    workflows first, or whether Scout and Keeper need a separate first-class
    runtime surface
- Question to answer:
  - what is the minimal truthful path that lets OpenHive generate PPTX artifacts
    while preserving workspace and governance rules
- Timebox: one design slice
- Output expected:
  - a written decision record naming the preferred execution path
  - fixture and validator requirements for deterministic proof
- Follow-up decision:
  - implement sandbox-first PPTX generation or explicitly defer it
- Exit criteria:
  - there is no ambiguity about where PPTX generation should live

#### Story: Artifact-backed presentation generation benchmark

- As a benchmark maintainer:
  - I want a real PPTX-generation workflow through a supported runtime path
  - So that presentation deliverables can be evaluated without overclaiming
    current Scout or Keeper capabilities
- Acceptance criteria:
  - the chosen runtime path can produce a PPTX artifact deterministically
  - validation checks the generated deck contents or extracted slide text
  - benchmark docs state whether the capability is sandbox-only or also exposed
    to Scout or Keeper
- Proof level required: `live_proven`
- Status: `blocked`

### Epic: Benchmark Pack Expansion After Surface Availability

- Type: story
- Current status: `partially_done`
- Why it exists: benchmark gaps should close only after the underlying product
  surfaces are real and proven.
- In scope:
  - new benchmark slices for browser, live search, and PPTX generation once the
    runtime supports them
  - docs updates that distinguish local deterministic proof from broader live
    product proof
- Out of scope:
  - placeholder benchmark prompts for missing capabilities
  - inflating current benchmark coverage claims
- Dependencies:
  - the earlier epics in this document
- Risks:
  - premature benchmark authoring that forces fuzzy judges
  - confusion between sandbox artifact workflows and Scout or Keeper tool use
- Proof level required: `live_proven`
- Current truth and evidence already available:
  - GAIA, Keeper, and artifact-workflow benchmark slices are green for their
    current supported surfaces
  - browser and live-search benchmark packs now carry saved proof for their
    shipped governed surfaces
- Missing proof still required:
  - updated packs, judges, and live artifact evidence for any future broader
    browser or Scout/Keeper PPTX-generation surfaces

#### Story: Add browser, search, and PPT benchmarks only after runtime proof

- As a benchmark maintainer:
  - I want benchmark expansion to trail real runtime delivery
  - So that reports remain truthful and deterministic
- Acceptance criteria:
  - each new benchmark slice names the exact runtime path it measures
  - each slice includes state-reset logic where needed
  - each slice has saved live proof artifacts before it is treated as green
- Proof level required: `live_proven`
- Status: `blocked`

## 5. Validation Plan

### Unit and Contract

- Verify:
  - new tool or execution contracts for browser, search, or PPTX generation
    have typed inputs, outputs, and failure cases
  - deterministic validators exist for any new artifact outputs
- Minimum pass condition:
  - targeted pytest coverage passes for the new surfaces and eval harness paths
- Required for done: yes

### Integration

- Verify:
  - the runtime can expose the new surface through the intended Scout, Keeper,
    or sandbox path
  - cleanup logic returns the runtime to a healthy idle state after repeated
    runs
- Minimum pass condition:
  - targeted integration tests pass and health-state assertions stay stable
- Required for done: yes

### E2E and Operator Workflow

- Verify:
  - one real benchmark slice exists per newly delivered surface
  - prompts explicitly require tool usage and forbid stale-memory shortcuts
- Minimum pass condition:
  - each slice passes green with saved artifacts
- Required for done: yes

### Smoke, Deployment, and Live Proof

- Verify:
  - docs continue to distinguish:
    - local HTML inspection from remote browser automation
    - local workspace search from live web search
    - PPTX reading from PPTX generation
- Minimum pass condition:
  - issue drafts, sample docs, and any user-facing docs are consistent
- Required for done: yes
- Environment-gated items:
  - live web-search proof may remain `blocked_by_environment` until a supported
    provider and network policy are available

## 6. Definition Of Done

- Source done means:
  - the runtime surface exists in source with typed contracts and docs
- Tested done means:
  - targeted automated validation passes and deterministic validators exist for
    benchmarked behavior
- Live proven means:
  - a fresh repo-native benchmark slice passes against the real runtime with
    saved artifact evidence
- Still blocked if:
  - the benchmark idea depends on a capability OpenHive still does not expose
    end to end

## 7. Recommended Delivery Order

1. Harden repeated-run runtime cleanup and prove stable live benchmark reuse.
2. Decide and implement the browser execution model, then add a deterministic
   browser benchmark slice.
3. Decide and implement the search contract with typed attribution, then add a
   deterministic search benchmark slice.
4. Decide the PPTX-generation execution path, implement it, and add an
   artifact-backed presentation benchmark slice.
5. Update docs and benchmark reports only after each surface is real and
   proven.

Parallel-safe items:

- browser and search design spikes can run in parallel
- PPTX-generation design can begin once the artifact-workflow execution
  boundary is agreed
- doc updates can track each implemented phase

Must stay serial:

- runtime surface design before benchmark authoring
- contract tests before live benchmark proof
- repeated-run stability hardening before stacking new live benchmark slices

Do not start until:

- maintainers agree that benchmark packs must remain truthful to product
  reality and that upstream skills are reference input, not product truth

## 8. Ticketization

- Initiative: Benchmark Surface Gap Closure
  - Epic: Live Benchmark Runtime Stability Hardening
    - Bug: repeated live eval runs can saturate or pressure runtime lifecycle
  - Epic: Real Browser Automation Surface
    - Spike: browser execution model and governance
    - Enabler: browser tool contract and backend
  - Epic: Real Live Search Surface
    - Spike: search backend and contract
    - Enabler: search tool with typed attribution
  - Epic: Real Presentation Generation Surface
    - Spike: PPTX generation execution path
    - Story: artifact-backed presentation generation benchmark
  - Epic: Benchmark Pack Expansion After Surface Availability
    - Story: add browser, search, and PPT benchmarks only after runtime proof

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - browser execution and live search would cross stronger runtime, network,
    and provenance boundaries than the current builtin local research skills
- Secret handling:
  - browser or search providers must not leak credentials through prompts,
    traces, or benchmark fixtures
- Workspace and filesystem boundaries:
  - generated presentation artifacts must stay inside the supported runtime
    workspace or benchmark workspace materialization flow
- Provider or network assumptions:
  - live search cannot be benchmarked truthfully until the runtime has a
    governed provider path and the environment policy is explicit
- Places people may overclaim completion:
  - equating local HTML reading with browser automation
  - equating local corpus search with internet search
  - equating PPTX reading with PPTX generation
- Docs that must change if behavior changes:
  - `evals/samples/README.md`
  - any future release or public-context docs that describe supported runtime
    surfaces
