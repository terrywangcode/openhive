---
name: document-reader-pdf
version: 1.0.0
description: Read and summarize local PDF files through a read-only skill entrypoint.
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
  - pdf
  - file-reading
config_schema:
  file_path:
    type: string
    description: Absolute or current-working-directory-relative path to the local PDF file.
---

# document-reader-pdf

Read-only PDF extraction for local operator documents. Provide `context.file_path`
or `config.file_path` when calling the skill.
