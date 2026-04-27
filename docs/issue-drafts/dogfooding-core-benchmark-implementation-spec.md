# Structural Spec: OH-BGAP-09 Dogfooding Core Benchmark Pack

## 1. Summary

- Problem:
  - the release plan treats dogfooding week as a functional gate, but the
    benchmark harness does not measure any truthful OpenHive-on-OpenHive slice
    today
  - `openhive-agent-scenarios` only covers narrow scenario regressions such as
    memory persistence, Scout issue triage, and sandbox approval branches
  - the existing `test_scenario_dogfooding_week.py` file is a partial
    dogfooding-themed acceptance test and still does not match the full
    Monday-to-Sunday contract in `docs/dogfooding-test-scenario.md`
  - the benchmark suite and trend report treat `openhive-agent-scenarios` as
    the only stable OpenHive scenario pack, so current benchmark reports say
    nothing about dogfooding readiness
- Desired outcome:
  - add one stable offline benchmark pack named `openhive-dogfooding-core`
  - back it with a deterministic acceptance path that proves the minimum
    truthful internal operating loop across Queen, Keeper, and Scouts
  - update the suite, trend report, and docs so the boundary between narrow
    scenarios, dogfooding-core, and the full dogfooding-week contract is
    explicit
- Primary users/roles affected:
  - backend/runtime maintainers
  - eval maintainers
  - maintainers using benchmark trend reports for release readiness
- Assumptions:
  - `HiveAgent` remains the only agent runtime
  - the first benchmarkable dogfooding slice should stay deterministic and
    offline
  - the current `test_scenario_dogfooding_week.py` remains as historical and
    partial acceptance coverage unless its logic is explicitly copied or split
    into the new deterministic core path
  - the stable benchmark suite can include more than one repo-native offline
    pack without weakening current external benchmark reporting
- Non-goals:
  - claiming full coverage of the 20-step dogfooding-week contract
  - adding live dashboard or live sandbox proof for the first slice
  - folding every branch from `docs/dogfooding-test-scenario.md` into one
    large acceptance test immediately
  - replacing `openhive-agent-scenarios` with a broader pack

## 2. Classification

- Goal:
  - close the dogfooding benchmark coverage gap without overclaiming the
    broader release-only week-long scenario
- Initiative:
  - benchmark surface hardening for repo-native OpenHive proof
- Epic(s):
  - Epic A: deterministic dogfooding-core acceptance path
  - Epic B: dogfooding-core benchmark pack wiring
  - Epic C: suite/report/docs truth alignment
- Existing backlog / issue / protocol references:
  - `docs/issue-drafts/dogfooding-core-benchmark-slice.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`
  - `docs/dogfooding-test-scenario.md`
  - `docs/release-acceptance-test-plan.md`
  - `docs/evaluation-harness.md`
  - `evals/README.md`

Major item types in this spec:

- story:
  - prove one truthful internal operating loop across Queen, Keeper, and
    Scouts
  - expose that loop as a stable offline benchmark pack and trend-report input
- enabler:
  - deterministic shared topology fixture
  - multi-step acceptance path with carried state
  - benchmark suite multi-pack offline support
  - doc and trend alignment
- bug:
  - current benchmark suite omission of dogfooding-core coverage
  - current trend defaults omitting any dogfooding-specific stable pack
