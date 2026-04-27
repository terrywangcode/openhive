# OH-BGAP-09 Implementation Checklist

Use this checklist with:

- `docs/issue-drafts/dogfooding-core-benchmark-slice.md`
- `docs/issue-drafts/dogfooding-core-benchmark-implementation-spec.md`
- `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`

This checklist is implementation-facing. It does not expand current product
truth by itself.

## Current truth to preserve

- `openhive-agent-scenarios` is still a narrow regression pack.
- The repo does not yet benchmark the full dogfooding week.
- The first truthful slice should stay deterministic and offline.
- `test_scenario_dogfooding_week.py` is partial acceptance coverage, not the
  benchmarkable contract by itself.

## Exit target for this checklist

- OpenHive has one stable offline pack named `openhive-dogfooding-core`.
- The pack proves one deterministic internal operating loop across Queen,
  Keeper, and Scouts.
- The benchmark suite and trend report include the new stable pack without
  weakening current scenario or sample-pack coverage.
- Docs explain the boundary between narrow scenarios, dogfooding-core, and the
  broader dogfooding-week release contract.

## Phase 1 - Deterministic dogfooding-core acceptance shape

- [ ] Create `server/tests/test_acceptance/test_scenario_dogfooding_core.py`.
- [ ] Seed one shared `openhive-internal` topology for the minimum truthful
  loop.
- [ ] Reuse existing acceptance helpers only where they preserve real state
  carryover.
- [ ] Keep the new file deterministic and service-free.
- [ ] Keep the new file narrower than the full `docs/dogfooding-test-scenario.md`
  contract.

Phase gate:

- [ ] The file expresses one coherent internal operating loop instead of
  isolated direct tool-unit checks.

## Phase 2 - Core benchmark cases

- [ ] Add a Queen health check plus Keeper planning handoff path.
- [ ] Add Scout issue triage plus duplicate-message idempotency.
- [ ] Add Keeper signal-to-dev-task repair loop coverage.
- [ ] Add one delegation path plus one skill-evolution path.
- [ ] Assert that earlier state is consumed by later steps.
- [ ] Assert role-specific tool use and durable side effects where relevant.

Phase gate:

- [ ] The acceptance path would fail if role handoff degrades into unrelated
  green subtests.

## Phase 3 - Pack and dataset authoring

- [ ] Add `evals/datasets/openhive_dogfooding_core_v1.jsonl`.
- [ ] Add `evals/packs/openhive-dogfooding-core.json`.
- [ ] Use stable case ids for the four minimum dogfooding-core cases.
- [ ] Point each dataset row at the deterministic acceptance targets.
- [ ] Keep the pack offline-only for the first slice.

Phase gate:

- [ ] `python3 scripts/evals/run.py --pack evals/packs/openhive-dogfooding-core.json`
  can pass without live services.

## Phase 4 - Suite and trend integration

- [ ] Replace single-pack offline assumptions in
  `scripts/evals/run_benchmark_suite.py`.
- [ ] Introduce a stable offline pack list that includes:
  - `openhive-agent-scenarios`
  - `openhive-dogfooding-core`
- [ ] Update `scripts/evals/report_benchmark_trends.py` stable defaults.
- [ ] Keep sample benchmark and probe handling unchanged.
- [ ] Extend runtime harness tests for the new stable offline list behavior.

Phase gate:

- [ ] Offline-only suite runs and trend reports include both stable packs.

## Phase 5 - Test coverage and regression checks

- [ ] Add or extend runtime harness tests in
  `server/tests/test_runtime/test_eval_harness.py`.
- [ ] Cover:
  - multiple stable offline pack execution
  - trend default inclusion
  - suite summary payload shape
  - pack-history reporting for the new dogfooding-core pack
- [ ] Keep acceptance coverage focused on the new core file, not on broad
  unrelated test trees.

Minimum validation commands for this phase:

- [ ] `cd server && ./.venv/bin/python -m pytest tests/test_acceptance/test_scenario_dogfooding_core.py -q`
- [ ] `cd server && ./.venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
- [ ] `cd server && uv run ruff check hive/ tests/`

Phase gate:

- [ ] The new pack integrates without breaking current suite/report behavior.

## Phase 6 - Commands and docs

- [ ] Add an optional Make target for direct dogfooding-core execution if it
  improves repeatability.
- [ ] Update `docs/evaluation-harness.md` with the post-implementation pack
  wording.
- [ ] Update `evals/README.md` with the final truth boundary.
- [ ] Cross-link the SPEC set from:
  - `docs/issue-drafts/dogfooding-core-benchmark-slice.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`

Phase gate:

- [ ] Maintainer-facing docs describe the new pack precisely without implying
  full-week coverage.

## Do not do

- [ ] Do not rename the pack `dogfooding-week`.
- [ ] Do not treat the old dogfooding-week test as benchmark coverage by
  implication only.
- [ ] Do not add live-service requirements to the first slice.
- [ ] Do not remove `openhive-agent-scenarios`.
- [ ] Do not weaken trend or suite expectations just to make the new pack fit.

## Done checklist

- [ ] Source complete
- [ ] Targeted acceptance tests green
- [ ] Runtime harness tests green
- [ ] Pack run green
- [ ] Docs updated without overclaiming
- [ ] Stable suite and trend defaults include dogfooding-core
- [ ] Proof level remains `tested`
