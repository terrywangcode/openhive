# OpenHive Kubernetes Productization

This document defines the next delivery slice after the current preview-era
Kubernetes baseline. It explains what already exists, what is still missing,
and what must land before OpenHive can be described as a real Kubernetes
deployment target rather than only a containerization baseline.

Related docs:

- `docs/deploy-k8s.md`
- `docs/container-runtime-contracts.md`
- `docs/getting-started.md`
- `docs/operations.md`
- `docs/kubernetes-scope-guardrail.md`
- `docs/issue-drafts/kubernetes-productization.md`
- `docs/kubernetes-productization-spec.md`
- `docs/kubernetes-productization-acceptance.md`
- `docs/kubernetes-productization-implementation-plan.md`

## Current State

OpenHive already has a useful Kubernetes foundation:

- separate Gateway, Agent, and Sandbox images
- three namespaces with baseline NetworkPolicy isolation
- agent config bootstrap through an init container and PVC
- a documented container runtime contract
- a `ContainerAgentPool` abstraction path
- a local sandbox backend that keeps the dev-task lane functional without an
  external sandbox provider

That foundation is important, but it is not yet the same thing as a complete
platform deployment path.

## Why More Work Is Needed

The current Kubernetes baseline is intentionally narrow. It does not yet
provide:

- the full OpenHive control plane running on Kubernetes
- the dashboard as an in-cluster deployment component
- a supported database and migration strategy for cluster installs
- a Kubernetes-backed runtime backend for dynamic agent lifecycle management
- a Kubernetes-native deployment plugin for pipeline workloads
- a packaged install path such as Helm or a narrowed operator-facing setup flow

As a result, OpenHive cannot yet truthfully claim that the platform and its
agents can be deployed to Kubernetes in a one-command, production-like way.

## Productization Goal

The target is a coherent Kubernetes preview path where an operator can:

1. deploy the full OpenHive platform runtime
2. reach the dashboard and authenticate successfully
3. create a project and use the normal platform APIs
4. let OpenHive manage agent runtime lifecycle through Kubernetes-backed
   orchestration instead of only `LocalAgentPool`
5. deploy and inspect pipeline workloads through a Kubernetes-native deployment
   plugin
6. validate the environment through a documented install and smoke-test path

## Workstreams

OpenHive should treat Kubernetes productization as four linked workstreams.

### 1. Full Platform Runtime

Run the real Gateway runtime and dashboard on Kubernetes, not only the
health-only baseline.

### 2. Runtime Orchestration

Replace local-only agent lifecycle assumptions with a real Kubernetes-backed
runtime backend behind `ContainerAgentPool`.

### 3. Pipeline Workloads

Add a Kubernetes-native deployment plugin so pipeline deployment and status are
not limited to Docker or config-file-only fallbacks.

### 4. Packaging And Operations

Provide a repeatable operator-facing install surface, plus the acceptance and
diagnostics needed to run the Kubernetes path credibly. The first supported
packaging form is the narrow env-file driven preview installer under
`deploy/k8s/preview-installer/` plus `scripts/k8s/preview_installer.py`.

## Scope Guardrail

Kubernetes work should be governed by `docs/kubernetes-scope-guardrail.md`.

That guardrail exists to ensure Kubernetes remains:

- one credible deployment and execution path
- aligned with governance and control-plane value
- supportive of template adoption and design-partner readiness

It should not become:

- the main product story
- a substitute for governance work
- an excuse to turn OpenHive into a generic cloud launcher

## Recommended Delivery Order

1. full Gateway runtime on Kubernetes
2. supported database and migration path
3. pool selection wiring in the main runtime
4. Kubernetes runtime backend for `ContainerAgentPool`
5. Kubernetes deployment plugin for Pipeline
6. dashboard deployment on Kubernetes
7. observability and operator diagnostics
8. packaged install surface

## Explicit Non-Goals For The First Productization Slice

The first usable Kubernetes path does not need to solve everything:

- no requirement to ship a full operator/controller first
- no requirement to support every future install mode
- no requirement to deliver final autoscaling behavior in the first slice
- no requirement to replace the source-based preview flow immediately

The first goal is one credible Kubernetes path, not every Kubernetes feature.

## Exit Criteria

OpenHive should only describe Kubernetes support as first-class when all of the
following are true:

- the platform runtime is running in-cluster
- the dashboard is running in-cluster
- agent lifecycle can be backed by Kubernetes-managed runtimes
- pipeline deployment and status use a Kubernetes-native plugin
- operators have a documented install and validation path
- at least one end-to-end Kubernetes smoke flow passes