- spike:
  - none required before implementation; the gap is known and already scoped

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/tests/test_acceptance/`
  - existing acceptance helpers under `server/tests/test_acceptance/conftest.py`
- Eval harness:
  - `evals/datasets/`
  - `evals/packs/`
  - `scripts/evals/run_benchmark_suite.py`
  - `scripts/evals/report_benchmark_trends.py`
  - `server/tests/test_runtime/test_eval_harness.py`
- Repo workflow/docs:
  - `docs/evaluation-harness.md`
  - `evals/README.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`
  - `Makefile`
- Dashboard:
  - none required for the first deterministic slice
- Shared contracts:
  - none required for the first deterministic slice
- Kubernetes/deploy:
  - none required
- External dependencies / environment:
  - no live credentials or running services required for the first slice

## 4. Scope Breakdown By Epic

### Epic A: Deterministic dogfooding-core acceptance path

- Type:
  - feature epic
- Current status:
  - `open`
- Why it exists:
  - the repo needs one deterministic acceptance path that actually proves an
    internal OpenHive operating loop rather than isolated tool primitives
- In scope:
  - shared `openhive-internal` seeded topology
  - Queen health check plus Keeper planning handoff
  - Scout issue triage plus duplicate suppression
  - Keeper signal-to-dev-task repair loop
  - one delegation path plus one skill-evolution path
  - assertions on state carryover across the sequence
- Out of scope:
  - the full weekday-by-weekday dogfooding-week contract
  - live operator proof
  - customer-health and incident branches unless they are needed for the
    minimum truthful loop
- Dependencies:
  - existing acceptance helpers and role/tool coverage already present under
    `server/tests/test_acceptance/`
- Risks:
  - creating a second oversized dogfooding test that drifts from the scoped
    benchmark purpose
  - reusing partial helpers in ways that hide missing state handoff
  - accidentally encoding business-specific logic in core runtime instead of
    deterministic test fixtures
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - Queen tool coverage exists
  - Keeper dev-task, feedback evolution, and skill-lifecycle acceptance
    coverage exists
  - Scout issue triage coverage exists
  - delegation tool coverage exists
  - a partial dogfooding-themed acceptance file already exists
- Missing proof still required:
  - one deterministic acceptance path that carries real state across these
    subflows in one benchmarkable slice

#### Stories

##### Story: Seed one shared internal OpenHive project for benchmarkable dogfooding

- As a benchmark maintainer:
  - I want one shared deterministic `openhive-internal` topology
  - So that the dogfooding-core benchmark proves a coherent internal operating
    loop instead of isolated one-off fixtures
- Acceptance criteria:
  - one fixture shape creates Queen, Keeper, and the minimum required Scouts
  - the seeded filesystem mirrors the intended project-local runtime shape
  - the seeded DB and workspace state are sufficient for issue triage,
    planning, dev task review, delegation, and skill evolution
  - the fixture remains deterministic and service-free
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: Prove the minimum Queen -> Keeper -> Scout -> Keeper operating loop

- As a maintainer reading benchmark history:
  - I want one deterministic internal loop that spans multiple roles
  - So that trend reports reflect dogfooding readiness instead of only narrow
    scenario regressions
- Acceptance criteria:
  - the acceptance path includes:
    - Queen health check and Keeper planning handoff
    - Scout issue triage plus idempotent duplicate handling
    - Keeper signal-to-dev-task repair loop
    - Keeper delegation plus skill-upgrade evolution
  - state created in earlier phases is consumed by later phases
  - assertions prove cross-role continuity, not just independent green steps
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Shared dogfooding-core fixture helpers

- Purpose:
  - avoid copying large fixture setup into each subtest
- Why needed:
  - the new benchmark slice should stay deterministic, readable, and aligned
    with the documented topology
- Done when:
  - one helper or fixture family seeds the minimum internal topology and
    starting state
  - subtests can reuse that state across benchmark cases without ad hoc setup
  - test setup remains scenario-agnostic from runtime code's perspective
- Likely files/surfaces:
  - `server/tests/test_acceptance/conftest.py`
  - `server/tests/test_acceptance/test_scenario_dogfooding_core.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Benchmark-safe dogfooding-core assertions

- Purpose:
  - keep the benchmark slice honest without inheriting the full week contract
- Why needed:
  - the benchmark must prove continuity and governance, not just pass on
    loosely related happy-path text
- Done when:
  - assertions cover handoff state, role-specific tool use, and durable side
    effects
  - the acceptance file names which broader week assertions remain out of scope
  - the benchmark cannot pass if the core loop degrades into isolated tool
    stubs
