# OpenHive Evaluation Packs

This directory stores versioned OpenHive evaluation inputs that should remain in
Git, while run outputs belong under `.artifacts/evals/`.

## Layout

- `datasets/` — JSONL case lists. Each line is one runnable case.
- `packs/` — JSON pack manifests that point at one dataset and define the
  default record root and timeout.
- `profiles/` — external benchmark execution-profile templates consumed by
  `scripts/evals/run_external_case.py`
- `workspaces/` — local workspace-mapping conventions and examples for
  benchmark repos used by the live sandbox runner

Generated benchmark packs now default to `.artifacts/evals/generated/` so
sampled benchmark data stays out of Git while remaining easy to inspect.

## Dataset Schema

Each dataset row is a JSON object with these fields:

- `id` — stable case id
- `title` — short human-readable name
- `role` — `keeper`, `scout`, or `platform`
- `lane` — capability lane such as `governance`, `sandbox`, or `shadow_eval`
- `summary` — one-line purpose statement
- `cwd` — repo-relative working directory
- `command` — argv array to execute
- `tags` — searchable labels for rollups and future filtering
- `timeout_sec` — optional per-case timeout override
- `required_env` — optional env vars that gate live-only cases
- `env` — optional extra env vars for the subprocess
- `expected_exit_code` — optional success exit code, defaults to `0`

## Commands

Run one pack and persist a record:

```bash
python3 scripts/evals/run.py --pack evals/packs/openhive-core-offline.json
python3 scripts/evals/run.py --pack evals/packs/openhive-core-smoke.json
python3 scripts/evals/run.py --pack evals/packs/openhive-agent-scenarios.json
python3 scripts/evals/run.py --pack evals/packs/openhive-dogfooding-core.json
python3 scripts/evals/run.py --pack evals/packs/openhive-customer-signal-triage.json
python3 scripts/evals/run.py --pack evals/packs/openhive-customer-delivery-risk.json
python3 scripts/evals/run.py --pack evals/packs/openhive-live-operator.json --label local-live
```

Attach metadata that helps later comparisons:

```bash
python3 scripts/evals/run.py \
  --pack evals/packs/openhive-core-offline.json \
  --label gpt-5.4 \
  --meta keeper_model=gpt-5.4 \
  --meta scout_model=gpt-5.4-mini
```

Render the longitudinal markdown report for one pack:

```bash
python3 scripts/evals/report.py --pack-id openhive-core-offline
```

The dedicated OpenHive agent-scenario pack covers deterministic checks for:

- memory persistence after max-turns failures
- Scout memory isolation between groups
- Scout skill subprocess invocation and end-to-end issue triage
- Keeper approval and rejection branches for sandbox dev tasks

The dedicated `openhive-dogfooding-core` pack covers the smallest truthful
OpenHive-on-OpenHive operating loop across Queen, Keeper, and Scouts:

- Queen health check plus Keeper planning handoff
- Scout issue triage plus duplicate-message idempotency
- Keeper signal-to-dev-task repair loop
- Keeper delegation plus skill-evolution path

The dedicated `openhive-customer-signal-triage` pack covers the current
customer-signal operational-action loop:

- signal processing into PM-gated findings and proposals
- duplicate suppression when the same signal is reprocessed
- approved local-record execution into the project action artifact
- idempotent execution replay without duplicate action records

The dedicated `openhive-customer-delivery-risk` pack covers the AI-native wedge
release lane:

- deterministic scoring over `evals/datasets/customer_delivery_risk_v1.jsonl`
- thresholds in `evals/thresholds/customer_delivery_risk_v1.yml`
- external-system simulator coverage for idempotent task creation, signed
  webhooks, duplicate delivery, orphan reconciliation, polling replay, and
  named Feishu-shaped upstream failures
- local scorecard output under `.artifacts/evals/customer-delivery-risk/`

These repo-native packs have different scopes:

- `openhive-agent-scenarios` stays the narrow scenario regression pack
- `openhive-dogfooding-core` is the smallest truthful internal benchmark slice
- `openhive-customer-signal-triage` is the smallest truthful customer-signal
  operational-action benchmark slice
- `openhive-customer-delivery-risk` is the reusable offline release-quality
  lane for the Customer & Delivery Risk wedge, not a claim that live Feishu,
  DingTalk, or CRM sandboxes have passed
- the full documented dogfooding week remains broader than these stable slices

The current issue draft for the smallest truthful OpenHive-on-OpenHive
benchmark slice lives in
`docs/issue-drafts/dogfooding-core-benchmark-slice.md`.

Generate a benchmark-backed pack from a local export:

```bash
python3 scripts/evals/generate_benchmark_pack.py \
  --benchmark gaia \
  --source /path/to/gaia_subset.jsonl \
  --profile evals/profiles/gaia.local-chat.template.json \
  --pack-id gaia-local-chat-sample
```

The generator writes:

- a JSONL dataset under `.artifacts/evals/generated/datasets/`
- a pack manifest under `.artifacts/evals/generated/packs/`
- one normalized case artifact per source record under `.artifacts/evals/generated/cases/`

