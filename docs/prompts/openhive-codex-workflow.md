# OpenHive Codex Workflow Prompts

This file provides copy-paste prompts for large, ambiguous, or multi-lane
OpenHive work where Codex should route the task, break it into dependency-aware
slices, and orchestrate fresh-session sub-agents safely.

If you are using Codex in this repository, prefer the repo-local workflow file:

- `codex-skills/openhive-codex-workflow/SKILL.md`

Note: this is a checked-in repo workflow file, not a current Codex CLI
`$openhive-codex-workflow` shortcut. Open the file directly and ask Codex to
follow it.

## Quick Prompts

### Master orchestration prompt

```text
Open `codex-skills/openhive-codex-workflow/SKILL.md` and use it as the top-level workflow for this task.

Before acting:
1. read `AGENTS.md`
2. read `LESSONS.md`
3. read the nearest scoped `AGENTS.md` for any files you expect to touch
4. route to the smallest matching repo-local workflow skill for the current phase

Mission:
Work this OpenHive task to the next truthful proof boundary using repo-grounded judgment.
If the task is large or ambiguous, decompose it into the smallest self-contained units,
identify dependencies, keep critical-path decisions local, and use fresh-session sub-agents
only for independent lanes with disjoint write scopes.

Execution rules:
- keep the main agent responsible for routing, dependency mapping, interface decisions,
  integration, validation choice, and final reporting
- use `fork_context: false` by default for sub-agents
- pass only task-local context to each sub-agent
- assign every sub-agent explicit file ownership
- tell every sub-agent it is not alone in the codebase and must not revert others' edits
- parallelize only independent lanes with stable interfaces
- serialize shared-contract decisions, architecture choices, and final integration
- re-plan after each completed wave before spawning more workers

Required workflow:
1. choose the owning workflow skill for the current phase:
   - implementation or bug fix: `codex-skills/openhive-implementation-workflow/SKILL.md`
   - review or hardening: `codex-skills/openhive-review-workflow/SKILL.md`
   - requirement shaping or backlog decomposition: `codex-skills/openhive-structural-spec/SKILL.md`
   - public docs or downstream sync: `codex-skills/openhive-public-surfaces/SKILL.md`
2. inspect the smallest relevant code, tests, docs, and issue drafts
3. define the next reachable slice
4. classify work as `local_now`, `parallel_worker`, `parallel_explorer`, or `serial_after`
5. lock any interface or contract other lanes depend on
6. execute the next wave
7. integrate and validate
8. continue until blocked or the reachable backlog is done

OpenHive constraints:
- `HiveAgent` remains the only runtime
- `server/hive/` stays scenario-agnostic
- scoped DB access goes through `ScopedDB`
- gateway stays LLM-free except documented relay paths
- no secrets in logs, prompts, tests, fixtures, or committed files
- shared contract changes must stay synchronized across server and web
- use strict typing, explicit failure paths, and minimal diffs
- put local artifacts or resumable ledgers under `.artifacts/`

Validation discipline:
- use the narrowest proof that demonstrates the current claim
- broaden validation only when contracts or cross-surface behavior changed
- if proof is blocked by environment, say so explicitly and record the next required check
- do not overclaim proof beyond `source_only`, `tested`, `live_proven`, or `blocked_by_environment`

Output requirements for each wave:
- chosen workflow skill and current phase
- task units and dependency order
- which work stayed local vs parallel
- validation run
- blockers, proof gaps, and next reachable slice
```

### Break a huge task into execution lanes first

```text
Open `codex-skills/openhive-codex-workflow/SKILL.md` and use it.
Do not implement yet. First decompose this OpenHive task into dependency-aware,
self-contained units with explicit file ownership, success criteria, validation
paths, and proof levels. Mark each unit as `local_now`, `parallel_worker`,
`parallel_explorer`, or `serial_after`, and identify which lanes are parallel-safe
only if their write scopes remain disjoint.
```

### Run one orchestration wave, then stop for review

```text
Open `codex-skills/openhive-codex-workflow/SKILL.md` and use it.
Route this task to the right workflow, inspect the current repo truth, execute
only the next wave of local or parallel work, integrate the results, run the
narrowest proving validation, and then stop with a wave summary and the next
recommended slice.
```

