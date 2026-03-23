---
name: sentiment-classifier
version: 1.0.0
description: Batch-classifies fetched items by sentiment and category using LLM. Wraps external content before passing to LLM.
skill_type: pipeline
pipeline_stage: classify
config_schema:
  model:
    type: string
    default: "claude-haiku-4-5-20251001"
  labels:
    type: dict
    default:
      sentiment: ["positive", "neutral", "negative", "complaint"]
      category: ["quality", "price", "service", "safety", "competitor", "other"]
  batch_size:
    type: integer
    default: 20
  confidence_threshold:
    type: float
    default: 0.7
  source_name:
    type: string
    default: "data_platform"
---

# sentiment-classifier

Forager pipeline skill. Reads raw items from `stage_results["fetch"]` and classifies each one.

## Input
`stage_results.fetch.items`: list of `{"id": str, "text": str, "created_at": str}`

## Output
```json
{
  "classified": [
    {"id": "...", "text": "...", "sentiment": "negative", "category": "safety", "confidence": 0.92}
  ],
  "stats": {"total": 50, "negative": 12, "neutral": 30, "positive": 8},
  "error": null
}
```
