# Benchmark Samples

This directory stores versioned benchmark sample sources and workspace seeds for
OpenHive eval smoke runs.

- `benchmark-sources/` contains small benchmark exports that match the GAIA,
  Keeper-web, Terminal-Bench, and SWE-bench Verified adapters used by
  `scripts/evals/generate_benchmark_pack.py`.
- `workspace-seeds/` contains plain files that can be materialized into local
  git repos under `.artifacts/evals/sample-workspaces/` for sandbox-backed
  benchmark runs.

Use the materializer before running sandbox benchmark samples:

```bash
python3 scripts/evals/materialize_sample_workspaces.py
```

That command also writes `.artifacts/evals/sample-workspaces/workspace-map.json`
with `upload_workspace_archive: true` entries for each sample repo, so the live
sandbox runner can seed the workspace even when the operator host path is not
directly visible from the sandbox process.

The sample GAIA rows are synthetic GAIA-format prompts so the repo can keep a
stable smoke fixture without redistributing gated benchmark questions. The
default smoke pack now mixes single-turn extraction, multi-turn Scout Local
Chat memory, multi-sender room handoffs, and latest-state overrides through the
`conversation` field consumed by `scripts/evals/runners/live_local_chat.py`.

Each sample row can also declare `capabilities`, which the generated eval
dataset turns into `capability:<name>` tags. The sample and trend reports then
roll those tags up so long-term tracking can separate `memory`, `decision`,
`coordination`, and `extraction` progress.

The Keeper-web rows are synthetic PM-facing prompts that exercise Keeper
through `/keeper-sessions` and `/sessions/{id}/messages`, so the benchmark suite
tracks Keeper single-turn governance decisions, follow-up memory, and memory
overrides separately from sandbox Codex dev-task performance.

Optional memory probes live in `benchmark-sources/gaia-memory-probes.jsonl`.
Those cases are useful for checking follow-up recall behavior, but they are not
part of the default green smoke suite because they may expose current product
limitations instead of stable regressions.

The Terminal-Bench and SWE-bench fixtures are tiny local repos that exercise
different OpenHive-relevant edit shapes such as plain text, JSON config,
plugin manifests, skill briefs, review rejection, and Python source fixes.
