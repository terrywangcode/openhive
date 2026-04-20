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
    description: Optional explicit classifier stage name override.
  intent_capability:
    type: string
    default: "routing.intent.classify"
  installed_skills:
    type: list
    default: []
    description: Installed skill metadata entries with `name` and `capabilities`.
  handler_map:
    type: dict
    description: Optional explicit intent -> handler stage name overrides.
  handler_capabilities:
    type: dict
    default:
      query: "routing.handle.query"
      feedback: "routing.handle.feedback"
      blocked: null
      unknown: null
---

# router

**Core skill — cannot be uninstalled.**

Reads the intent from a previous classification step and selects the next handler.

## Output

```json
{"selected_handler": "resolved-handler-name", "intent": "query", "skip_response": false, "error": null}
```