- Likely files/surfaces:
  - `server/tests/test_acceptance/test_scenario_dogfooding_core.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Create `test_scenario_dogfooding_core.py`

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - `server/tests/test_acceptance/test_scenario_dogfooding_core.py`
  - optional shared helpers in `server/tests/test_acceptance/conftest.py`
- Depends on:
  - shared topology fixture design
- Done when:
  - the file expresses the four minimum dogfooding-core subflows with carried
    state and benchmark-safe assertions
- Validation owner / lane:
  - backend acceptance tests

##### Task: Reconcile partial logic from `test_scenario_dogfooding_week.py`

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - `server/tests/test_acceptance/test_scenario_dogfooding_core.py`
  - `server/tests/test_acceptance/test_scenario_dogfooding_week.py`
- Depends on:
  - new core file structure
- Done when:
  - any reused logic is intentionally copied or refactored instead of relying
    on the old file as proof of benchmark coverage
  - the older file is not renamed to imply full coverage it still does not have
- Validation owner / lane:
  - backend acceptance tests

### Epic B: Dogfooding-core benchmark pack wiring

- Type:
  - feature epic
- Current status:
  - `open`
- Why it exists:
  - even a correct acceptance file does not become benchmark evidence until it
    is wired into the eval harness, suite, and trend reports
- In scope:
  - versioned JSONL dataset
  - pack manifest
  - suite offline-pack support
  - trend default-pack support
  - optional Make target for targeted execution
- Out of scope:
  - live benchmark adapters
  - sample external benchmark reports
- Dependencies:
  - Epic A acceptance path
- Risks:
  - assuming the suite can only run one offline pack
  - adding the pack to reports but not to the suite, or vice versa
  - forgetting to update runtime harness tests
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - the harness already supports versioned datasets, pack manifests, and stable
    report history
  - the suite already runs one offline pack plus live sample packs
  - trend reporting already has a stable-pack section
- Missing proof still required:
  - a second stable offline pack integrated without breaking existing suite and
    report expectations

#### Stories

##### Story: Run dogfooding-core as a first-class stable offline benchmark pack

- As a maintainer:
  - I want one direct benchmark command for dogfooding-core
  - So that the new acceptance slice becomes durable benchmark history instead
    of only a raw pytest target
- Acceptance criteria:
  - `evals/datasets/openhive_dogfooding_core_v1.jsonl` exists
  - `evals/packs/openhive-dogfooding-core.json` exists
  - `python3 scripts/evals/run.py --pack evals/packs/openhive-dogfooding-core.json`
    passes
  - the pack history writes under `.artifacts/evals/history/`
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: Include dogfooding-core in stable benchmark suite and trend output

- As a maintainer using consolidated reports:
  - I want dogfooding-core included in the suite's stable offline path and
    trend defaults
  - So that benchmark snapshots reflect dogfooding-core readiness alongside the
    existing scenario pack
- Acceptance criteria:
  - `scripts/evals/run_benchmark_suite.py` can run both
    `openhive-agent-scenarios` and `openhive-dogfooding-core` as stable offline
    packs
  - `scripts/evals/report_benchmark_trends.py` includes
    `openhive-dogfooding-core` in its stable default pack list
  - runtime harness tests assert the new suite and report behavior
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Suite support for multiple stable offline packs

- Purpose:
  - stop treating a single pack path as the only built-in offline benchmark
    lane
- Why needed:
  - dogfooding-core should complement, not replace, `openhive-agent-scenarios`
- Done when:
  - suite configuration names a stable offline pack list
  - offline-only and mixed suite tests cover the new list shape
  - report generation continues to work with multiple stable offline packs
- Likely files/surfaces:
  - `scripts/evals/run_benchmark_suite.py`
  - `server/tests/test_runtime/test_eval_harness.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Stable trend-report inclusion

- Purpose:
  - make dogfooding-core visible in the default stable benchmark snapshot
- Why needed:
  - trend reports are the durable maintainer view of benchmark health
- Done when:
  - the stable default pack tuple includes dogfooding-core
  - report tests cover the additional pack
- Likely files/surfaces:
  - `scripts/evals/report_benchmark_trends.py`
  - `server/tests/test_runtime/test_eval_harness.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Add the pack and dataset

- Owner type needed:
  - eval maintainer / backend
- Files/surfaces likely affected:
  - `evals/datasets/openhive_dogfooding_core_v1.jsonl`
  - `evals/packs/openhive-dogfooding-core.json`
- Depends on:
  - acceptance file targets
- Done when:
  - the dataset rows point at the deterministic dogfooding-core acceptance
    targets and use stable case ids
- Validation owner / lane:
  - repo-native eval harness

##### Task: Replace `OFFLINE_PACK_PATH` with stable offline pack list semantics

- Owner type needed:
  - eval maintainer / backend
- Files/surfaces likely affected:
  - `scripts/evals/run_benchmark_suite.py`
  - `server/tests/test_runtime/test_eval_harness.py`
- Depends on:
  - pack and dataset definition
- Done when:
  - the suite can execute both stable offline packs without custom ad hoc
    commands
- Validation owner / lane:
  - runtime harness tests

### Epic C: Suite, docs, and truth-boundary alignment

- Type:
  - enabler epic
- Current status:
  - `open`
- Why it exists:
  - the new benchmark slice must tighten wording and entrypoints so maintainers
    do not confuse dogfooding-core with the broader dogfooding-week contract
- In scope:
  - eval docs
  - issue-draft cross-links
  - optional Make target
  - benchmark wording updates
- Out of scope:
  - changing public product claims
  - release-checklist rewrites beyond clarifying benchmark boundaries
- Dependencies:
  - Epic B
- Risks:
  - creating conflicting terminology between issue drafts and eval docs
  - implying the week-long scenario is already benchmarked
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - issue draft and ticket already exist for dogfooding-core
- Missing proof still required:
  - checked-in implementation-facing SPECs and final doc wording once the pack
    exists

#### Stories

##### Story: Make dogfooding-core discoverable without overstating coverage

- As a maintainer:
  - I want consistent naming and commands for dogfooding-core
  - So that future Codex work and human triage do not reopen the same gap
- Acceptance criteria:
  - docs explain:
    - `openhive-agent-scenarios` = narrow regression pack
    - `openhive-dogfooding-core` = smallest truthful internal benchmark slice
    - `dogfooding week` = broader release contract
  - a Make target exists if it materially improves repeatability
  - issue drafts reference the implementation-facing SPEC set
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Cross-link the implementation-facing SPEC set

- Purpose:
  - keep issue shaping, implementation, and future Codex execution aligned
- Why needed:
  - the repo already uses spec/checklist/file-plan triplets for other benchmark
    gap items
- Done when:
  - the new SPEC files are referenced from the dogfooding slice draft and the
    benchmark gap ticket entry
- Likely files/surfaces:
  - `docs/issue-drafts/dogfooding-core-benchmark-slice.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`
- Proof level required:
  - `source_only`
- Status:
  - `open`

## 5. Stories / Enablers / Bugs / Spikes

### Stories

- Story A:
  - seed one deterministic internal `openhive-internal` project shape that
    supports the minimum truthful dogfooding loop
- Story B:
  - implement one carried-state Queen -> Keeper -> Scout -> Keeper benchmarkable
    operating loop
- Story C:
  - expose the new loop as a stable offline pack with trend-report inclusion
- Story D:
  - document and name the new benchmark lane without confusing it with the full
    dogfooding-week release contract

### Enablers

- Enabler A:
  - shared fixtures and benchmark-safe assertions
- Enabler B:
  - multi-pack stable offline suite support
- Enabler C:
  - stable trend defaults and harness tests
- Enabler D:
  - SPEC/draft/ticket cross-linking

### Bugs

- Bug A:
  - the stable benchmark suite currently omits any dogfooding-specific pack
- Bug B:
  - the stable trend-report defaults currently omit any dogfooding-specific pack
- Bug C:
  - the repo currently has a dogfooding-themed acceptance file whose scope is
    easy to overread as benchmark coverage

### Spikes

- none required before implementation

## 6. Validation Plan

- Backend acceptance:
  - `cd server && ./.venv/bin/python -m pytest tests/test_acceptance/test_scenario_dogfooding_core.py -q`
- Harness regression:
  - `cd server && ./.venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
