# Benchmark Samples

This directory stores versioned benchmark sample sources and workspace seeds for
OpenHive eval smoke runs.

- `benchmark-sources/` contains small benchmark exports that match the GAIA,
  Terminal-Bench, and SWE-bench Verified adapters used by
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
Terminal-Bench and SWE-bench fixtures are tiny local repos that exercise
different edit shapes such as plain text, JSON config, and Python source fixes.
