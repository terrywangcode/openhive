---
name: intent-classifier-hybrid
version: 1.0.0
description: Rule-first + LLM-fallback intent classifier. Matches keyword rules first; falls back to LLM if confidence is below threshold.
skill_type: classifier
trigger_intent: "*"
compatible_group_types:
  - internal
  - client
capabilities:
  - routing.intent.classify
config_schema:
  rules:
    type: dict
    default: {}
    description: |
      Intent rule map. Keys are intent names, values are keyword lists.
      Example: {"query": ["多少", "几条", "统计"], "feedback": ["漏了", "错了"]}
  llm_model:
    type: string
    default: "claude-haiku-4-5-20251001"
  llm_threshold:
    type: float
    default: 0.7
  intents:
    type: list
    default: ["query", "feedback", "report", "blocked", "unknown"]
---

# intent-classifier-hybrid

Classifies user messages into intents using a rules-first strategy.

## Pipeline position
Runs after `pre-processor`, before `router`.

## Output

```json
{
  "intent": "query",
  "confidence": 0.95,
  "method": "rules",
  "matched_rule": "query",
  "error": null
}
```

## Configuration

Set `rules` at install time. Core does not hardcode business terms.
