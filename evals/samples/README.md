# Benchmark Samples

This directory stores versioned benchmark sample sources and workspace seeds for
OpenHive eval smoke runs.

- `benchmark-sources/` contains small benchmark exports that match the GAIA,
  Keeper-web, Terminal-Bench, and SWE-bench Verified adapters used by
  `scripts/evals/generate_benchmark_pack.py`.
- `workspace-seeds/` contains plain files that can be materialized into local
  git repos under `.artifacts/evals/sample-workspaces/` for sandbox-backed
  benchmark runs.
- `.artifacts/evals/skill-fixtures/` is populated on demand by
  `scripts/evals/materialize_document_skill_fixtures.py` with tiny DOCX, XLSX,
  and PDF files used by Keeper document-reader skill benchmarks.

Use the materializer before running sandbox benchmark samples:

```bash
python3 scripts/evals/materialize_sample_workspaces.py
```

Use the document fixture materializer before running the Keeper skill-use
samples directly:

```bash
python3 scripts/evals/materialize_document_skill_fixtures.py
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

Additional GAIA and Keeper-web tool-use sample packs now exercise real OpenHive
tool chains instead of sandbox Codex behavior. The Scout pack focuses on
assigned-skill inventory, explicit memory recall, signal logging, and one
project-local `run_skill` flow seeded directly into the Local Chat room config.
The expanded Scout samples now also cover multi-turn skill comparisons,
inventory-plus-double-`run_skill` orchestration, and skill-plus-signal chains
while normalizing room skill assignments per case so stale room config does not
leak between runs. The Keeper pack now covers the default operator surface
exposed to live web sessions: `list_assigned_skills`, `recall_memory`,
repeated `query_data` calls, `run_project_command`, and the Keeper skill
lifecycle path through `install_keeper_skill` plus `run_keeper_skill`,
including both a longer command-and-skill chain and a deterministic
query-command-skill chain. Those live benchmark skills are seeded as
deterministic project-local templates under
`.runtime/projects/<project_id>/skills/promoted/` during the live benchmark
setup step, and the live harness resets any previously installed benchmark
Keeper skills before each run so the install-flow cases stay deterministic even
when the benchmark project is reused across sessions. The install-flow prompts
also explicitly forbid answering from stale memory, so the benchmark measures
current OpenHive skill governance and execution instead of residual prior-run
state.

Optional memory probes live in `benchmark-sources/gaia-memory-probes.jsonl`.
Those cases are useful for checking follow-up recall behavior, but they are not
part of the default green smoke suite because they may expose current product
limitations instead of stable regressions.

The Terminal-Bench and SWE-bench fixtures are tiny local repos that exercise
different OpenHive-relevant edit shapes such as plain text, JSON config,
plugin manifests, skill briefs, review rejection, and Python source fixes.
The artifact-workflow slice extends the sandbox-backed Terminal-Bench path with
deterministic workspace checks for markdown reports, YAML or JSON deliverables,
multi-file artifact bundles, and validator-driven correction loops. Its source
pack lives at `benchmark-sources/terminal-bench-artifact-workflows.json`, and
the companion judge verifies both the final dev-task status and the resulting
workspace contents.
Artifact-workflow benchmark slices should stay grounded in the current
sandbox-backed execution path. This repo does not yet ship a real end-to-end
Scout/Keeper browser, web search, or PPTX-generation path for live benchmarks,
so those artifact types are intentionally deferred until the product surface
exists for them.
