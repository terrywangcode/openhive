# Benchmark Surface Gap Closure Tickets

This document turns the remaining benchmark-surface gaps into issue-ready
implementation slices for `openhive`.

Use it together with:

- `docs/issue-drafts/benchmark-surface-gap-closure.md`
- `docs/issue-drafts/benchmark-surface-gap-closure-implementation-draft.md`
- `evals/samples/README.md`

## OH-BGAP-01 - Harden repeated live benchmark cleanup and idle-state proof

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:agent-runtime`
  - `area:evals`
  - `type:bug`
  - `P0`

Summary:

Make repeated GAIA, Keeper, and artifact-workflow live benchmark runs complete
without normalizing manual backend restarts as part of the workflow.

Problem:

- the benchmark suite now runs richer multi-step flows, but stacked live runs
  can still expose runtime lifecycle pressure when cleanup regresses
- later browser or search features would amplify that pressure if the baseline
  remains soft

Scope:

- instrument or tighten post-run cleanup for live benchmark sessions
- add or extend regression coverage for idle-state recovery
- preserve current state-reset behavior for Keeper skills, Local Chat room
  skills, and sample workspaces
- save or expose enough health evidence to prove post-run cleanup

Acceptance criteria:

- repeated live benchmark slices can run back to back without treating backend
  restart as the normal operator path
- runtime health returns to idle after each slice
- targeted regression tests cover the cleanup path
- no benchmark judge is weakened to hide leaked state
- latest live proof:
  - `.artifacts/evals/gaia-gaia-smoke/20260424T031357.958699+0000-gaia-gaia-smoke-bgap01-gaia-clean-a`
  - `.artifacts/evals/keeper-web-keeper-web-smoke/20260424T031953.213307+0000-keeper-web-keeper-web-smoke-bgap01-keeper-clean-a`
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T032220.795295+0000-terminal-bench-terminal-bench-artifact-workflows-bgap01-artifact-clean-a`

Depends on:

- none

Blocks:

- OH-BGAP-03
- OH-BGAP-05
- OH-BGAP-07

Current status:

- `closed`

## OH-BGAP-02 - Write the browser execution model and governance spike

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:agent-runtime`
  - `area:tools`
  - `type:spike`
  - `P0`

Summary:

Decide how OpenHive should expose a truthful browser capability without turning
it into an ungoverned skill or arbitrary execution channel.

Problem:

- local HTML inspection is already benchmarked, but OpenHive still has no real
  remote navigation or interaction surface for Scout or Keeper
- without a written model, benchmark ideas keep drifting toward fake coverage

Scope:

- evaluate first-class tool, sandbox-backed backend, and other narrow runtime
  boundary options
- define MVP browser actions and typed return payloads
- document session lifecycle, cleanup, audit, and secret-handling rules
- explicitly state why builtin HTML-reading skills are not sufficient

Acceptance criteria:

- the repo contains a written design note or issue draft for the browser MVP
- the design names the execution boundary, session model, and audit rules
- the design identifies the narrowest deterministic benchmark proof path
- the design states what remains out of scope for the MVP
- current repo-local design note:
  - `docs/issue-drafts/browser-execution-model-spike.md`

Depends on:

- none

Blocks:

- OH-BGAP-03

## OH-BGAP-03 - Implement a governed browser tool MVP and deterministic benchmark

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:agent-runtime`
  - `area:tools`
  - `area:evals`
  - `type:feature`
  - `P1`

Summary:

Ship the smallest real browser capability OpenHive can benchmark honestly.

Problem:

- benchmark packs cannot truthfully cover browser workflows until the runtime
  exposes a real browser surface

Scope:

- implement the approved browser MVP contract
- register the new surface for the intended agent roles
- add deterministic local browser fixtures and benchmark cases
- add contract and cleanup tests
- update benchmark docs to describe the scope precisely

Acceptance criteria:

- Scout or Keeper can use the new browser surface through the real runtime
- typed inputs, outputs, and failure semantics are covered by tests
- deterministic local benchmark cases pass green with saved artifacts
- docs distinguish local deterministic browser proof from broader internet proof
- detailed implementation spec:
  - `docs/issue-drafts/browser-tool-mvp-implementation-spec.md`
- implementation checklist:
  - `docs/issue-drafts/browser-tool-mvp-implementation-checklist.md`
- file-by-file plan:
  - `docs/issue-drafts/browser-tool-mvp-file-plan.md`

Depends on:

- OH-BGAP-01
- OH-BGAP-02

Blocks:

- OH-BGAP-08

## OH-BGAP-04 - Write the live-search contract and backend spike

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:agent-runtime`
  - `area:tools`
  - `type:spike`
  - `P0`

Summary:

Choose the first truthful live-search architecture for Scout and Keeper.

Problem:

- local workspace search is already benchmarked, but OpenHive still lacks a
  real live-search path with typed provenance

Scope:

- define the first supported search backend model
- specify typed result fields and failure semantics
- separate deterministic contract proof from live-provider proof
- document network-policy assumptions and provenance requirements

Acceptance criteria:

- the repo contains a written search contract proposal
- the contract includes source attribution and ordering semantics
- the proposal names how deterministic tests will preserve contract semantics
- the proposal states what environments are required for live proof
- current repo-local design note:
  - `docs/issue-drafts/live-search-contract-spike.md`

Depends on:

- none

Blocks:

- OH-BGAP-05

## OH-BGAP-05 - Implement a typed search surface and benchmark-safe proof flow

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:agent-runtime`
  - `area:tools`
  - `area:evals`
  - `type:feature`
  - `P1`

