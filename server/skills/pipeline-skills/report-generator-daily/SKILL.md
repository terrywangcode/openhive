---
name: report-generator-daily
version: 1.0.0
description: Generates a daily summary report from classification results and sends it to configured Feishu groups.
skill_type: pipeline
pipeline_stage: report
config_schema:
  model:
    type: string
    default: "claude-haiku-4-5-20251001"
  report_groups:
    type: list
    default: []
    description: List of Feishu group chat IDs to send the report to
  include_top_negative:
    type: integer
    default: 5
    description: How many top negative items to include in the report
---

# report-generator-daily

Forager pipeline skill. Produces a daily markdown report and sends it to configured groups.

## Input
`stage_results.sentiment-classifier` — classification results and stats

## Output
```json
{
  "report_text": "# Daily Report ...",
  "groups_sent": 2,
  "error": null
}
```