### Run as a long-running autonomous workstream

```text
Open `codex-skills/openhive-codex-workflow/SKILL.md` and use it as the top-level workflow for this OpenHive workstream.

Mission:
Carry this task forward autonomously until the reachable backlog is done or the
only remaining work is truly blocked. Use repo-grounded judgment, keep proof
claims honest, and prefer narrow validated slices over broad rewrites.

Before acting:
1. read `AGENTS.md`
2. read `LESSONS.md`
3. read the nearest scoped `AGENTS.md` files for the areas you will touch
4. route each phase to the smallest matching repo-local workflow skill

Autonomy rules:
- do not ask routine design or decomposition questions
- make conservative repo-aligned choices
- keep the main agent responsible for routing, dependency mapping, interface
  decisions, integration, validation choice, and final reporting
- use fresh-session sub-agents with `fork_context: false` by default
- pass only task-local context to each sub-agent
- assign every sub-agent explicit file ownership
- tell every sub-agent it is not alone in the codebase and must not revert
  others' edits
- if one lane is blocked, move to the next reachable slice
- re-plan after each completed wave before spawning more workers

Execution loop:
1. inspect the current repo truth and choose the owning workflow skill
2. define the next reachable slice
3. classify work as `local_now`, `parallel_worker`, `parallel_explorer`, or `serial_after`
4. lock any interface or contract other lanes depend on
5. execute the current wave
6. integrate the results
7. run the narrowest sufficient validation
8. commit each completed, validated slice with a focused commit
9. if useful, keep concise resumability notes under `.artifacts/`
10. continue automatically until blocked or complete

Core constraints:
- `HiveAgent` remains the only runtime
- `server/hive/` stays scenario-agnostic
- scoped DB access goes through `ScopedDB`
- gateway stays LLM-free except documented relay paths
- no secrets in logs, prompts, tests, fixtures, or committed files
- shared contract changes must stay synchronized across server and web
- use strict typing, explicit failure paths, and minimal diffs
- do not overclaim proof beyond `source_only`, `tested`, `live_proven`, or `blocked_by_environment`

Commit and reporting discipline:
- one focused commit per completed slice
- do not bundle unrelated work
- after each wave, summarize the current phase, completed slices, validation,
  remaining blockers, and next reachable slice
- in the final response, list files changed, validation run, commits created,
  blocked items, and the truthful proof boundary reached
```

### Drive the work and emit issue or PR handoff notes after each wave

```text
Open `codex-skills/openhive-codex-workflow/SKILL.md` and use it.
Work this OpenHive task in dependency-aware waves, using fresh-session
sub-agents only for independent lanes. After each completed wave, produce a
maintainer-ready handoff note that can be pasted into a GitHub issue or PR.

Required handoff format after every wave:
- Phase
- Owning workflow skill
- Slices completed
- Files changed
- Validation run
- Commits created, if any
- Remaining blockers or proof gaps
- Next reachable slice

Handoff rules:
- keep the note concise and factual
- distinguish work completed in the wave from items still blocked
- cite file paths when referring to concrete changes
- say explicitly whether the proof level is `source_only`, `tested`,
  `live_proven`, or `blocked_by_environment`
- if the wave changed public behavior, validation workflow, or contributor
  expectations, call out the docs follow-through needed

Execution rules:
- keep the main agent local for routing, interface decisions, integration, and
  final validation choice
- use `fork_context: false` by default for sub-agents
- assign explicit file ownership to every sub-agent
- parallelize only disjoint write scopes
- serialize shared contracts, architecture decisions, and final integration
- stop only when blocked or the reachable backlog is done
```

### Run a large review or audit with parallel explorer lanes

