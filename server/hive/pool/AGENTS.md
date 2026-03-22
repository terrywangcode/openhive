# Pool Module

## What This Directory Is
Agent lifecycle management. Abstract interface + MVP local implementation.

## Key Files
- `base.py` — AgentPool abstract interface (get_or_create / release / list_agents)
- `local.py` — LocalAgentPool (MVP: in-process management, idle timeout release)

## Red Lines
- Upper-layer code (Gateway, Scheduler) MUST depend only on the `AgentPool` abstract interface.
  **NEVER** import `LocalAgentPool` directly.
- Same agent_id MUST NOT run concurrently. `get_or_create` handles mutual exclusion.
- `release()` MUST call `agent.memory.save_on_release()` before cleanup.
- Phase 2 ContainerAgentPool / K8sAgentPool just need to implement the same interface.
