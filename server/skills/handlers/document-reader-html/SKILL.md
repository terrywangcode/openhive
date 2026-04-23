---
name: document-reader-html
version: 1.0.0
description: Read and summarize local HTML pages through a deterministic, read-only skill entrypoint.
skill_type: handler
compatible_group_types:
  - internal
  - client
compatible_agent_roles:
  - keeper
  - scout
network_access: false
capabilities:
  - browser-local
  - html
  - file-reading
config_schema:
  file_path:
    type: string
    description: Absolute or current-working-directory-relative path to the local HTML file.
---

# document-reader-html

Read-only HTML extraction for local page-inspection workflows. Provide
`context.file_path` or `config.file_path` when calling the skill.