Summary:

Ship a real search capability with typed provenance and benchmark it without
letting model memory substitute for search execution.

Problem:

- benchmark packs cannot truthfully cover live search until the runtime exposes
  a real search surface

Scope:

- implement the first supported search backend and contract
- add deterministic contract tests and benchmark cases
- ensure prompts require actual search-tool use
- update judges or runner plumbing only as needed to validate the real contract

Acceptance criteria:

- Scout or Keeper can invoke the search surface through the real runtime
- result payloads include stable provenance fields
- deterministic tests cover result-shape semantics without depending on live
  freshness
- live proof is saved or explicitly marked `blocked_by_environment`
- detailed implementation spec:
  - `docs/issue-drafts/live-search-tool-mvp-implementation-spec.md`
- implementation checklist:
  - `docs/issue-drafts/live-search-tool-mvp-implementation-checklist.md`
- file-by-file plan:
  - `docs/issue-drafts/live-search-tool-mvp-file-plan.md`
- latest live proof:
  - `.artifacts/evals/gaia-live-search-provider-proof/20260426T050538.016753+0000-gaia-live-search-provider-proof-bgap05-search-provider-proof-clean`
  - `.artifacts/evals/gaia-live-search-provider-proof/20260426T050538.016753+0000-gaia-live-search-provider-proof-bgap05-search-provider-proof-clean/platform-health.json`
  - `.artifacts/evals/gaia-live-search-provider-proof/20260426T074454.525534+0000-gaia-live-search-provider-proof-bgap05-search-provider-proof-clean-8090`
  - `.artifacts/evals/gaia-live-search-provider-proof/20260426T074454.525534+0000-gaia-live-search-provider-proof-bgap05-search-provider-proof-clean-8090/platform-health.json`

Depends on:

- OH-BGAP-01
- OH-BGAP-04

Blocks:

- OH-BGAP-08

Current status:

- `closed`
- latest live proof:
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows-pptx-only/20260424T065113.032315+0000-terminal-bench-terminal-bench-artifact-workflows-pptx-only-bgap07-artifact-pptx-only-isolated-pair`
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair`

## OH-BGAP-06 - Decide the PPTX-generation execution path

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:evals`
  - `area:artifacts`
  - `type:spike`
  - `P1`

Summary:

Decide where PPTX generation belongs in OpenHive before adding any benchmark
coverage for it.

Problem:

- local PPTX reading is already real, but there is still no truthful
  presentation-generation path to benchmark
- forcing binary output generation into the wrong runtime surface would create
  long-term drift

Scope:

- compare sandbox-backed artifact generation with any proposed Scout or Keeper
  wrapper path
- define validator expectations for deterministic PPTX proof
- explicitly document why PPTX reading does not satisfy the generation gap

Acceptance criteria:

- the repo contains a written decision record for the first supported PPTX
  generation path
- the decision names validator strategy and workspace boundaries
- the decision states whether Scout or Keeper exposure is deferred
- current repo-local decision note:
  - `docs/issue-drafts/pptx-generation-path-decision.md`

Depends on:

- none

Blocks:

- OH-BGAP-07

## OH-BGAP-07 - Add sandbox-backed PPTX-generation benchmark coverage

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:evals`
  - `area:artifacts`
  - `type:feature`
  - `P1`

Summary:

Add one real presentation-generation benchmark slice through the supported
artifact workflow path.

Problem:

- the benchmark suite still cannot measure generated presentation deliverables
  through a real OpenHive path

Scope:

- create deterministic PPTX-generation sample workspace seeds if needed
- implement or reuse a validator that checks deck contents deterministically
- add one benchmark slice and the related docs
- keep the capability claim scoped to the actual runtime path

Acceptance criteria:

- at least one real benchmark run produces a deterministic PPTX artifact
- validator checks pass on the resulting deck
- docs state whether the capability is sandbox-only or exposed more broadly
- current green benchmark baselines remain preserved

Depends on:

- OH-BGAP-01
- OH-BGAP-06

Blocks:

- OH-BGAP-08

Current status:

- `closed`
- latest live proof:
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows-pptx-only/20260424T065113.032315+0000-terminal-bench-terminal-bench-artifact-workflows-pptx-only-bgap07-artifact-pptx-only-isolated-pair`
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair`

