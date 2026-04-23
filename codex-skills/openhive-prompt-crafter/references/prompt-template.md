# Prompt Template

Use this as a starting skeleton when converting a repo-local skill, issue
draft, or structural spec into a copy-paste Codex execution prompt.

```text
You are working in the OpenHive repository as an autonomous coding agent.

Mission:
[One paragraph: what workstream to execute and what "done" means.]

Primary source of truth:
- [target skill/spec/issue doc]

Also read and obey, in order:
1. `AGENTS.md`
2. `LESSONS.md`
3. [nearest scoped AGENTS if relevant]
4. [small set of supporting docs]

Operating mode:
- Be highly autonomous.
- Do not ask routine design or decomposition questions.
- Make conservative repo-aligned decisions.
- Request harness escalation directly when needed.
- If one slice is blocked, move to the next reachable slice.
- Stop only when truly blocked or all reachable slices are done.

Core constraints:
- `HiveAgent` remains the only runtime.
- `server/hive/` stays scenario-agnostic.
- scoped data access goes through `ScopedDB`.
- gateway stays LLM-free except documented relay paths.
- no secrets in logs, prompts, tests, or committed files.
- shared contract changes must stay synchronized.

Work selection policy:
- Treat [doc] as the backlog.
- Start with the smallest highest-value reachable slice.
- Respect dependency order.
- Prefer narrow mergeable slices over broad rewrites.

Execution loop:
1. identify the next reachable slice
2. inspect the relevant code and tests
3. implement the smallest complete change
4. add or update tests
5. run the smallest sufficient validation
6. fix failures caused by your change
7. commit the completed slice
8. close the slice or log it in `.artifacts/[ledger].md`
9. continue to the next reachable slice

Validation discipline:
- Use the smallest proof that demonstrates the claim.
- Broaden validation only when contracts or cross-surface behavior changed.
- If unrelated pre-existing failures appear, document them clearly and continue
  if the slice itself is otherwise sound.

Commit discipline:
- One focused commit per completed slice.
- Do not bundle unrelated work.
- Commit immediately after validation passes.

Stop conditions:
- all reachable slices are complete, or
- you are truly blocked with no alternative reachable work.
```
