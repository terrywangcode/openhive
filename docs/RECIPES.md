# OpenHive Governed Recipes

OpenHive uses governed recipes to give workspace tasks a reusable execution
shape without exposing unrestricted host-shell access.

Related docs:

- `docs/CAPABILITIES.md` for the capability layer recipes depend on
- `docs/EXTENSIONS.md` for how recipes relate to plugins, skill packs, and bundles
- `docs/ARCHITECTURE.md` for the boundary between runtime, sandbox policy, and higher-level recipes

## What A Recipe Does

A recipe packages:

- the intended task category
- a default execution profile id
- the capabilities the task depends on
- the kinds of preview artifacts the task should be able to produce

Recipes do not replace the sandbox policy layer. They sit above it and give the
task creation path a stable way to say "this is a prompt eval task" or "this is
a dashboard preview task."

## Built-In Recipes

### `recipe.tabular_analysis`

- default profile: `profile.tabular_transform`
- task type: `analysis`
- preview artifact: `tabular-analysis-preview.md`

Use this recipe when a governed task should inspect spreadsheets, CSV files, or
other tabular inputs and produce a readable analysis plan before deeper
automation.

### `recipe.prompt_eval`

- default profile: `profile.prompt_eval`
- task type: `prompt_eval`
- preview artifact: `prompt-eval-preview.md`

Use this recipe when a governed task should stage evaluation cases, rubrics, and
early scorecard structure for prompt iteration.

### `recipe.web_dashboard_builder`

- default profile: `profile.web_preview_build`
- task types: `build_site`, `deploy_preview`
- preview artifact: `web-dashboard-preview.html`

Use this recipe when a governed task should prepare a dashboard or preview-site
build inside the workspace lane.

## Current Scope

The initial recipe slice is intentionally small:

- recipe selection is supported during dev-task creation
- the selected recipe is stored with the task metadata
- backend artifact collection emits a recipe-specific preview scaffold

Future work can add stricter profile enforcement, richer command allowlists, and
bundle or blueprint defaults on top of the stable ids introduced here.
