# Benchmark Workspace Mapping

Use this directory for local benchmark-to-workspace mapping files that should
stay out of Git. The live sandbox benchmark runner can read one JSON map via
`HIVE_BENCH_WORKSPACE_MAP` or `--workspace-map`.

Copy `benchmark-workspaces.example.json` to a private local file, update the
workspace paths for your machine, and keep the private copy outside Git.

## Resolution Order

For `scripts/evals/runners/live_sandbox_task.py`, workspace resolution happens in
this order:

1. inline `workspace_path` / `repo_path` in the generated case metadata
2. `cases.<benchmark_case_id>` in the workspace map
3. `repos.<owner/repo>` in the workspace map
4. `repo_aliases` substring match in the workspace map
5. `HIVE_BENCH_WORKSPACE_ROOT/<repo-suffix>`

## Example

```json
{
  "defaults": {
    "workspace_root": "/Users/alice/bench-checkouts"
  },
  "repos": {
    "django/django": {
      "workspace_path": "/Users/alice/bench-checkouts/django",
      "upload_workspace_archive": false
    }
  },
  "cases": {
    "django__django-11179": {
      "workspace_path": "/Users/alice/bench-checkouts/django",
      "checkout_ref": "5c3d2d9"
    }
  }
}
```

The runner records `workspace_source` and `workspace_checkout_ref` into the
per-case output payload so you can audit how a workspace was chosen.

