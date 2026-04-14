# Kubernetes Productization Issue Drafts

These drafts turn the Kubernetes readiness review into copy-ready GitHub issues
for the main `openhive` repository.

Related docs:

- `docs/kubernetes-productization.md`
- `docs/kubernetes-scope-guardrail.md`
- `docs/kubernetes-productization-spec.md`
- `docs/kubernetes-productization-acceptance.md`
- `docs/kubernetes-productization-implementation-plan.md`

## Recommended Labels

- `area:k8s`
- `backend`
- `frontend`
- `documentation`
- `P0`
- `P1`
- `type:epic`
- `type:feature`
- `type:hardening`
- `type:docs`

All issues in this document should carry `area:k8s` in addition to the normal
type, priority, and product-surface labels.

## Epic - Make OpenHive Fully Deployable On Kubernetes Beyond The Preview Baseline

- Repo: `openhive`
- Labels:
  - `backend`
  - `P0`
  - `type:epic`

Summary:

Move OpenHive from the current preview-era Kubernetes baseline to a real
Kubernetes deployment path for the platform control plane, dynamic agent
runtime, and Forager pipeline workloads.

Why this matters:

The current repository already has:

- three-image baseline manifests
- three namespaces
- NetworkPolicy boundaries
- config bootstrap for agent PVC
- container runtime contracts
- a `ContainerAgentPool` abstraction path

But it still does not have:

- the full platform runtime deployed on Kubernetes
- a Kubernetes-backed agent runtime backend
- a Kubernetes deployment plugin for Forager pipelines
- a complete dashboard, database, ingress, and secret deployment path
- a coherent operator-facing packaging surface

Scope:

- deploy the full Gateway runtime instead of only the health-only baseline
- add dashboard deployment packaging for Kubernetes
- define a supported database and migration strategy for Kubernetes
- implement a real Kubernetes runtime backend for `ContainerAgentPool`
- wire pool selection into the application runtime
- implement a Kubernetes deployment plugin for Forager workloads
- add the observability and readiness surfaces needed for operators
- package the flow into a coherent deployment surface

Acceptance criteria:

- platform APIs and dashboard can run on Kubernetes as one coherent deployment
- agent lifecycle can be backed by Kubernetes-managed runtimes rather than only
  `LocalAgentPool`
- Forager deployment and status checks work through a Kubernetes-native
  deployment plugin
- operators have a documented and repeatable Kubernetes deployment flow
- the result is validated by at least one end-to-end Kubernetes smoke path

Existing foundation already landed:

- `#35` three-image / three-namespace NetworkPolicy baseline
- `#36` init-container + PVC config bootstrap
- `#83` `ContainerAgentPool`
- `#84` container runtime contracts

## Child 1 - Kubernetes: Run The Full Gateway Runtime Instead Of The Health-Only Baseline Entrypoint

- Repo: `openhive`
- Labels:
  - `backend`
  - `P0`
  - `type:feature`

Summary:

Replace the current health-only Gateway deployment baseline with a Kubernetes
deployment path for the full `hive.main:app` runtime.

Why this matters:

The current Kubernetes Gateway manifest starts
`hive.container.gateway_entrypoint:app`, which is intentionally probeable but
does not represent the real OpenHive control plane.

Scope:

- add a Kubernetes deployment variant that runs `hive.main:app`
- define the minimum env surface required for the full runtime
- ensure startup sequencing handles DB readiness and migrations safely
- validate readiness behavior for the full runtime
- keep the health-only baseline available if still useful for low-level
  contract checks

Acceptance criteria:

- a Kubernetes deployment can start `hive.main:app`
- `/healthz` remains valid for probes
- dashboard API routes are reachable in-cluster
- startup fails clearly when required env or DB connectivity is missing
- the deployment path is documented for operators

Depends on:

- the epic

## Child 2 - Kubernetes: Package The Next.js Dashboard As A First-Class Deployment Component

- Repo: `openhive`
- Labels:
  - `frontend`
  - `P0`
  - `type:feature`

Summary:

Add a real Kubernetes deployment path for the OpenHive dashboard so the
platform can run in-cluster as a complete operator-facing product.

Why this matters:

Today the supported preview flow still runs the dashboard from source with
`npm`, which means the Kubernetes path is not yet a full platform deployment
story.

Scope:

- define a production dashboard image build path
- add Kubernetes `Deployment` and `Service` resources for the dashboard
- define runtime environment for API base URL and proxy behavior
- document how dashboard traffic reaches the backend in-cluster
- ensure the dashboard works with cookie-based auth in the Kubernetes topology

Acceptance criteria:

- the dashboard can run in Kubernetes from a built image
- dashboard login works against the in-cluster backend
- authenticated pages can reach platform APIs without local-dev assumptions
- the deployment path is documented and repeatable

Depends on:

- the epic
- Child 1

## Child 3 - Kubernetes: Define The Supported Database And Migration Strategy For Cluster Deployments

- Repo: `openhive`
- Labels:
  - `backend`
  - `P0`
  - `type:feature`

Summary:

Define and implement the supported database ownership model and migration flow
for Kubernetes deployments.

Why this matters:

The current repository assumes a database URL is available, but the Kubernetes
baseline does not yet define whether OpenHive expects:

- an external PostgreSQL instance
- a bundled PostgreSQL deployment
- a preview-only external dependency model

Scope:

- choose the supported v1 Kubernetes DB mode
- define how migrations run in-cluster
- define startup behavior when migrations are pending or fail
- document backup and restore expectations for the chosen model
- keep the initial scope narrow if needed, for example external PostgreSQL first

Acceptance criteria:

- one supported Kubernetes DB mode is explicitly documented
- migrations have a repeatable in-cluster execution path
- failure behavior is explicit and operator-friendly
- the chosen strategy aligns with the platform deployment docs

