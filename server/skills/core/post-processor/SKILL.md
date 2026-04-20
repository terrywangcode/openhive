---
name: post-processor
version: 1.0.0
description: Formats the handler output into a user-facing reply string.
skill_type: core
trigger_intent: "*"
compatible_group_types:
  - internal
  - client
config_schema:
  max_reply_length:
    type: integer
    default: 1000
  no_result_message:
    type: string
    default: "No result available."
---

# post-processor

**Core skill — cannot be uninstalled.**

Runs last in the pipeline. Converts structured handler output to a plain-text reply.

## Output

```json
{"reply": "No result available.", "error": null}
```
