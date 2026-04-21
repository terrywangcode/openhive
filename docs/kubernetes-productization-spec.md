# OpenHive Kubernetes Productization Spec

## Purpose

This document defines the first Kubernetes productization target for OpenHive.
It is intentionally narrower than a full long-term platform-operator design.
The goal is one credible Kubernetes path that hosts the real platform,
container-backed agent lifecycle, and Kubernetes-native Pipeline workloads.

Related docs:

- `docs/kubernetes-productization.md`
- `docs/deploy-k8s.md`
- `docs/container-runtime-contracts.md`
- `docs/kubernetes-productization-acceptance.md`
- `docs/kubernetes-productization-implementation-plan.md`

## Baseline Versus Target

### What exists now

The current repository already has:

- a three-image container split for Gateway, Agent, and Sandbox
- a Kubernetes baseline with three namespaces and NetworkPolicy boundaries
- agent config bootstrap through an init container and PVC
- a documented runtime contract for the three container roles
- a `ContainerAgentPool` implementation path and remote agent HTTP contract

### What the first productized target must add

The first productized Kubernetes path must add:

- the full Gateway runtime running in-cluster
- the dashboard running in-cluster
- one supported database and migration model for cluster installs
- a Kubernetes-backed runtime backend behind `ContainerAgentPool`
- a Kubernetes-native `DeploymentPlugin` for Pipeline workloads
- a documented packaging surface for cluster operators

## Supported First Target

The first supported Kubernetes target should be intentionally narrow:

- full Gateway runtime on Kubernetes
- dashboard on Kubernetes
- external PostgreSQL as the first supported DB mode
- Kubernetes-backed agent lifecycle
- Kubernetes-native Pipeline deployment
- packaged install via one repeatable values-driven surface

This first target should not wait for:

- a full custom operator
- every future install mode
- final autoscaling policy
- bundled in-cluster PostgreSQL if that slows down the first credible path

## Architecture Shape

### Control Plane

The control plane includes:

- full Gateway runtime (`hive.main:app`)
- dashboard runtime
- shared config and secret inputs
- migration execution path

### Agent Runtime Plane

The runtime plane includes:

- `ContainerAgentPool`
- Kubernetes-backed `AgentContainerRuntime`
- one managed agent runtime per agent identity
- owner-aware cleanup and reconciliation

### Sandbox Plane

The sandbox plane keeps the current bounded execution model and NetworkPolicy
rules. It should remain compatible with the current runtime contracts while the
control plane and agent plane are upgraded.

### Pipeline Workload Plane

Pipeline must move from Docker-only deployment assumptions to a Kubernetes-native
resource model. The first supported mapping should prefer the smallest resource
type that matches pipeline behavior:

- recurring pipeline -> `CronJob`
- one-off run -> `Job`
- long-running worker only if a pipeline truly needs it -> `Deployment`

## Required Contracts

### 1. Full Gateway Contract

The Kubernetes deployment path must run the same control-plane runtime that the
source-based preview path uses. The health-only entrypoint may remain for low-
level contract tests, but it is not sufficient for platform deployment.

### 2. Pool Selection Contract

The main runtime must be able to choose between:

- `LocalAgentPool`
- `ContainerAgentPool`

That choice must stay in composition-root code. Upper layers still depend only
on `AgentPool`.

### 3. Agent Runtime Identity Contract

The Kubernetes agent runtime backend must be able to map:

- OpenHive `agent_id`
- controller ownership metadata
- Kubernetes runtime resource identity
- agent runtime base URL

Without that mapping, safe reconciliation and lifecycle observability are not
credible.

### 4. Pipeline Deployment Contract

`deploy_pipeline` and `get_pipeline_status` must behave meaningfully in the
Kubernetes path. The config-file-only fallback is acceptable for local preview
paths, but not for a first-class Kubernetes deployment story.

### 5. Packaging Contract

Operators need one repeatable install surface with:

- explicit values
- secret input rules
- validation commands
- upgrade and rollback expectations for the supported scope

## Non-Goals

This spec does not require the first productized Kubernetes path to include:

- a bespoke Kubernetes operator
- final HA topology
- final autoscaling behavior
- support for every future database mode
- the replacement of all non-Kubernetes preview flows

## Phase Model

### Phase 1 - Full Platform Runtime On Kubernetes

Deliver:

- full Gateway runtime on Kubernetes
- dashboard deployment on Kubernetes
- supported external DB and migration path

### Phase 2 - Kubernetes-Backed Agent Lifecycle

Deliver:

- Kubernetes runtime backend for `ContainerAgentPool`
- runtime pool selection wiring
- first agent lifecycle smoke path

### Phase 3 - Kubernetes-Native Pipeline

Deliver:

- Kubernetes deployment plugin
- pipeline status visibility through platform tools

### Phase 4 - Packaging And Operator Readiness

Deliver:

- install surface
- diagnostics
- end-to-end smoke path

## Success Definition

The Kubernetes productization slice succeeds only when a new operator can:

1. deploy the platform into a cluster
2. reach the dashboard
3. authenticate
4. create a project
5. trigger normal control-plane behavior
6. run agent lifecycle through Kubernetes-backed runtime management
7. deploy and inspect Pipeline workloads through Kubernetes-native flows
