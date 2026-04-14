# Memory Ownership Model

> Date: 2026-04-04
> Scope: ownership and promotion rules across project, agent, and session memory
> Related issue: `#76`

## Purpose

OpenHive now has multiple memory-like surfaces:

- project-shared durable files
- agent-scoped persistence rows
- session-local scratch summaries

Without explicit ownership rules, future multi-agent work would blur what is
shared, what is local, and what can be promoted.

This document defines the current ownership model used by the runtime.

## Layer Model

OpenHive memory is divided into three ownership layers.

### 1. Project-shared durable memory

Examples:

- `projects/<project_id>/MEMORY.md`
- `projects/<project_id>/IDENTITY.md`
- `projects/<project_id>/HEARTBEAT.md`
- `projects/<project_id>/memory/YYYY-MM-DD.md`
- `projects/GLOBAL.md` when present

Owner:

- the project runtime as a whole
- operationally, Keeper is the canonical writer unless a future policy says otherwise

Characteristics:

- shared across future runs in the same project
- intended to hold durable facts, operating instructions, and recent durable logs
- must remain compatible with file-backed and DB-backed storage via `MemoryStore`

### 2. Agent-scoped durable state

Examples:

- `agent_session_summaries`
- `agent_checkpoints`
- `agent_memory_entries`

Owner:

- one concrete agent identity (`agent_id`) inside one project scope

Characteristics:

- durable across runs, but not globally shared memory
- used for continuity, recovery, provenance, and audit
- may describe project memory, but does not itself become project-shared memory

### 3. Session-local scratch memory

Examples:

- `MemorySystem._session_scratch`
- in-flight message context that survives trimming within the current session

Owner:

- one live runtime session for one agent

Characteristics:

- local working state
- useful for current goals, unresolved questions, and short-lived tool findings
- must not be treated as durable project memory by default

## Ownership Rules

### Project-shared durable memory

- belongs to the project scope, not to any one Scout or transient worker
- is the only layer that should shape future project-level behavior for all agents
- should be promoted deliberately through memory extraction flows, not by copying raw transcripts

### Agent-scoped durable state

- belongs to the specific agent that produced it
- can inform continuity for that same agent on future runs
- must not be merged into another agent's private state implicitly
- can serve as evidence or input for promotion decisions, but is not itself the promoted result

### Session-local scratch memory

- belongs only to the current active session
- can be refreshed frequently because it is cheap to replace
- should remain isolated from durable project memory unless an explicit promotion path fires

## Promotion Paths

Promotion is one-way and explicit.

### Session local -> agent durable

Use when:

- the current session needs semantic continuity across runs for the same agent

Current mechanism:

- runtime refreshes session scratch during active work
- runtime persists semantic continuity into `agent_session_summaries`

### Session local or raw conversation -> project durable

Use when:

- a fact should survive future sessions and be shared as project memory

Current mechanism:

- pre-compaction durable-memory flush
- `save_on_release()`
- Scout release-time promotion writes bounded group continuity facts into the
  runtime-managed block inside the group's `MEMORY.md`
- durable project log appends in `memory/YYYY-MM-DD.md`
- optional compaction back into `MEMORY.md`

### Agent durable -> project durable

Use when:

- agent-scoped evidence proves a fact is stable enough to become project memory

Rule:

- promotion must pass through an explicit extraction or summarization step
- direct replication of agent tables into project memory is forbidden

## Conflict and Merge Policy

- project-shared durable memory has one canonical target per project; future multi-agent writers must coordinate through runtime policy, not ad hoc file writes
- agent-scoped durable state never auto-merges across `agent_id` boundaries
- session-local scratch memory is replaceable and therefore has no merge semantics
- provenance rows may record many contributing runs, but ownership of the resulting durable memory still belongs to the project layer once promoted

## Scope Isolation Compatibility

- project-shared memory is scoped by `project_id`
- Scout-specific state remains further constrained by `group_id` where applicable
- agent-private durable state is keyed by `agent_id` and stays inside the same project scope
- all DB-backed persistence must continue to go through `ScopedDB`

## Operational Guidance

- treat project durable memory as shared product state
- treat agent durable state as continuity and audit state
- treat session scratch as disposable working state
- only promote upward when the fact becomes broadly reusable or semantically stable

## Non-Goals

This model does not yet define:

- external memory synchronization
- cross-project shared memory
- automatic conflict resolution between concurrent persistent workers
- child-agent delegation merge rules beyond the current no-child default
