---
name: tabular-labeling
version: 1.0.0
description: Infer stable semantic labels for spreadsheet or CSV columns using headers and sample values.
skill_type: handler
compatible_group_types:
  - internal
  - client
compatible_agent_roles:
  - keeper
  - scout
network_access: false
capabilities:
  - spreadsheet
  - labeling
  - tabular-analysis
config_schema:
  file_path:
    type: string
    description: Absolute or current-working-directory-relative path to a local .xlsx or .csv file.
  max_rows_per_sheet:
    type: integer
    description: Optional row cap per sheet for bounded labeling samples.
---

# tabular-labeling

Inspect a local table and label columns as identifiers, dimensions, financial
metrics, volume metrics, ratios/scores, or generic numeric metrics.
