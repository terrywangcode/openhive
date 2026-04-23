# OpenHive Architecture Guide

This is the short, canonical architecture map for coding agents and human
contributors. Use it before diving into implementation details.

For contributor-facing rationale and navigation, read:

- [`docs/project-layout.md`](project-layout.md)
- [`docs/DOC-ALIGNMENT.md`](DOC-ALIGNMENT.md)
- [`docs/runtime-contracts.md`](runtime-contracts.md)
- [`docs/private-docs-boundary.md`](private-docs-boundary.md)

Maintainers may also consult the private companion docs repo when needed, but
public-repo changes must not depend on that repo being available. See
[`docs/private-docs-boundary.md`](private-docs-boundary.md) for the local
layout convention and environment-variable overrides.

For current platform direction and public terminology, also read:

- [`docs/VERSIONING.md`](VERSIONING.md)
- [`docs/ROADMAP.md`](ROADMAP.md)
- [`docs/EXTENSIONS.md`](EXTENSIONS.md)
- [`docs/CHANNELS.md`](CHANNELS.md)
- [`docs/DOC-ALIGNMENT.md`](DOC-ALIGNMENT.md)
- [`docs/runtime-contracts.md`](runtime-contracts.md)

## System Shape

OpenHive is a general-purpose business Agent platform with three main layers:

- `server/` — the FastAPI backend, agent runtime, gateway, sandbox, and DB code
- `web/` — the Next.js dashboard
- `packages/shared/` — shared API contracts used by both backend and frontend

The backend is the architectural center. Frontend changes must preserve the
contracts defined in `packages/shared/`.

## Non-Negotiable Invariants

- `HiveAgent` is the only agent runtime. Keeper, Scout, and Queen are configured
  instances, not separate runtime classes.
- `ScopedDB` is the only path for scoped data access. Do not bypass scope
  filtering with ad hoc session queries in upper layers.
- `server/hive/` stays scenario-agnostic. Business-specific behavior belongs in
  plugins or skills.
- Gateway flows are LLM-free. The one exception is the sandbox dev-task relay in
  `server/hive/gateway/dev_task_relay.py`, which proxies model access while
  keeping real vendor secrets in gateway memory.
- The gateway-only secret boundary is the intended runtime contract. In the
  current `preview_local` path, this is already true for relay-backed sandbox
  model access and the explicitly isolated agent-runtime path. The default
  in-process `LocalAgentPool` path now uses gateway-mediated relay calls too,
  but it still shares one process with the gateway and should not be documented
  as a completed process-boundary isolation model.
- Agent lifecycle orchestration goes through the `AgentPool` abstraction. Treat
  concrete pool implementations as composition-root details.
- Runtime pool selection happens only in `server/hive/main.py`. `HIVE_POOL_BACKEND=local`
  keeps the in-process `LocalAgentPool`, while `HIVE_POOL_BACKEND=container`
  selects `ContainerAgentPool` and then chooses a concrete isolated-runtime
  backend through `HIVE_CONTAINER_RUNTIME_BACKEND`.
- Shared contracts under `packages/shared/` must not depend on backend or
  frontend application code.
- Shared/dashboard contracts should stay scenario-agnostic. Template-specific
  metrics or fields should use extension/template-owned surfaces instead of
  platform-level names.

## Module Boundaries

### Backend

- `server/hive/agent/` — unified runtime, provider abstraction, managed
  conversation-model settings, prompt assembly, memory, and tools
- `server/hive/gateway/` — long-running control plane, routing, auth, webhook
  handling, schedulers, and dashboard API
- `server/hive/pool/` — agent lifecycle implementations behind `AgentPool`
- `server/hive/db/` — models, migrations, scoped queries, and persistence
- `server/hive/plugins/` — business-specific extensions injected into the
  runtime
- `server/hive/skills/` — shared skill execution engine
- `server/hive/container/` and `server/hive/sandbox/` — sandbox and container
  task execution surfaces

### Frontend

- `web/src/app/` — routes and page-level UI
- `web/src/components/` — reusable client UI
- `web/src/lib/api.ts` — typed API layer; components should not perform ad hoc
  fetches

### Shared Types

- `packages/shared/api_types.py` — source of truth for the Python API schema
- `packages/shared/api_types.ts` — generated TypeScript contract mirror

