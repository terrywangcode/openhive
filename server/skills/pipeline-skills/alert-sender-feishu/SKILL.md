---
name: alert-sender-feishu
version: 1.0.0
description: Evaluates alert conditions against classification results and sends Feishu webhook alerts.
skill_type: pipeline
pipeline_stage: alert
config_schema:
  conditions:
    type: list
    default: []
    description: |
      Alert condition list. Each condition: {type, threshold/keywords, severity, webhook_env}
      type: "negative_count" | "crisis_keyword"
  feishu_app_id:
    type: string
    default: "${FEISHU_APP_ID}"
  feishu_app_secret:
    type: string
    default: "${FEISHU_APP_SECRET}"
---

# alert-sender-feishu

Forager pipeline skill. Reads `stage_results["sentiment-classifier"]` and sends alerts if conditions trigger.

## Input
`stage_results.sentiment-classifier.classified` — list of classified items
`stage_results.sentiment-classifier.stats` — aggregated stats

## Output
```json
{
  "alerts_sent": 2,
  "triggered_conditions": ["negative_count", "crisis_keyword"],
  "error": null
}
```
