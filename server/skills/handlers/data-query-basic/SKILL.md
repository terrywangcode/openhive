---
name: data-query-basic
version: 1.0.0
description: Handles basic data queries by calling the Keeper proxy API. Supports counts, top-N lists, and trend queries.
skill_type: handler
trigger_intent: "query"
compatible_group_types:
  - internal
  - client
network_access: true
capabilities:
  - routing.handle.query
config_schema:
  allowed_queries:
    type: list
    default: ["signal_count", "top_items", "trend"]
  max_results:
    type: integer
    default: 20
  proxy_url:
    type: string
    default: "${KEEPER_PROXY_URL}"
---

# data-query-basic

Handles basic data queries from group members. Calls the Keeper proxy API to fetch results.

## Pipeline position
Invoked by `router` when `intent = "query"`.

## Output

```json
{
  "result": "Today: 45 total items, 12 flagged signals (26.7%)",
  "query_type": "signal_count",
  "reply": "今天共 45 条，其中重点信号 12 条 (26.7%)",
  "error": null
}
```

## Security
This skill NEVER connects to the database directly.
All data access goes through the Keeper proxy (KEEPER_PROXY_URL).