Those generated dataset rows invoke `scripts/evals/run_external_case.py`, which
uses the referenced execution profile to dispatch the case into your real
OpenHive runner or judge.

Use `capability:<name>` tags when a pack should contribute to cross-run
capability tracking. The built-in reports now roll up those tags into separate
`memory`, `decision`, `coordination`, and `extraction` snapshots when present.

Versioned smoke fixtures live under `evals/samples/`. The GAIA and Keeper-web
fixtures exercise Scout and Keeper directly through the live chat/session APIs.
For sandbox-backed samples, materialize the local git workspaces first:

```bash
python3 scripts/evals/materialize_sample_workspaces.py
```

Then run the sample set for one benchmark, for example:

```bash
python3 scripts/evals/run_live_benchmark.py \
  --benchmark terminal-bench \
  --source evals/samples/benchmark-sources/terminal-bench-smoke.json \
  --project-id <project-id> \
  --workspace-map .artifacts/evals/sample-workspaces/workspace-map.json \
  --pack-id terminal-bench-smoke-samples
```

After running one or more sample packs, generate a consolidated markdown report:

```bash
python3 scripts/evals/report_sample_benchmarks.py
```

Generate a cross-pack trend report that includes the OpenHive scenario pack and
the sampled external benchmark packs:

```bash
python3 scripts/evals/report_benchmark_trends.py
```

The sample GAIA pack also supports repo-native multi-turn Local Chat cases via a
`conversation` array on the source row, which lets you exercise Keeper memory
and follow-up recall behavior in the eval harness.

`scripts/evals/report_sample_benchmarks.py` keeps probe packs such as
`gaia-memory-probes` in a separate section so capability gaps do not dilute the
green smoke aggregate, while still exposing a capability snapshot for each
pack and for the aggregate latest run.

Run the whole live benchmark flow in one command:

```bash
python3 scripts/evals/run_live_benchmark.py \
  --benchmark gaia \
  --source /path/to/gaia_subset.jsonl \
  --project-id proj_demo \
  --pack-id gaia-local-chat-live
```

That command will:

1. preflight dashboard login
2. generate the benchmark dataset and pack
3. run the generated pack against the live OpenHive APIs
4. write a per-run `history-report.md` next to the run artifacts

Run the stable offline repo-native packs plus the sampled live benchmark suite
in one command:

```bash
python3 scripts/evals/run_benchmark_suite.py \
  --project-id proj_demo \
  --include-probes
```

That suite command will:

1. run `evals/packs/openhive-agent-scenarios.json`
2. run `evals/packs/openhive-dogfooding-core.json`
3. run `evals/packs/openhive-customer-signal-triage.json`
4. run `evals/packs/openhive-customer-delivery-risk.json`
5. materialize local sample workspaces under `.artifacts/evals/sample-workspaces/`
6. run the GAIA, Keeper-web, Terminal-Bench, and SWE-Bench smoke samples against the live OpenHive APIs
7. optionally run probe packs such as `gaia-memory-probes`
8. refresh both `.artifacts/evals/sample-benchmark-report.md` and `.artifacts/evals/benchmark-trend-report.md`
9. write a suite summary record under `.artifacts/evals/suites/`

Profile templates now point at repo-native live runners:

- `evals/profiles/gaia.local-chat.template.json` -> `scripts/evals/runners/live_local_chat.py`
- `evals/profiles/keeper-web.template.json` -> `scripts/evals/runners/live_keeper_session.py`
- `evals/profiles/terminal-bench.sandbox.template.json` -> `scripts/evals/runners/live_sandbox_task.py`
- `evals/profiles/swebench-verified.sandbox.template.json` -> `scripts/evals/runners/live_sandbox_task.py`

Live runner env vars:

- `HIVE_EVAL_PROJECT_ID` — required target project id
- `HIVE_EVAL_USERNAME` / `HIVE_EVAL_PASSWORD` — dashboard login credentials
- `HIVE_API_BASE_URL` — backend base URL, defaults to `http://127.0.0.1:8080`
- `HIVE_EVAL_LOCAL_CHAT_ROOM_ID` — optional existing Local Chat room for GAIA
- `HIVE_BENCH_WORKSPACE_ROOT` — optional repo root used to resolve benchmark repo names for sandbox tasks
- `HIVE_BENCH_WORKSPACE_MAP` — optional JSON map that resolves benchmark case ids or repo ids to local workspace paths
- `HIVE_EVAL_SANDBOX_AUTO_APPROVE` — defaults to `1`; set to `0` to inspect awaiting-approval results without applying

See `evals/workspaces/README.md` for the workspace resolution order and JSON
map format.

## Authoring Guidance

- Keep datasets narrow and versioned. Create a new `*_v2.jsonl` when the task
  set changes materially.
- Prefer stable acceptance tests and verification scripts over ad hoc shell
  probes.
- Reserve live packs for flows that need a running backend, dashboard, or
  sandbox.
- Keep generated records out of Git. The harness writes summaries, per-case
  stdout/stderr, and history indexes under `.artifacts/evals/`.