## OH-BGAP-08 - Expand benchmark packs only after the new surfaces are proven

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:evals`
  - `area:docs`
  - `type:feature`
  - `P1`

Summary:

Update benchmark packs, reports, and docs only after browser, search, or PPTX
generation surfaces are real and validated.

Problem:

- it is easy to overclaim benchmark coverage once partial runtime work exists
- benchmark docs need one final consolidation pass after the new surfaces land

Scope:

- add benchmark slices only for shipped runtime capabilities
- preserve determinism and explicit stale-state reset
- update benchmark sample docs and any product-facing wording as needed
- attach live artifact paths for the new slices

Acceptance criteria:

- every new benchmark slice names the exact runtime path it measures
- saved live proof exists for each new slice before it is treated as green
- docs separate local deterministic proof from broader live capability claims
- no placeholder or fake-capability benchmark cases remain

Depends on:

- any shipped subset of:
  - OH-BGAP-03
  - OH-BGAP-05
  - OH-BGAP-07

Blocks:

- none

Current status:

- `closed` for the shipped `OH-BGAP-03`, `OH-BGAP-05`, and `OH-BGAP-07`
  subsets within their current truthful boundaries
- current consolidation proof:
  - `evals/samples/README.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-implementation-draft.md`
  - `.artifacts/evals/keeper-web-browser-tool-use/20260426T072016.868453+0000-keeper-web-browser-tool-use-bgap08-browser-audit-proof`
  - `.artifacts/evals/gaia-live-search-tool-use/20260426T073203.994406+0000-gaia-live-search-tool-use-bgap08-search-fixture-audit-proof-clean`
  - `.artifacts/evals/gaia-live-search-provider-proof/20260426T050538.016753+0000-gaia-live-search-provider-proof-bgap05-search-provider-proof-clean`
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair`

## OH-BGAP-09 - Add a dogfooding core-loop benchmark pack for OpenHive-on-OpenHive coverage

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:agent-runtime`
  - `area:evals`
  - `type:hardening`
  - `P1`
  - `release-impact`

Summary:

Add one stable offline benchmark pack that truthfully measures the minimum
OpenHive-on-OpenHive control loop instead of treating narrow scenario tests as
dogfooding coverage.

Problem:

- the release plan treats "Scenario 6: Dogfooding week" as a functional gate
- the benchmark harness does not measure that path today
- `openhive-agent-scenarios` remains intentionally narrow and does not say
  enough about the internal OpenHive-on-OpenHive operating loop
- the checked-in dogfooding-themed acceptance test is still narrower than the
  full Monday-to-Sunday contract described in `docs/dogfooding-test-scenario.md`

Scope:

- add a new stable offline pack named `openhive-dogfooding-core`
- back it with one new deterministic acceptance file and a versioned JSONL
  dataset
- benchmark only the smallest truthful dogfooding loop, not the full week
- include the new pack in the repo-native benchmark suite and trend report
- update eval docs so the boundary between narrow scenarios, dogfooding-core,
  and the full dogfooding-week contract is explicit

Acceptance criteria:

- new files exist:
  - `server/tests/test_acceptance/test_scenario_dogfooding_core.py`
  - `evals/datasets/openhive_dogfooding_core_v1.jsonl`
  - `evals/packs/openhive-dogfooding-core.json`
- the new acceptance file seeds one shared `openhive-internal` topology
  derived from `docs/dogfooding-test-scenario.md`
- the pack includes the minimum truthful case set:
  - health and planning handoff
  - issue triage plus idempotency
  - signal-to-dev-task repair loop
  - delegation plus skill-upgrade evolution
- the new pack runs green through:
  - `python3 scripts/evals/run.py --pack evals/packs/openhive-dogfooding-core.json`
- `scripts/evals/run_benchmark_suite.py` includes the new pack in its stable
  offline set
- `scripts/evals/report_benchmark_trends.py` includes the new pack in the
  stable snapshot
- docs distinguish:
  - `openhive-agent-scenarios` as the narrow scenario regression pack
  - `openhive-dogfooding-core` as the smallest truthful OpenHive-on-OpenHive
    benchmark slice
  - the full documented dogfooding week as broader than this benchmark
- current issue-shaping source:
  - `docs/issue-drafts/dogfooding-core-benchmark-slice.md`
- implementation SPEC set:
  - `docs/issue-drafts/dogfooding-core-benchmark-implementation-spec.md`
  - `docs/issue-drafts/dogfooding-core-benchmark-implementation-checklist.md`
  - `docs/issue-drafts/dogfooding-core-benchmark-file-plan.md`

Depends on:

- none

Blocks:

- none

Current status:

- `open`

## Recommended Order

1. OH-BGAP-01
2. OH-BGAP-02 and OH-BGAP-04
3. OH-BGAP-06
4. OH-BGAP-03 and OH-BGAP-05
5. OH-BGAP-07
6. OH-BGAP-08
7. OH-BGAP-09

## Notes For Triage

- Treat upstream skill repos only as reference material for implementation
  ideas. Do not use them as proof that OpenHive already supports browser, live
  search, or PPTX generation.
- Preserve the current truthful line:
  - local HTML inspection is implemented
  - local workspace search is implemented
  - local PPTX reading is implemented
  - governed local deterministic Keeper browser automation is implemented
  - governed Scout live search is implemented
  - sandbox-backed artifact-workflow PPTX generation is implemented
  - unrestricted external browser automation remains a separate future gap
  - Scout and Keeper still do not have a first-class PPTX-generation surface
