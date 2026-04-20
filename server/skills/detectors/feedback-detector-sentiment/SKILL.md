---
name: feedback-detector-sentiment
version: 1.0.0
description: Detects and classifies user feedback (miss reports, corrections, false positives) using LLM.
skill_type: detector
trigger_intent: "feedback"
compatible_group_types:
  - internal
  - client
capabilities:
  - routing.handle.feedback
config_schema:
  model:
    type: string
    default: "claude-haiku-4-5-20251001"
  feedback_types:
    type: list
    default: ["miss", "false_positive", "correction", "praise", "other"]
---

# feedback-detector-sentiment

Classifies feedback messages and extracts structured information for Keeper to act on.

## Pipeline position
Invoked by `router` when `intent = "feedback"`.

## Output

```json
{
  "feedback_type": "miss",
  "severity": "medium",
  "summary": "User reports a missed negative item",
  "reply": "已记录，Keeper 会处理这条反馈。",
  "error": null
}
```
