---
name: router
version: 1.0.0
description: Routes the normalised message to the correct handler based on classified intent.
skill_type: core
trigger_intent: "*"
compatible_group_types:
  - internal
  - client
config_schema:
  intent_skill:
    type: string
    default: "intent-classifier-hybrid"
  handler_map:
    type: dict
    default:
      query: "data-query-basic"
      feedback: "feedback-detector-sentiment"
      blocked: null
      unknown: null
---

# router

**Core skill — cannot be uninstalled.**

Reads the intent from a previous classification step and selects the next handler.

## Output

```json
{"selected_handler": "data-query-basic", "intent": "query", "skip_response": false, "error": null}
```
