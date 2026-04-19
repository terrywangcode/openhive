---
name: document-reader-xlsx
version: 1.0.0
description: Read and summarize local XLSX workbooks through a read-only skill entrypoint.
skill_type: handler
compatible_group_types:
  - internal
  - client
compatible_agent_roles:
  - keeper
  - scout
network_access: false
capabilities:
  - document
  - xlsx
  - spreadsheet
  - file-reading
config_schema:
  file_path:
    type: string
    description: Absolute or current-working-directory-relative path to the local XLSX file.
---

# document-reader-xlsx

Read-only XLSX extraction for local operator workbooks. Provide `context.file_path`
or `config.file_path` when calling the skill.
