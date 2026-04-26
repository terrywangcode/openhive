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
  PDF, HTML, PPTX, and local search-corpus fixtures used by Keeper and Scout
  built-in skill benchmarks.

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
state. The expanded tool-use suites now also cover builtin local HTML page
inspection, builtin workspace search against a seeded local corpus, and builtin
PPTX reading through the same real `install_keeper_skill`, `run_keeper_skill`,
and Scout `run_skill` paths used by the product today. The Keeper tool-use pack
also now includes a governed sandbox PPTX-generation case that only passes when
Keeper drives the real dev-task lane through a bounded live tool flow, reaches
reviewable task state, and the captured sandbox workspace validates the
generated deck semantically without mutating the seeded source JSON.

Optional memory probes live in `benchmark-sources/gaia-memory-probes.jsonl`.
Those cases are useful for checking follow-up recall behavior, but they are not
part of the default green smoke suite because they may expose current product
limitations instead of stable regressions.

The Terminal-Bench and SWE-bench fixtures are tiny local repos that exercise
different OpenHive-relevant edit shapes such as plain text, JSON config,
plugin manifests, skill briefs, review rejection, and Python source fixes.
The artifact-workflow slice extends the sandbox-backed Terminal-Bench path with
deterministic workspace checks for markdown reports, YAML or JSON deliverables,
multi-file artifact bundles, validator-driven correction loops, and a
deterministic PPTX-generation case. Its source pack lives at
`benchmark-sources/terminal-bench-artifact-workflows.json`, and the companion
judge verifies both the final dev-task status and the resulting workspace
contents. These cases intentionally stop at `awaiting_approval` and validate a
fresh materialized workspace copy. The judge still applies the reviewable patch
artifact first, then overlays declared target paths from the final sandbox
workspace so untracked binary deliverables such as `.pptx` files remain
reviewable without pretending the apply-back channel already committed them.
Fresh live proof for the expanded pack now lives at:

- `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair`
- `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair/platform-health.json`

Artifact-workflow benchmark slices should stay grounded in the current
sandbox-backed execution path. This repo now ships real local HTML inspection,
local workspace search, local PPTX-reading benchmark paths through
Scout/Keeper builtin skills, a governed first-class local browser tool path for
deterministic Keeper browser automation, a governed first-class `search_live`
path for Scout with deterministic fixture coverage plus provider-backed Tavily
proof, and sandbox-backed PPTX generation through the artifact-workflow lane.
The exact-mode browser and search benchmark cases now also require matching
runtime audit events, so a bare tool-name hit with the wrong browser origin,
search provider, or search query no longer counts as proof.
The governed browser proof remains intentionally narrow: it covers
deterministic local fixture automation, not unrestricted external browsing.
The live benchmark setup now explicitly installs, enables, and project-assigns
the built-in browser capability pack before browser-tool cases run, so the
saved browser proof no longer depends on browser tools being runtime-default.
Scout/Keeper still do not have a first-class PPTX-generation tool, so that
broader agent-surface benchmark idea remains intentionally deferred until the
product surface exists. Fresh governed browser proof now lives at:

- `.artifacts/evals/keeper-web-browser-tool-use/20260426T011518.190926+0000-keeper-web-browser-tool-use-bgap03-browser-local-proof-clean`
- `.artifacts/evals/keeper-web-browser-tool-use/20260426T011518.190926+0000-keeper-web-browser-tool-use-bgap03-browser-local-proof-clean/platform-health.json`
- `.artifacts/evals/keeper-web-browser-tool-use/20260426T072016.868453+0000-keeper-web-browser-tool-use-bgap08-browser-audit-proof`
- `.artifacts/evals/keeper-web-browser-tool-use/20260426T072016.868453+0000-keeper-web-browser-tool-use-bgap08-browser-audit-proof/platform-health.json`

Fresh provider-backed live-search proof now lives at:

- `.artifacts/evals/gaia-live-search-provider-proof/20260426T050538.016753+0000-gaia-live-search-provider-proof-bgap05-search-provider-proof-clean`
- `.artifacts/evals/gaia-live-search-provider-proof/20260426T050538.016753+0000-gaia-live-search-provider-proof-bgap05-search-provider-proof-clean/platform-health.json`
- `.artifacts/evals/gaia-live-search-provider-proof/20260426T074454.525534+0000-gaia-live-search-provider-proof-bgap05-search-provider-proof-clean-8090`
- `.artifacts/evals/gaia-live-search-provider-proof/20260426T074454.525534+0000-gaia-live-search-provider-proof-bgap05-search-provider-proof-clean-8090/platform-health.json`

The versioned provider-proof source now lives at:

- `evals/samples/benchmark-sources/gaia-live-search-provider-proof.jsonl`

Fresh deterministic fixture-backed live-search proof now lives at:

- `.artifacts/evals/gaia-live-search-tool-use/20260426T073203.994406+0000-gaia-live-search-tool-use-bgap08-search-fixture-audit-proof-clean`
- `.artifacts/evals/gaia-live-search-tool-use/20260426T073203.994406+0000-gaia-live-search-tool-use-bgap08-search-fixture-audit-proof-clean/platform-health.json`

That deterministic search proof requires the backend process itself to be
launched with `HIVE_LIVE_SEARCH_PROVIDER=fixture` plus
`HIVE_LIVE_SEARCH_FIXTURE_PATH=evals/samples/search-fixtures/live-search-fixture.json`;
runner-only env overrides do not reconfigure an already-running server.
The Local Chat benchmark runner now also installs, enables, and Scout-assigns
the built-in live-search capability pack before `search_live` cases run, so the
saved search proof no longer depends on `search_live` being runtime-default.
The optional built-in live-search package describes activation and discovery
semantics; it does not, by itself, create new provider-backed proof beyond the
saved Tavily and fixture-backed evidence above.

The current gap-closure planning docs live under:

- `docs/issue-drafts/benchmark-surface-gap-closure.md`
- `docs/issue-drafts/benchmark-surface-gap-closure-implementation-draft.md`
- `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`
- `docs/issue-drafts/browser-execution-model-spike.md`
- `docs/issue-drafts/live-search-contract-spike.md`
- `docs/issue-drafts/pptx-generation-path-decision.md`
- `docs/issue-drafts/keeper-sandbox-pptx-benchmark-contract.md`
