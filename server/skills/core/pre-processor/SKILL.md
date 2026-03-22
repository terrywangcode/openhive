---
name: pre-processor
version: 1.0.0
description: Normalises incoming messages before the skill pipeline runs. Strips mentions, trims whitespace, detects language.
skill_type: core
trigger_intent: "*"
compatible_group_types:
  - internal
  - client
config_schema:
  strip_mentions:
    type: boolean
    default: true
  max_length:
    type: integer
    default: 2000
---

# pre-processor

**Core skill — cannot be uninstalled.**

Runs first in every Scout message pipeline. Produces a normalised message for downstream skills.

## Output

```json
{"normalised_message": "...", "original_message": "...", "language": "zh|en|unknown"}
```
