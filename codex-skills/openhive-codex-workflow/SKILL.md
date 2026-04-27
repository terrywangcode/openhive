---
name: openhive-codex-workflow
description: "Coordinate Codex on OpenHive using repo-local read order, workflow routing, dependency-aware task decomposition, and fresh-session serial/parallel sub-agent orchestration. Use when Codex needs to start a substantial OpenHive task, choose the right existing repo-local workflow, break work into self-contained slices, assign disjoint write scopes, and execute the next reachable lanes without violating architecture, validation, or trust-boundary rules."
---

# OpenHive Codex Workflow

Use this skill as the OpenHive entrypoint when the task is large, ambiguous,
cross-cutting, or likely to benefit from serial plus parallel execution waves.
Treat `openhive` as the source of truth. Do not orchestrate the repo from
generic delegation advice alone.

## Read Order

Before planning or delegating work, read in this order:

1. `AGENTS.md`
2. `LESSONS.md`
3. the nearest scoped `AGENTS.md` for the area you will touch
4. this skill
5. the smallest matching repo-local workflow skill
6. the smallest supporting docs needed for the chosen workflow

Route to the matching workflow skill early:

- implementation or bug fix:
  `codex-skills/openhive-implementation-workflow/SKILL.md`
- review, audit, release hardening, or issue shaping:
  `codex-skills/openhive-review-workflow/SKILL.md`
- rough requirements, backlog shaping, or task breakdown:
  `codex-skills/openhive-structural-spec/SKILL.md`
- public docs, website, marketplace, or shared public context:
  `codex-skills/openhive-public-surfaces/SKILL.md`
- copy-paste execution prompt creation:
  `codex-skills/openhive-prompt-crafter/SKILL.md`

Do not keep all workflow skills in context at once. Read only the one that owns
the current phase.

## When To Use

Use for requests like:

- "work on OpenHive autonomously"
- "break this large task into parallelizable slices"
- "orchestrate sub-agents on this repo"
- "figure out the next reachable slice and keep going"
- "coordinate implementation, tests, and docs across multiple areas"

Do not use for a small, well-scoped single-file change when one of the
specialized workflow skills already covers the task directly.

## Operating Model

Keep these roles separate:

- the main agent owns task routing, dependency mapping, interface decisions,
  integration, validation choice, and final reporting
- sub-agents own narrow, self-contained implementation or investigation tasks
- use parallelism only for disjoint lanes; serialize shared contracts,
  architecture choices, and final integration

Default sequence:

1. route the request to the right OpenHive workflow
2. define the smallest reachable slice
3. classify work as `local_now`, `parallel_worker`, `parallel_explorer`, or
   `serial_after`
4. lock any interface or contract that other lanes depend on
5. spawn fresh-session sub-agents only for independent lanes
6. integrate and validate after each wave
7. re-plan before starting the next wave

## Decomposition Rules

Break work into units that are:

- self-contained enough to finish without another planning pass
- owned by one subsystem, module cluster, or test surface
- validated by one clear proof path
- narrow enough to avoid overlapping write scopes

For each task unit, define all of:

1. objective
2. minimal context
3. allowed files or ownership boundary
4. constraints and invariants
5. success criteria
6. required validation

Prefer splits by:

- backend vs frontend vs shared contract
- feature slice vs regression tests vs docs follow-through
- one bounded issue draft or protocol step at a time

Avoid splits by:

- vague concerns such as "clean up the backend"
- overlapping files
- architecture decisions that are still moving
- shared-contract changes before the contract is fixed

Only create parallel lanes when the write scopes are disjoint.

## Sub-Agent Rules

Fresh session is the default:

- use `fork_context: false` unless the worker truly needs full thread history
- pass only task-local context, not the whole conversation
- give every worker explicit file ownership
- tell every worker it is not alone in the codebase and must not revert others'
  edits
- require every worker to report changed files, summary, validation, and open
  questions

Prefer these worker types:

- `worker`: bounded implementation in a disjoint write scope
- `explorer`: one specific codebase question when the answer can unblock the
  main plan without editing code

Keep the main agent local for:

- immediate blockers on the critical path
- architecture or interface decisions
- cross-lane merge decisions
- repo-root validation and final follow-through

If you need prompt skeletons for workers or integration waves, read
`references/subagent-orchestration-template.md`.

## Wave Pattern

For large OpenHive tasks, use phased waves:

### 1. `route-and-inspect`

1. identify the owning workflow skill
2. inspect the smallest relevant code, tests, and docs
3. decide whether the next move is local or parallel

### 2. `local-blocker`

Use the main agent to resolve the first blocker when it defines interfaces,
proof expectations, or file boundaries for the rest of the work.

### 3. `parallel-wave`

Spawn workers only for lanes that:

- have stable interfaces
- have disjoint write scopes
- do not require shared architectural judgment on every step

### 4. `integration-wave`

After workers return:

1. review changes quickly
2. reconcile interfaces and tests
3. run the narrowest proving validation
4. decide the next reachable slice

### 5. `follow-through`

Update tests, docs, issue notes, or `.artifacts/` protocol files when the
current slice changes contributor expectations or leaves environment-gated proof
for later.

## OpenHive-Specific Guardrails

Always preserve these invariants while orchestrating:

- `HiveAgent` remains the only agent runtime
- `server/hive/` remains scenario-agnostic
- scoped database access goes through `ScopedDB`
- gateway flows remain LLM-free except for documented relay paths
- reusable secrets do not leak into logs, prompts, tests, or committed files
- agent lifecycle operations go through `AgentPool` abstractions
- `packages/shared/` changes stay synchronized across server and web

Also keep these repo rules active:

- use strict typing and fail loudly with typed exceptions
- use Pydantic v2 at external boundaries
- prefer minimal diffs over broad rewrites
- put debug byproducts and resumable ledgers under `.artifacts/`
- treat runtime workspace state as mutable instance data, not source

For large workstreams, use the OpenHive proof vocabulary:

- `source_only`
- `tested`
- `live_proven`
- `blocked_by_environment`

Do not claim a stronger proof level than the evidence supports.

## Validation Discipline

Choose validation from the workflow that owns the current slice:

- implementation work: use
  `codex-skills/openhive-implementation-workflow/SKILL.md`
- review and hardening: use
  `codex-skills/openhive-review-workflow/SKILL.md`
- public-surface updates: use
  `codex-skills/openhive-public-surfaces/SKILL.md`

General rule:

1. run the narrowest useful validation loop while iterating
2. run the stronger repo-root path when the touched surface requires it
3. if proof is blocked by environment, say so explicitly and record the next
   required check

## Output Shape

When using this skill, report:

1. chosen workflow skill and current phase
2. task units and their dependency order
3. which lanes stayed local vs parallel
4. validation run or still required
5. remaining blockers, proof gaps, or next reachable slice
