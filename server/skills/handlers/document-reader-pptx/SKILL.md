---
name: document-reader-pptx
version: 1.0.0
description: Read and summarize local PPTX slide decks through a deterministic, read-only skill entrypoint.
skill_type: handler
compatible_group_types:
  - internal
  - client
compatible_agent_roles:
  - keeper
  - scout
network_access: false
capabilities:
  - pptx
  - presentation
  - file-reading
config_schema:
  file_path:
    type: string
    description: Absolute or current-working-directory-relative path to the local PPTX file.
---

# document-reader-pptx

Read-only PPTX extraction for local presentation-review workflows. Provide
`context.file_path` or `config.file_path` when calling the skill.
