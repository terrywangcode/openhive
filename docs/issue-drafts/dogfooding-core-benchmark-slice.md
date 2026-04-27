# Dogfooding Core Benchmark Slice

This issue draft defines the smallest truthful benchmark slice for the
repo-documented "OpenHive runs OpenHive" dogfooding path.

Use it together with:

- `docs/dogfooding-test-scenario.md`
- `docs/release-acceptance-test-plan.md`
- `docs/evaluation-harness.md`
- `evals/README.md`
- `docs/issue-drafts/dogfooding-core-benchmark-implementation-spec.md`
- `docs/issue-drafts/dogfooding-core-benchmark-implementation-checklist.md`
- `docs/issue-drafts/dogfooding-core-benchmark-file-plan.md`

## OH-DOGFOOD-01 - Add a dogfooding core-loop benchmark pack for OpenHive-on-OpenHive coverage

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
  under `docs/release-acceptance-test-plan.md`
- the benchmark harness does not measure that path today
- the current stable OpenHive benchmark pack only covers narrow checks for
  memory persistence, Scout issue triage, and sandbox approval branches
- the checked-in `test_scenario_dogfooding_week.py` file is still much narrower
  than the full week contract described in `docs/dogfooding-test-scenario.md`

Why this matters now:

- OpenHive already uses benchmark reports as the durable source of trend and
  regression evidence
- without a distinct dogfooding pack, trend reports can look healthy while
  still saying nothing about the internal OpenHive-on-OpenHive workflow
- maintainers need a smaller truthful benchmark slice before attempting to wire
  the full 20-step week into the stable harness

Current truth to preserve:

- `openhive-agent-scenarios` remains useful as a narrow regression pack
- the repo already has a dogfooding spec and a partial dogfooding-themed test
- OpenHive does not yet benchmark the full Monday-to-Sunday week, and this
  issue must not overclaim that it does

Scope:

- add a new stable offline pack named `openhive-dogfooding-core`
- back it with one new deterministic acceptance test file and a versioned JSONL
  dataset
- benchmark only the smallest truthful dogfooding loop, not the full week
- include the new pack in the repo-native benchmark suite and trend report
- update eval docs so the boundary between scenario, benchmark, and full
  dogfooding-week coverage is explicit

Recommended benchmark cases:

1. `dogfood-health-planning`
   - Queen health check followed by Keeper weekly planning on seeded
     `openhive-internal` state
   - proves platform-to-project handoff, recent-change visibility, PM
     notification, and project memory side effects
2. `dogfood-issue-triage-idempotency`
   - github-maintainer Scout triages one issue, then handles the duplicate
     message via memory recall instead of repeating work
   - proves skill use, signal creation, and duplicate suppression over time
3. `dogfood-signal-to-dev-task`
   - Keeper processes the persisted issue signal and drives
     `start_dev_task` -> `get_dev_task_status` -> `notify_pm` ->
     `apply_dev_task_patch`
   - proves governed self-repair rather than external-only task routing
4. `dogfood-delegation-and-upgrade`
   - Keeper completes one delegated Scout task and one self-evolution path in
     the same seeded project
   - proves cross-agent coordination plus project-local skill evolution

Minimum claim this pack is allowed to make:

- OpenHive can execute one deterministic internal operating loop across Queen,
  Keeper, and Scouts using its real governed runtime surfaces.

Explicit non-claims:

- this pack is not proof of the full `dogfooding week` contract
- this pack does not cover every documented weekday branch, incident branch, or
  customer-health branch
- this pack does not replace release-only checks that still need the broader
  acceptance scenario
- this pack does not prove every final-state assertion in
  `docs/dogfooding-test-scenario.md`

Acceptance criteria:

- new files exist:
  - `server/tests/test_acceptance/test_scenario_dogfooding_core.py`
  - `evals/datasets/openhive_dogfooding_core_v1.jsonl`
  - `evals/packs/openhive-dogfooding-core.json`
- the new acceptance file seeds one shared `openhive-internal` topology derived
  from `docs/dogfooding-test-scenario.md`
- the new pack runs green through:
  - `python3 scripts/evals/run.py --pack evals/packs/openhive-dogfooding-core.json`
- `scripts/evals/run_benchmark_suite.py` includes the new pack in its stable
  offline set
- `scripts/evals/report_benchmark_trends.py` includes the new pack in the
  stable snapshot
- eval docs distinguish:
  - `openhive-agent-scenarios` as the narrow scenario regression pack
  - `openhive-dogfooding-core` as the smallest truthful OpenHive-on-OpenHive
    benchmark slice
  - the full documented dogfooding week as broader than this benchmark

Validation targets:

- `cd server && ./.venv/bin/python -m pytest tests/test_acceptance/test_scenario_dogfooding_core.py -q`
- `python3 scripts/evals/run.py --pack evals/packs/openhive-dogfooding-core.json`
- `python3 scripts/evals/report.py --pack-id openhive-dogfooding-core`
- `python3 scripts/evals/run_benchmark_suite.py --skip-live`

Likely files and surfaces:

- `server/tests/test_acceptance/test_scenario_dogfooding_core.py`
- `evals/datasets/openhive_dogfooding_core_v1.jsonl`
- `evals/packs/openhive-dogfooding-core.json`
- `scripts/evals/run_benchmark_suite.py`
- `scripts/evals/report_benchmark_trends.py`
- `docs/evaluation-harness.md`
- `evals/README.md`
- `Makefile`

Out of scope for the first slice:

- renaming the current partial acceptance test to imply full coverage
- wiring every branch from `docs/dogfooding-test-scenario.md` into the pack at
  once
- live dashboard or sandbox operator proof
- non-deterministic external benchmark adapters

Suggested follow-up sequence:

1. land the new benchmark pack and doc boundary
2. keep the current `openhive-agent-scenarios` pack intact for narrow
   regressions
3. grow `openhive-dogfooding-core` only when the underlying deterministic
   acceptance path really expands
4. reserve any future `dogfooding-week` benchmark name for the broader contract
   only after the repo can truthfully satisfy it
