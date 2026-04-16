# Agent Module

## What This Directory Is
Unified agent runtime. `HiveAgent` is the ONLY agent class. Keeper/Scout/Queen are all instances of it.

## Key Files
- `runtime.py` — HiveAgent: core agent loop (prompt → LLM → tools → response cycle)
- `config.py` — AgentConfig / MemoryConfig / LLMConfig + factory functions
- `scope.py` — AgentScope: isolation boundary (set at creation, immutable at runtime)
- `memory.py` — MemorySystem: layered loading (MEMORY.md → role files → date logs → GLOBAL.md)
- `llm.py` — LLMClient: wraps the provider registry
- `context.py` — ContextManager: context window management (protected zone + fill + compact + overflow fallback)

## Design Docs
See the maintainer-only `agent-loop-design.md` design doc in the private
companion docs repo for implementation details.

## Red Lines
- `HiveAgent.run()` is the ONLY agent loop entry point. Never implement LLM call loops elsewhere.
- `AgentConfig.tools` determines which tools an agent can call. Never bypass ToolRegistry.
- `ContextManager.fit_messages()` MUST run before every LLM call to prevent context overflow.
- `MemorySystem.vector_store` is None in MVP. Guard related code with `if self.vector_store:`.

## Module Dependencies
- runtime.py depends on pool/ for AgentPool lifecycle management
- runtime.py depends on db/scoped.py for ScopedDB operations
- runtime.py depends on gateway/credential_proxy.py for credential access
- tools/ implementations may depend on plugins/ and skills/
