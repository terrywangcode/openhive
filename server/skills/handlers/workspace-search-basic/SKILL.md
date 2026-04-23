---
name: workspace-search-basic
version: 1.0.0
description: Search a bounded local workspace corpus and return deterministic text hits.
skill_type: handler
compatible_group_types:
  - internal
  - client
compatible_agent_roles:
  - keeper
  - scout
network_access: false
capabilities:
  - search
  - workspace-search
  - file-reading
config_schema:
  workspace_root:
    type: string
    description: Absolute or current-working-directory-relative directory to search.
  query:
    type: string
    description: Case-insensitive text query to find.
  limit:
    type: integer
    default: 5
  path_glob:
    type: string
    default: "**/*"
---

# workspace-search-basic

Deterministic local workspace search. Provide `context.workspace_root` or
`config.workspace_root`, plus `query`, when calling the skill.