```text
Open `codex-skills/openhive-codex-workflow/SKILL.md` and use it as the top-level workflow.
Route the task into `codex-skills/openhive-review-workflow/SKILL.md` for the active review phase.

Mission:
Run a large OpenHive review, audit, or release-hardening check using
dependency-aware review waves. Keep final judgment local, and use fresh-session
explorer sub-agents only for bounded codebase questions or independent evidence
gathering lanes.

Review orchestration rules:
- keep the main agent responsible for review scope, severity ranking, final
  findings, duplicate suppression, and follow-through recommendations
- use fresh-session explorer sub-agents with `fork_context: false` by default
- give each explorer one narrow question, the smallest relevant file set, and
  a no-edit rule
- parallelize only independent review questions such as architecture boundary
  checks, test coverage gaps, trust-boundary review, or docs/CI drift
- do not delegate the final findings write-up or severity ordering
- if a lane depends on another lane's evidence, keep it serial

Required workflow:
1. read `AGENTS.md`, `LESSONS.md`, and the nearest scoped `AGENTS.md`
2. open `codex-skills/openhive-review-workflow/SKILL.md`
3. choose the review mode: `pr-review`, `harness-check`,
   `release-hardening`, `issue-shaping`, or `review-and-follow-through`
4. identify the review questions that can run independently
5. spawn fresh-session explorer lanes only for those independent questions
6. integrate the evidence locally
7. produce findings first, ordered by severity, with file references
8. if requested, turn durable findings into issue-ready follow-through items

Output requirements:
- current review mode
- explorer questions spawned, if any
- findings first, ordered by severity
- open questions or assumptions
- follow-through items, if any
- proof gaps or environment-bound checks still required
```

### Start from a spec or issue draft, then execute it in orchestration waves

```text
Open `codex-skills/openhive-codex-workflow/SKILL.md` and use it as the top-level workflow.
Start by routing into `codex-skills/openhive-structural-spec/SKILL.md` to reconcile the spec or issue draft against current repo truth, then switch into the owning execution workflow for each phase.

Mission:
Take this OpenHive spec, issue draft, or backlog doc and carry it forward as an
execution workstream. First reconcile what is still open, then break the
remaining work into dependency-aware slices, and then implement the reachable
slices in serial and parallel waves without inventing a parallel planning
system.

Source-of-truth order:
1. `AGENTS.md`
2. `LESSONS.md`
3. nearest scoped `AGENTS.md`
4. the relevant issue draft, structural spec, or protocol file
5. `codex-skills/openhive-structural-spec/SKILL.md`
6. the owning execution skill for the current phase

Required workflow:
1. reconcile the spec or issue draft against current code, tests, docs, and
   local protocol files
2. remove or mark items already done, duplicate, superseded, or blocked by
   environment
3. produce only the incremental remaining worklist
4. classify each remaining slice as `local_now`, `parallel_worker`,
   `parallel_explorer`, or `serial_after`
5. choose the owning workflow skill for the current phase:
   - implementation or bug fix: `codex-skills/openhive-implementation-workflow/SKILL.md`
   - review or hardening: `codex-skills/openhive-review-workflow/SKILL.md`
   - public docs or downstream sync: `codex-skills/openhive-public-surfaces/SKILL.md`
6. lock interfaces or contracts before parallel execution
7. execute the next wave
8. integrate, validate, and continue until blocked or the reachable backlog is done

Execution rules:
- keep proof claims honest as `source_only`, `tested`, `live_proven`, or `blocked_by_environment`
- use fresh-session sub-agents with `fork_context: false` by default
- assign explicit file ownership to worker lanes
- commit completed, validated slices with focused commits
- if a spec item changes public behavior, validation expectations, or operator
  workflow, update the matching docs in the same wave
- keep resumability notes under `.artifacts/` only when helpful; do not invent
  a parallel backlog format

Output requirements:
- reconciled current state
- remaining worklist in dependency order
- slices completed in the current wave
- validation run
- commits created
- remaining blocked items and their proof level
- next reachable slice
```

## When To Use It

Use this workflow when you want Codex behavior that is:

- grounded in `AGENTS.md`, `LESSONS.md`, and OpenHive repo-local skills
- explicit about serial vs parallel lane boundaries
- conservative about architecture, contracts, trust boundaries, and proof claims
- able to use fresh-session workers without letting them overlap or drift
- structured enough to keep long-running workstreams resumable