## Dependency Rules

- Higher-level modules may depend on lower-level modules, but lower-level
  modules must not depend on application entrypoints.
- `packages/shared/` must not import `server/`, `web/`, or `hive.*`.
- Dashboard components must use the shared API layer and shared contracts rather
  than duplicating schemas or making raw `fetch()` calls.
- Gateway code must not directly import model SDKs or runtime provider modules,
  except for the relay entrypoint noted above.
- Files outside `server/hive/pool/` and `server/hive/main.py` should not import
  concrete pool implementations such as `LocalAgentPool` or `ContainerAgentPool`.
- Tool modules must use scope-bound `ScopedDB` for scoped data access; platform
  exceptions must stay isolated to Queen-only tooling.
- Plugin modules must not import SQLAlchemy statements or ORM models directly.
  If a plugin needs data, move the query into `hive.db.queries` or fetch it
  through scoped application services.
- When backend API models change, the generated artifacts in `packages/shared/`
  must be regenerated in the same change.

## Model Configuration Rules

- `MODEL_REGISTRY` is capability metadata for provider routing and context
  limits. It is not a live pricing table.
- `LLMConfig.provider` can force explicit provider selection; when set, routing
  does not depend on model autodetection alone.
- Managed AI settings under `server/hive/agent/ai_settings.py` govern agent
  conversation models for Keeper, Scout, and Queen.
- Task or skill models remain separate from agent conversation settings. Keep
  those choices in skill config or `business_config`, not in the managed agent
  settings hierarchy.

## Memory Contract

OpenHive's supported memory contract has three distinct surfaces:

- project-shared durable files under `projects/<project_id>/` within the configured runtime workspace
- agent-scoped durable continuity state stored by the runtime
- session-local working memory used only for the active run

### Project-shared durable files

These files are part of the current operator-facing contract:

- `IDENTITY.md` - stable agent identity and standing instructions that should
  survive compaction
- `MEMORY.md` - durable project facts, decisions, and working knowledge
- `HEARTBEAT.md` - Keeper's editable scheduled inspection checklist
- `SCOUTS_REGISTRY.md` - Scout registry and related runtime-managed metadata
- `memory/YYYY-MM-DD.md` - recent durable log entries written by the runtime

Edit guidance:

- edit `IDENTITY.md` when you want to change durable identity or role guidance
- edit `MEMORY.md` when you want to record stable project knowledge
- edit `HEARTBEAT.md` when you want to change Keeper's scheduled review pattern
- treat `SCOUTS_REGISTRY.md` as runtime-managed state unless a recovery task
  explicitly requires manual repair

### Runtime-managed continuity state

These surfaces are real parts of the current runtime, but they are not normal
project docs:

- persisted session summaries for cross-run continuity of the same agent
- post-run review candidates persisted as reviewable runtime continuity records
- session scratch memory for short-lived working context inside an active
  session
- checkpoints and run metadata for crash recovery, provenance, and
  observability

The key boundary is:

- project files shape shared durable behavior for the project
- runtime-managed continuity state helps one agent or one session continue work
- session-local working memory must not be treated as durable project memory by
  default

### Contract boundary

The public contract described here is the supported OpenHive contract today.
Do not assume compatibility with memory-file conventions from other agent
systems unless this repo documents them explicitly.

### Extending memory-like surfaces

Before adding any new memory-like file or prompt surface, classify it first:

- project-shared durable memory
- runtime-managed continuity state
- operator personalization or setup metadata

New surfaces are not part of the supported contract until their ownership,
write path, prompt-injection behavior, and durability are documented.

## Runtime Contract Layer

For prompt assembly, compaction, hook design, and future memory-surface
expansion, use [`docs/runtime-contracts.md`](runtime-contracts.md) as the
runtime contract reference.

## Architecture Review Checklist

Before merging a structural change, verify:

- the change preserves the `HiveAgent` single-runtime model
- scoped data access still goes through `ScopedDB`
- gateway code remains control-plane only
- business-specific terms did not leak into generic runtime modules
- shared contracts changed in a coordinated way across backend and frontend

For a mechanical check of the current enforced rules, run:

```bash
python3 scripts/validate.py quick
```
