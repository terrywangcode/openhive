# Runtime Policy Model

> Date: 2026-04-03
> Scope: concrete runtime policy layer for tools, memory, compaction, and future delegation
> Related issue: `#75`

## Purpose

OpenHive already had several runtime heuristics, but they were scattered across:

- `hive/agent/context.py`
- `hive/agent/memory.py`
- `hive/agent/tool_output.py`
- `hive/agent/tools/registry.py`

That made the behavior real, but not centrally defined.

This document defines the shared runtime policy envelope now used by the agent runtime.

For ownership boundaries between project-shared memory, agent-scoped durable
state, and session-local scratch state, see
`internal-docs/memory-ownership-model.md` (`#76`).

## Policy Surfaces

The runtime policy is split into four sub-policies:

### 1. Context policy

Owns:

- token safety margin
- reserved output budget
- protected recent-message count
- compaction trigger threshold
- dialogue/tool-history split ratio
- whether durable memory flush runs before compaction

### 2. Memory policy

Owns:

- memory loader order
- whether compact-mode loaders are enabled
- durable-memory compaction threshold
- session-scratch enablement
- session-scratch size and refresh cadence

### 3. Tool policy

Owns:

- PM-notification tool set
- tool-output microcompaction thresholds
- which artifact classes are compactable

### 4. Delegation policy

Owns:

- whether child-agent delegation is enabled
- max child depth
- scheduling mode

Current state:

- delegation is explicitly disabled
- this field exists so future child-agent work reuses the same runtime policy layer instead of inventing another parallel config path

## Current Wiring

One `RuntimePolicy` object is created in `HiveAgent.__init__()` and shared with:

- `ContextManager`
- `MemorySystem`
- `ToolRegistry`
- tool-output microcompaction

This means the current runtime now has one concrete policy envelope connecting:

- prompt/context trimming
- compaction timing
- memory loading and scratch refresh
- tool-output normalization
- future delegation

## Design Boundary

This policy layer does not implement every future feature now.

It exists to:

- centralize the current heuristics
- remove duplicated magic numbers
- give future memory, tool, and delegation work one shared configuration surface

It does not:

- add child-agent execution yet
- replace skill-level security policy
- replace sandbox execution policy
