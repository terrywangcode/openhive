# Kubernetes Productization Implementation Plan

This plan translates the Kubernetes productization spec into an execution order
that keeps the critical path moving and avoids packaging work landing before the
runtime path is real.

Related docs:

- `docs/kubernetes-productization.md`
- `docs/issue-drafts/kubernetes-productization.md`
- `docs/kubernetes-productization-spec.md`
- `docs/kubernetes-productization-acceptance.md`

## Execution Principle

Do not start with Helm or installer polish.

The critical path is:

1. run the real platform in-cluster
2. make agent lifecycle real on Kubernetes
3. make Pipeline deployment real on Kubernetes
4. package the result

## Phase 1 - Full Platform Runtime

### Deliverables

- full Gateway runtime manifest path
- dashboard image and manifest path
- supported external PostgreSQL and migration strategy

### Likely code and doc touch points

- `deploy/k8s/`
- `Dockerfile.gateway`
- new dashboard container packaging files
- `docs/deploy-k8s.md`
- `docs/operations.md`
- `docs/getting-started.md`

### Blocking outcome

The platform must be reachable as an actual OpenHive deployment, not only as a
health-only baseline.

## Phase 2 - Runtime Orchestration

### Deliverables

- Kubernetes runtime backend for `ContainerAgentPool`
- pool selection setting and composition-root wiring

### Likely code touch points

- `server/hive/pool/container.py`
- new Kubernetes runtime backend module under `server/hive/pool/` or a nearby
  orchestration path
- `server/hive/main.py`
- targeted tests for runtime backend behavior and composition-root mode

### Blocking outcome

The main application must be able to run in container-pool mode and drive
Kubernetes-managed runtime lifecycle.

## Phase 3 - Pipeline On Kubernetes

### Deliverables

- Kubernetes deployment plugin
- supported workload mapping
- status query support

### Likely code touch points

- `server/hive/plugins/base.py`
- new Kubernetes deployment plugin module under `server/hive/plugins/`
- `server/hive/agent/tools/keeper_tools.py`
- integration tests for deploy and status flows

### Blocking outcome

The Kubernetes path must no longer depend on Docker-only deployment semantics
for Pipeline.

## Phase 4 - Packaging And Diagnostics

### Deliverables

- install surface such as Helm or a narrow values-driven packaging path
- operator diagnostics and validation steps

### Likely code and doc touch points

- packaged chart or equivalent deployment directory
- `docs/deploy-k8s.md`
- `docs/operations.md`
- acceptance test and smoke-test docs

## Recommended Issue Order

1. full Gateway runtime on Kubernetes
2. supported database and migration strategy
3. dashboard deployment on Kubernetes
4. Kubernetes runtime backend for `ContainerAgentPool`
5. pool selection wiring
6. Kubernetes deployment plugin for Pipeline
7. observability and diagnostics hardening
8. packaged install surface

## Dependency Rules

- packaging work should not define unsupported runtime behavior
- diagnostics should reflect real runtime identities and workload mappings
- Pipeline plugin design should reuse the platform's runtime and config
  boundaries instead of inventing a parallel orchestrator

## Completion Signal

This plan is complete only when the documented end-to-end Kubernetes scenario in
`docs/kubernetes-productization-acceptance.md` passes.
