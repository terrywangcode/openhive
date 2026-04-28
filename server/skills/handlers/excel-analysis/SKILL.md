---
name: excel-analysis
version: 1.0.0
description: Inspect local XLSX or CSV files and return deterministic sheet, column, formula, and numeric summaries.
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
  - tabular-analysis
  - file-reading
config_schema:
  file_path:
    type: string
    description: Absolute or current-working-directory-relative path to a local .xlsx or .csv file.
  max_rows_per_sheet:
    type: integer
    description: Optional row cap per sheet for bounded previews.
---

# excel-analysis

Read a local spreadsheet and return a compact workbook profile: sheets, headers,
sample rows, formulas, inferred column types, and numeric aggregates.
