# OpenHive Evaluation Harness

This document defines the first repo-native automation harness for evaluating
OpenHive repeatedly, recording the results, and tracking longitudinal changes
over time.

The goal is not to replace benchmark-specific adapters later. The goal is to
give OpenHive one stable, source-controlled evaluation workflow now so model,
tooling, governance, and operator changes can be compared with one command.

## Principles

- evaluate the real OpenHive surfaces, not bare models
- keep versioned datasets in Git and run records in `.artifacts/evals/`
- prefer existing acceptance tests and verification scripts as first-class eval
  cases
- track both capability success and governance regressions
- make every run comparable through a stable pack id plus persisted metadata

## Pack Model

The harness uses two checked-in pack types:

- `openhive-core-offline` — fast repeatable pack for CI, local regression, and
  pre-merge iteration
- `openhive-core-smoke` — smaller smoke pack for quick local confidence checks
- `openhive-live-operator` — live operator pack for a running backend,
  dashboard, and sandbox

Each pack points to one JSONL dataset. Each dataset row describes one eval case
with:

- stable case id
- OpenHive role owner (`keeper`, `scout`, `pipeline`, `platform`)
- lane (`governance`, `sandbox`, `shadow_eval`, and so on)
- repo-relative working directory
- argv command
- optional timeout and env requirements

## Stored Records

Every run writes under `.artifacts/evals/<pack_id>/<run_id>/`:

- `results.json` — full machine-readable payload
- `results.jsonl` — one line per case result
- `summary.md` — human-readable run summary
- `cases/<case_id>/stdout.log`
- `cases/<case_id>/stderr.log`

The harness also appends a compact history entry to
`.artifacts/evals/history/<pack_id>.jsonl`, which is the durable longitudinal
index consumed by `scripts/evals/report.py`.

## Starter Coverage

The initial offline pack maps directly onto current OpenHive product risks:

- `scope-isolation` — project/group safety boundary
- `scout-skill-loop` — Scout routing and governed skill use
- `signal-evolution` — Keeper proposal and governance loop
- `skill-lifecycle` — draft/evaluate/promote/install/execute chain
- `installed-skill-local-edit` — PM-reviewable installed-skill edits
- `sandbox-dev-task` — Keeper dev-task review and apply lifecycle
- `pipeline-shadow-eval` — shadow prompt execution and production-notification
  boundaries

This starter set is intentionally small. It gives OpenHive one stable baseline
pack today while leaving room for benchmark adapters such as GAIA,
Terminal-Bench, or SWE-bench later.

The current `openhive-core-offline` pack expands that baseline into a broader
role-based regression pack that covers roughly forty cases across:

- platform safety and relay boundaries
- Keeper governance, skill lifecycle, and sandbox approval
- Scout routing, Local Chat, and reply semantics
- pipeline, history, scheduler, and shadow-eval behavior

The repo-native stable offline benchmark lane now has complementary packs:

- `openhive-agent-scenarios` — the narrow deterministic regression pack for
  memory, issue triage, and dev-task approval branches
- `openhive-dogfooding-core` — the smallest truthful OpenHive-on-OpenHive
  operating loop across Queen, Keeper, and Scouts
- `openhive-customer-signal-triage` — the deterministic operational-action
  loop for customer signal detection, PM-gated action proposals, local-record
  execution, and idempotent replay
- `openhive-customer-delivery-risk` — the reusable offline release-quality lane
  for the Customer & Delivery Risk wedge, combining deterministic corpus
  scoring with external-system simulator checks

The broader Monday-to-Sunday contract in `docs/dogfooding-test-scenario.md`
still remains larger than these stable slices. `openhive-dogfooding-core` is
not a claim that the full dogfooding week is benchmarked. The current
issue-shaping proposal for the smallest truthful benchmark slice lives in
`docs/issue-drafts/dogfooding-core-benchmark-slice.md`.

## Commands

Run the offline pack:

```bash
make eval-core
```

Run the live pack:

```bash
make eval-live
```

Run the dedicated repo-native dogfooding-core pack:

```bash
make eval-dogfooding-core
```

Run the customer signal triage operational-action pack:

```bash
make eval-customer-signal-triage
```

Run the Customer & Delivery Risk release-quality pack:

```bash
make eval-customer-delivery-risk
```

`make eval-live` now wraps the pack with `scripts/evals/run_live_pack.py`,
which preflights the local backend, dashboard, and sandbox endpoints and
auto-starts any missing service before the run. Services started by the wrapper
are stopped again after the run unless you pass `--keep-started-services` to
the script directly.

Attach metadata that makes trend reports more useful:

```bash
python3 scripts/evals/run.py \
  --pack evals/packs/openhive-core-offline.json \
  --label gpt-5.4 \
  --meta keeper_model=gpt-5.4 \
  --meta scout_model=gpt-5.4-mini \
  --meta branch_strategy=shadow-router-b
```

Render the latest longitudinal markdown summary:

```bash
make eval-report pack=openhive-core-offline
```

Run the stable offline suite without live samples:

```bash
python3 scripts/evals/run_benchmark_suite.py --skip-live
```

That offline-only suite now runs `openhive-agent-scenarios`,
`openhive-dogfooding-core`, `openhive-customer-signal-triage`, and
`openhive-customer-delivery-risk` before refreshing the trend report.

Generate a benchmark-backed pack from a local export plus one execution profile:

```bash
python3 scripts/evals/generate_benchmark_pack.py \
  --benchmark terminal-bench \
  --source /path/to/terminal_subset.json \
  --profile evals/profiles/terminal-bench.sandbox.template.json \
  --pack-id terminal-bench-sandbox-sample
```

Supported benchmark adapters today:

- `gaia`
- `terminal-bench`
- `swe-bench-verified`

Generated packs invoke `scripts/evals/run_external_case.py`, which reads a case
artifact plus an execution profile and then runs either:

- a real subprocess command that points at an OpenHive benchmark runner such as
  `scripts/evals/runners/live_local_chat.py` or
  `scripts/evals/runners/live_sandbox_task.py`
- an optional second subprocess judge step after execution

When you want the whole live loop in one command, use:

```bash
python3 scripts/evals/run_live_benchmark.py \
  --benchmark terminal-bench \
  --source /path/to/terminal_subset.json \
  --project-id proj_demo \
  --workspace-map /path/to/workspace-map.json
```

This wrapper does benchmark-pack generation, login preflight, live run
execution, and history-report writing in one step.

For sandbox-backed benchmarks, workspace selection is now explicit and auditable.
Use `HIVE_BENCH_WORKSPACE_MAP` or `--workspace-map` with the JSON convention in
`evals/workspaces/README.md` so benchmark case ids or repo ids map to local repo
checkouts deterministically instead of relying only on directory-name heuristics.

## Extension Path

As OpenHive's eval needs grow, extend the harness in this order:

1. add more JSONL datasets instead of mutating the existing case ids casually
2. keep live-only cases in separate packs so local regression stays fast
3. add benchmark adapters as new datasets or generated datasets, but still run
   them through the same record and history path
4. add more role and lane coverage before chasing aggregate scores