- Lint / typing scope:
  - `cd server && uv run ruff check hive/ tests/`
- Pack execution:
  - `python3 scripts/evals/run.py --pack evals/packs/openhive-dogfooding-core.json`
- Report path:
  - `python3 scripts/evals/report.py --pack-id openhive-dogfooding-core`
- Suite regression:
  - `python3 scripts/evals/run_benchmark_suite.py --skip-live`

Proof expectations by lane:

- acceptance file and pack wiring:
  - `tested`
- trend-report and suite integration:
  - `tested`
- live proof:
  - not required for the first dogfooding-core slice; if later requested, keep
    it as a separate follow-on item rather than inflating the current claim

## 7. Definition Of Done

- Source:
  - new deterministic acceptance file exists
  - new dataset and pack manifest exist
  - suite and trend defaults include the new stable pack
- Tests:
  - targeted acceptance and runtime harness tests pass
  - pack execution passes through the repo-native eval harness
- Docs:
  - issue draft, implementation spec, checklist, and file plan are aligned
  - eval docs distinguish dogfooding-core from the broader dogfooding-week
    contract
- Proof:
  - proof level is `tested`
  - no documentation claims `live_proven` or full-week coverage

## 8. Recommended Delivery Order

1. add the implementation-facing SPEC set and keep terminology aligned
2. create the deterministic dogfooding-core acceptance file and shared fixtures
3. add the dataset and pack manifest
4. update the suite to support multiple stable offline packs
5. update trend defaults, harness tests, and optional Make target
6. finalize eval docs and ticket/draft cross-links

## 9. Ticketization

- Primary ticket:
  - `OH-BGAP-09 - Add a dogfooding core-loop benchmark pack for OpenHive-on-OpenHive coverage`
- Suggested follow-on slices if implementation reveals drift:
  - bug: suite offline pack list support regresses existing history/report
    expectations
  - bug: dogfooding-core acceptance setup leaks state across benchmark cases
  - story: expand dogfooding-core after the deterministic contract genuinely
    grows
- Existing issue-shaping docs:
  - `docs/issue-drafts/dogfooding-core-benchmark-slice.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`

## 10. OpenHive-Specific Risks And Proof Caveats

- Do not rename the new pack `dogfooding-week`; reserve that name for the much
  broader contract in `docs/dogfooding-test-scenario.md`.
- Do not substitute `test_scenario_dogfooding_week.py` green status for
  benchmark coverage unless the new pack explicitly runs the right deterministic
  targets.
- Do not weaken suite or trend expectations just to fit the new pack; update
  harness tests to prove the expanded stable-offline shape.
- Do not pull business-specific logic into `server/hive/`; keep all dogfooding
  behavior in test fixtures, eval datasets, and docs.
- Keep the first proof level at `tested`; a later live operator proof, if ever
  needed, should be a separate explicit slice.
