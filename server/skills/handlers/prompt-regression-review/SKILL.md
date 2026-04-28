---
name: prompt-regression-review
version: 1.0.0
description: Compare baseline and candidate prompt outputs with deterministic phrase, length, and rubric checks.
skill_type: handler
compatible_group_types:
  - internal
  - client
compatible_agent_roles:
  - keeper
  - scout
network_access: false
capabilities:
  - prompt-evaluation
  - regression-review
config_schema:
  baseline_output:
    type: string
    description: Previous known-good output.
  candidate_output:
    type: string
    description: New output under review.
  expected_phrases:
    type: array
    description: Phrases expected in the candidate output.
  forbidden_phrases:
    type: array
    description: Phrases that must not appear in the candidate output.
---

# prompt-regression-review

Run a deterministic prompt-output regression check and return pass/fail findings
without external services.
