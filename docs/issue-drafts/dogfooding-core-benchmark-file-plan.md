# OH-BGAP-09 File-By-File Implementation Plan

Use this plan with:

- `docs/issue-drafts/dogfooding-core-benchmark-slice.md`
- `docs/issue-drafts/dogfooding-core-benchmark-implementation-spec.md`
- `docs/issue-drafts/dogfooding-core-benchmark-implementation-checklist.md`

This plan is intentionally narrow. It names the smallest file set that should
be sufficient to ship a truthful deterministic dogfooding-core benchmark
without claiming the full dogfooding-week contract.

## Implementation stance

- Preferred first pass:
  - a new deterministic acceptance file that carries state across the minimum
    truthful loop
  - a new versioned dataset and pack manifest
  - stable-suite and trend updates that treat dogfooding-core as an additional
    stable offline pack
- Explicit defer for the first benchmarkable slice:
  - no live operator pack changes
  - no dashboard or web work
  - no full replacement of `test_scenario_dogfooding_week.py`
  - no attempt to benchmark every branch from `docs/dogfooding-test-scenario.md`

## Required target modules

### 1. New acceptance file: `server/tests/test_acceptance/test_scenario_dogfooding_core.py`

- Purpose:
  - encode the minimum truthful internal operating loop for benchmark use
- Expected contents:
  - shared topology fixture use
  - Queen health check plus Keeper planning handoff
  - Scout issue triage plus duplicate suppression
  - Keeper signal-to-dev-task loop
  - Keeper delegation plus skill-evolution loop
  - assertions proving carried state across the sequence
- Why this file is required:
  - the benchmark pack needs one deterministic acceptance target that is
    narrower and more truthful than the current dogfooding-week documentation

### 2. Existing acceptance helpers: `server/tests/test_acceptance/conftest.py`

- Purpose:
  - optionally host shared deterministic dogfooding-core setup helpers
- Expected changes:
  - only if shared topology seeding or helper reuse becomes noisy in the new
    core file
- Why this file may be required:
  - avoid copying large setup blocks into every dogfooding-core test

### 3. Existing partial acceptance file: `server/tests/test_acceptance/test_scenario_dogfooding_week.py`

- Purpose:
  - historical partial dogfooding-themed acceptance coverage
- Expected changes:
  - none required for the first pass
  - optionally add comments or narrow refactors only if they improve clarity
    without implying new coverage
- Why this file is not the primary target:
  - its current structure is narrower than the full documented week and should
    not be silently repurposed as the benchmark contract

### 4. New dataset and pack files

- `evals/datasets/openhive_dogfooding_core_v1.jsonl`
  - define stable dogfooding-core case ids and pytest targets
  - recommended first case ids:
    - `dogfood-health-planning`
    - `dogfood-issue-triage-idempotency`
    - `dogfood-signal-to-dev-task`
    - `dogfood-delegation-and-upgrade`

- `evals/packs/openhive-dogfooding-core.json`
  - declare the new stable offline pack metadata
  - point at the new versioned dataset
  - write history under `.artifacts/evals`

Why these files are required:

- they turn the acceptance slice into a first-class benchmark pack

### 5. Benchmark suite wiring

- `scripts/evals/run_benchmark_suite.py`
  - replace `OFFLINE_PACK_PATH` with a stable offline pack list
  - run both stable offline packs before any live sample benchmarks
  - preserve current live sample behavior and suite summary output

- `scripts/evals/report_benchmark_trends.py`
  - include `openhive-dogfooding-core` in the default stable pack tuple

Why these files are required:

- they make dogfooding-core visible in the normal suite and report path instead
  of leaving it as an ad hoc manual pack

### 6. Runtime harness tests

- `server/tests/test_runtime/test_eval_harness.py`
  - update pack-list assumptions
  - add assertions for:
    - multiple offline stable runs in the suite summary
    - dogfooding-core presence in default trend-report pack ids
    - report generation behavior with both stable offline packs

Why this file is required:

- it is the existing regression surface for suite/report behavior and already
  asserts current single-pack assumptions

### 7. Maintainer command surface

- `Makefile`
  - optionally add:
    - `eval-dogfooding-core`
  - do not remove existing `eval-agent-scenarios`

Why this file may be required:

- it gives maintainers a stable one-command entrypoint for the new pack if that
  meaningfully improves repeatability

### 8. Docs and issue-draft cross-links

- `docs/evaluation-harness.md`
  - update final pack wording after implementation lands

- `evals/README.md`
  - explain the new stable pack boundary

- `docs/issue-drafts/dogfooding-core-benchmark-slice.md`
  - link the implementation SPEC set

- `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`
  - link the implementation SPEC set from `OH-BGAP-09`

Why these files are required:

- they keep naming, command discovery, and proof semantics aligned

## Required test surfaces

### New tests

- `server/tests/test_acceptance/test_scenario_dogfooding_core.py`
  - deterministic role handoff and carried-state assertions

### Existing tests to update

- `server/tests/test_runtime/test_eval_harness.py`
  - suite/report pack-list assumptions

## Files explicitly not required for the first pass

- `web/`
  - no dashboard work is required

- `packages/shared/`
  - no shared-contract changes are needed

- live benchmark runner files such as:
  - `scripts/evals/run_live_benchmark.py`
  - `scripts/evals/runners/live_local_chat.py`
  - `scripts/evals/runners/live_keeper_session.py`
  - keep the first slice offline-only

## Recommended commit slices

### Slice 1 - Acceptance path

Suggested files:

- `server/tests/test_acceptance/test_scenario_dogfooding_core.py`
- optional small helper changes in `server/tests/test_acceptance/conftest.py`

Suggested commit message:

- `Add deterministic dogfooding-core acceptance path`

Suggested validation:

- `cd server && ./.venv/bin/python -m pytest tests/test_acceptance/test_scenario_dogfooding_core.py -q`
- `cd server && uv run ruff check hive/ tests/`

### Slice 2 - Pack and suite wiring

Suggested files:

- `evals/datasets/openhive_dogfooding_core_v1.jsonl`
- `evals/packs/openhive-dogfooding-core.json`
- `scripts/evals/run_benchmark_suite.py`
- `scripts/evals/report_benchmark_trends.py`
- `server/tests/test_runtime/test_eval_harness.py`
- optional `Makefile`

Suggested commit message:

- `Wire dogfooding-core into the benchmark suite`

Suggested validation:

- `cd server && ./.venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
- `python3 scripts/evals/run.py --pack evals/packs/openhive-dogfooding-core.json`
- `python3 scripts/evals/run_benchmark_suite.py --skip-live`

### Slice 3 - Docs and issue-draft wrap-up

Suggested files:

- `docs/evaluation-harness.md`
- `evals/README.md`
- `docs/issue-drafts/dogfooding-core-benchmark-slice.md`
- `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`

Suggested commit message:

- `Document the dogfooding-core benchmark boundary`

Suggested validation:

- manual doc review for terminology consistency
- `python3 scripts/evals/report.py --pack-id openhive-dogfooding-core`
