---
name: prompt-eval-rubric
version: 1.0.0
description: Build a deterministic starter rubric for prompt-evaluation tasks without calling an LLM.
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
  - rubric-design
config_schema:
  task_description:
    type: string
    description: Optional evaluation task description.
  criteria:
    type: array
    description: Optional list of criterion names to include.
---

# prompt-eval-rubric

Generate a small, reviewable prompt-evaluation rubric with criterion weights,
score anchors, and checklist items derived from the task description.
