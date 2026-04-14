# Kubernetes Productization Acceptance

This document defines the acceptance gates for the first productized OpenHive
Kubernetes path.

Related docs:

- `docs/kubernetes-productization.md`
- `docs/kubernetes-productization-spec.md`
- `docs/kubernetes-productization-implementation-plan.md`

## Acceptance Philosophy

The Kubernetes path is not accepted merely because manifests render or pods turn
green. It must prove that OpenHive's real platform behavior works in-cluster.

Acceptance is split into four gates:

- platform runtime
- agent lifecycle
- Forager workloads
- operator packaging and diagnostics

## Gate 1 - Platform Runtime

The platform runtime gate is complete when:

- the full Gateway runtime is running on Kubernetes
- the dashboard is running on Kubernetes
- one supported PostgreSQL mode is documented and working
- migrations can be applied repeatably in-cluster
- dashboard login works against the in-cluster backend

Suggested smoke scenario:

1. install or point to the supported PostgreSQL target
2. deploy Gateway and dashboard
3. verify `/healthz`
4. log in through the dashboard
5. create one project successfully

## Gate 2 - Agent Lifecycle

The agent lifecycle gate is complete when:

- the application can start in container-pool mode
- `ContainerAgentPool` is backed by a real Kubernetes runtime backend
- one agent runtime can be created, reused, and released
- orphan cleanup remains safe and owner-aware
- the operator can map an OpenHive agent to its Kubernetes runtime resource

Suggested smoke scenario:

1. start the platform in container-pool mode
2. trigger one Keeper or Scout runtime creation
3. verify the corresponding runtime resource appears in Kubernetes
4. exercise one `run` call end to end
5. release the runtime and verify cleanup behavior

## Gate 3 - Forager Workloads

The Forager gate is complete when:

- `deploy_forager` uses a Kubernetes-native deployment plugin
- `get_forager_status` returns real workload status
- recurring pipelines map to a supported Kubernetes workload type
- failure states are visible to operators

Suggested smoke scenario:

1. create one project
2. deploy one recurring Forager pipeline
3. verify the expected Kubernetes workload exists
4. verify status reads back through platform tooling
5. verify one failure mode is visible without shelling into pods blindly

## Gate 4 - Packaging And Diagnostics

The packaging and diagnostics gate is complete when:

- there is one repeatable install surface
- required values and secrets are documented clearly
- validation steps are documented
- operators can troubleshoot common failure modes without secret leakage

Suggested smoke scenario:

1. deploy from the packaged install surface into a clean namespace set
2. run the documented validation steps
3. trigger one controlled failure
4. confirm the documented diagnostics are sufficient to identify the problem

## End-To-End Exit Scenario

The full Kubernetes productization slice is accepted when a clean cluster can
perform the following scenario:

1. deploy OpenHive through the documented install surface
2. open the dashboard and log in
3. create one project
4. cause the platform to create or use an agent runtime through Kubernetes
5. deploy one Forager workload through the platform
6. query status successfully from the platform

If any one of those steps still requires a separate local source-based runtime
or a Docker-only deployment plugin, the Kubernetes path is not yet complete.
