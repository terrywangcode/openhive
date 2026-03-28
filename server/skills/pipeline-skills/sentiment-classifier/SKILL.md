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
  production_prompt:
    type: string
    default: null
    description: "Active system prompt override (used in production run). If omitted, the script's built-in prompt is used."
  shadow_prompt:
    type: string
    default: null
    description: "Candidate prompt for shadow A/B testing. When set, ForagerRunner runs the pipeline a second time with this prompt, stores the diff in prompt_test_results, and never sends shadow results to users."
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
