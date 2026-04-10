# Container Runtime Contracts

> Date: 2026-04-04
> Scope: baseline production contracts for agent, gateway, and sandbox container roles

## Purpose

OpenHive now has concrete container entrypoints for the three runtime roles that
matter for the current containerization transition:

- agent runtime containers
- gateway containers
- sandbox containers

This document makes their baseline contracts explicit before wider
K3s/Kubernetes rollout work.

## Shared invariants

- Every container role exposes `GET /healthz`.
- Health responses always include a stable `role` marker so orchestration can
  distinguish agent, gateway, and sandbox processes.
- Container entrypoints use `redirect_slashes=False` to avoid implicit 307/308
  behavior across reverse proxies.
- Isolation boundaries follow role ownership:
  - agent containers host one managed agent runtime
  - gateway containers host API/orchestration logic
  - sandbox containers host task execution and task-local storage

## Agent container contract

Entry file: `server/hive/container/agent_entrypoint.py`

### Startup

- The container boots a FastAPI app that can be created with or without an
  injected managed runtime.
- `ContainerAgentPool` treats this process as the remote runtime boundary for
  one agent.

### Required endpoints

- `GET /healthz`
- `POST /run`
- `POST /flush-memory`

### Health and readiness

- `GET /healthz` returns:
  - `status`
  - `role="agent"`
  - `workspace`
  - `runtime_ready`
- `runtime_ready=true` is the readiness signal that the managed agent runtime
  has been injected and can serve `/run`.
- `POST /run` and `POST /flush-memory` return `503` when the runtime is not
  configured yet.

### Workspace and volume assumptions

- The runtime reports `HIVE_WORKSPACE` through the health payload.
- The workspace mount belongs to the agent container only; sandbox task storage
  is not shared through this contract.

### Isolation boundary

- The container owns one remote `ManagedAgent` lifecycle at a time.
- Release-time persistence happens through `POST /flush-memory`, which the pool
  calls before stopping the container.

## Gateway container contract

Entry file: `server/hive/container/gateway_entrypoint.py`

### Startup

- The baseline gateway container boots a minimal FastAPI app for gateway-role
  liveness checks.
- The gateway remains the orchestration boundary for API, auth, and pool usage;
  it does not embed sandbox task execution logic.

### Required endpoints

- `GET /healthz`

### Health and readiness

- `GET /healthz` returns:
  - `status`
  - `role="gateway"`
- This baseline contract is intentionally minimal: readiness means the gateway
  process is up and identifiable as the gateway role.

### Workspace and volume assumptions

- The gateway contract does not require task-local repo, scratch, artifact, or
  log mounts.
- Persistent data access is expected through the platform services it already
  orchestrates rather than through a dedicated writable workspace volume.

### Isolation boundary

- Gateway code remains the control-plane surface.
- It does not own agent-turn execution or sandbox task-local storage.

## Sandbox container contract

Entry file: `server/hive/container/sandbox_entrypoint.py`

### Startup

- The sandbox container boots the reusable sandbox API via
  `create_app(session_factory=...)`.
- Startup requires a database URL that can build the async session factory used
  by persisted sandbox run state.

### Required endpoints

- `GET /healthz`
- reusable command endpoints under `/commands`
- dev-task orchestration endpoints under `/dev-tasks`

### Health and readiness

- `GET /healthz` returns:
  - `status`
  - `role="sandbox"`
- Runtime state is persisted so status polling and runtime-event reads can
  reconnect after process restarts.

### Workspace and volume assumptions

- Task-local storage defaults under `/sandbox/tasks`.
- Storage roles are separated into:
  - persistent repo workspace
  - task scratch
  - artifacts
  - logs
- Command-runtime scratch files can also live under `/sandbox/commands` when
  using the reusable local command service directly.

### Isolation boundary

- Sandbox containers own command execution, runtime events, artifact material,
  and task-local filesystem state.
- Approval/apply flows target the persistent repo workspace while keeping patch,
  logs, and scratch data in task-local storage.

## Operational implications

- `ContainerAgentPool` should only depend on the agent container HTTP contract,
  not a concrete Docker/Kubernetes client shape.
- Sandbox orchestration should target the reusable sandbox runtime surfaces
  instead of embedding execution details in product-facing APIs.
- Role-specific health payloads are the stable cross-container handshake for the
  current transition stage.