Depends on:

- the epic

## Child 4 - Kubernetes: Implement A Real Kubernetes Runtime Backend For ContainerAgentPool

- Repo: `openhive`
- Labels:
  - `backend`
  - `P0`
  - `type:feature`

Summary:

Implement a Kubernetes-backed `AgentContainerRuntime` so `ContainerAgentPool`
can manage real agent runtimes through Kubernetes rather than test doubles or
future placeholders.

Why this matters:

`ContainerAgentPool` exists as an abstraction path, but Kubernetes is not yet
the concrete lifecycle backend used to create, list, and stop agent runtimes.

Scope:

- implement a Kubernetes runtime backend for `ensure_agent`, `stop_agent`, and
  `list_agents`
- define the pod or deployment identity model for one managed agent runtime
- carry controller ownership metadata so orphan reconciliation remains safe
- define the base URL resolution strategy for per-agent runtime access
- align runtime metadata with the existing container pool records

Acceptance criteria:

- Kubernetes-backed runtime rows can be created, listed, and removed
- `ContainerAgentPool` can use the backend through the existing protocol
- owner-aware orphan reconciliation remains safe
- the implementation is covered by focused tests

Depends on:

- the epic
- Child 1
- Child 3

## Child 5 - Runtime: Wire Pool Selection So OpenHive Can Run With LocalAgentPool Or ContainerAgentPool

- Repo: `openhive`
- Labels:
  - `backend`
  - `P0`
  - `type:feature`

Summary:

Add runtime configuration and composition-root wiring so OpenHive can choose
between `LocalAgentPool` and `ContainerAgentPool`.

Why this matters:

The main application runtime still constructs `LocalAgentPool` directly. Until
pool selection becomes configurable, the Kubernetes runtime backend cannot
actually drive real platform behavior.

Scope:

- introduce a supported pool selection setting
- wire composition-root logic in the main application runtime
- ensure upper layers continue to depend only on `AgentPool`
- document the operational meaning of each mode
- add startup validation for invalid or incomplete pool configuration

Acceptance criteria:

- the application can start in local-pool mode and container-pool mode
- invalid pool configuration fails clearly
- no upper-layer module outside the allowed composition root depends on
  concrete pool types
- the selected mode is visible in logs or diagnostics

Depends on:

- the epic
- Child 4

## Child 6 - Kubernetes: Implement A Deployment Plugin For Forager Workloads

- Repo: `openhive`
- Labels:
  - `backend`
  - `P0`
  - `type:feature`

Summary:

Add a Kubernetes-native `DeploymentPlugin` implementation so Keeper can deploy
and inspect Forager workloads through Kubernetes rather than Docker-only logic.

Why this matters:

The current deployment plugin path is Docker-based, and many runtime paths
still operate with no deployment plugin configured at all. That blocks
Kubernetes-native pipeline deployment and status reporting.

Scope:

- implement a Kubernetes deployment plugin
- decide how Forager workload types map to Kubernetes resources such as
  `CronJob`, `Job`, or `Deployment`
- support `deploy_forager`
- support `get_forager_status`
- define the minimum pipeline manifest and render contract used by the plugin

Acceptance criteria:

- Keeper can deploy a Forager workload through the Kubernetes plugin
- status checks return meaningful runtime state instead of
  "No deployment plugin configured"
- the resource mapping is documented
- focused tests cover deploy, update, and status behavior

Depends on:

- the epic
- Child 1
- Child 3

## Child 7 - Kubernetes: Harden Observability, Readiness, And Operator Diagnostics For Platform And Runtime Pods

- Repo: `openhive`
- Labels:
  - `backend`
  - `P1`
  - `type:hardening`

Summary:

Add the minimum observability and diagnostics needed for operators to run
OpenHive on Kubernetes without blind spots.

Why this matters:

A platform can be technically deployable but still operationally incomplete if
operators cannot answer basic questions such as:

- which runtime pod owns which agent
- why a runtime failed readiness
- whether a Forager workload is healthy
- how a dev task maps to sandbox execution state

Scope:

- improve probe and readiness semantics where needed
- expose or log enough metadata to map agents, tasks, and workloads to
  Kubernetes resources
- define operator-facing diagnostics for common failure modes
- document the minimum logging and tracing expectations for cluster deployments

Acceptance criteria:

- operators can identify failing pods and their OpenHive role quickly
- container-to-agent and workload-to-project mapping is legible
- readiness failures are distinguishable from deeper runtime failures
- the diagnostics flow is documented

Depends on:

- the epic
- Child 4
- Child 6

## Child 8 - Packaging: Provide A Repeatable Kubernetes Install Surface For The OpenHive Preview Path

- Repo: `openhive`
- Labels:
  - `documentation`
  - `P1`
  - `type:feature`

Summary:

Package the Kubernetes deployment flow into one repeatable operator-facing
install surface, such as Helm or a narrowly scoped preview installer path.

Why this matters:

Even after the runtime pieces land, Kubernetes is not a real product deployment
target until operators have a coherent packaging and values surface.

Scope:

- choose the initial packaging form for Kubernetes deployments
- keep the scope narrow and aligned with the preview positioning
- define required values and secret inputs
- document install, upgrade, and validation commands
- align this work with the broader installer lifecycle work without blocking on
  every future installer feature

Acceptance criteria:

- operators can deploy the preview Kubernetes path through one repeatable
  packaging surface
- required secrets and values are documented explicitly
- validation steps are documented
- the packaging scope is consistent with the narrower installer direction
  tracked elsewhere

Depends on:

- the epic
- Child 1
- Child 2
- Child 3
- Child 4
- Child 6
