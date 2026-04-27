# OpenHive Sub-Agent Orchestration Template

Use these templates only when the task is large enough to justify orchestration.
Keep the final prompts short and task-local.

## Task Unit Checklist

Every unit should answer:

1. what outcome is required
2. which files may change
3. what repo invariants matter
4. what validation proves the unit
5. what must be returned to the main agent

If any of those are unclear, keep the work local until the boundary is clear.

## Worker Template

```text
Fresh-session worker task.

Objective:
[one concrete goal]

Allowed files:
[path 1]
[path 2]

Context:
- [fact 1]
- [fact 2]
- [fact 3]

Constraints:
- minimal diff
- preserve existing OpenHive patterns
- you are not alone in the codebase
- do not revert others' edits
- do not touch files outside your scope unless absolutely necessary

Success criteria:
- [observable outcome 1]
- [observable outcome 2]

Validation:
- [targeted test, build, or lint command]

Return:
- changed files
- concise summary
- validation run
- open questions or risks
```

## Explorer Template

```text
Fresh-session explorer task.

Question:
[one bounded codebase question]

Look at:
- [path 1]
- [path 2]

Return:
- answer
- evidence with file references
- risks or follow-up checks

Do not edit files.
```

## Wave Summary Template

```text
Phase:
[route-and-inspect | local-blocker | parallel-wave | integration-wave | follow-through]

Completed:
- [lane or slice]

Still blocked by:
- [dependency or environment limit]

Next reachable slice:
- [smallest useful next move]

Proof level:
- [source_only | tested | live_proven | blocked_by_environment]
```

## Parallelism Rules Of Thumb

- parallelize only disjoint write scopes
- serialize interface decisions and final integration
- keep the critical-path blocker local when the next step depends on it
- prefer two to four workers over a large fan-out
- re-plan after each completed wave
