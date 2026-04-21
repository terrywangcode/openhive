# OpenHive Kubernetes Scope Guardrail

This document exists to prevent Kubernetes work from turning into product drift.

OpenHive should have one credible Kubernetes path, but it must not become a
thin cloud launcher or an infrastructure-first product during the current focus
window.

Related docs:

- `docs/kubernetes-productization.md`
- `docs/kubernetes-productization-spec.md`
- `docs/kubernetes-productization-acceptance.md`
- `docs/kubernetes-productization-implementation-plan.md`
- `docs/ROADMAP.md`
- `docs/positioning.md`

## Purpose

Kubernetes support is strategically useful for OpenHive, but it is not the
product thesis.

The product thesis remains:

- governed agent systems
- a reusable control plane
- trusted extensions
- approvals, audit, and rollback
- fleet-style operations for long-running workflows

Kubernetes work is in scope only when it strengthens that thesis or makes
OpenHive materially easier to adopt in credible self-hosted environments.

## Default Rule

If a Kubernetes-related feature does not clearly strengthen at least one of the
following in the current focus window, it is out of scope by default:

- official template usability
- internal dogfooding quality
- trust and governance foundations
- first-run deployment credibility
- design-partner adoption

## What Kubernetes Is For In OpenHive

Kubernetes is primarily for:

- self-hosted deployment credibility
- runtime portability for serious operators
- stronger isolation and lifecycle control for agent and workflow runtimes
- a believable path for continuously operating workflows
- design-partner environments that already standardize on Kubernetes

In short, Kubernetes is a delivery and execution backend for OpenHive, not the
main product story.

## What Kubernetes Is Not For In OpenHive

Kubernetes is not an excuse to turn OpenHive into:

- a generic cloud agent launcher
- a Kubernetes resource orchestration product
- a multi-cloud abstraction layer
- an operator-first infrastructure platform
- a substitute for governance, approvals, audit, or trusted extensibility

If Kubernetes work makes OpenHive easier to describe as "cloud orchestration"
than as "governed agent control plane," that is a warning sign.

## Allowed Work

The following are in scope when they directly support the current product path:

- one credible Kubernetes deployment path for the full platform runtime
- one credible Kubernetes path for dynamic agent lifecycle
- one credible Kubernetes path for pipeline workload deployment and status
- the minimum diagnostics needed for operators to run the Kubernetes path
- packaging that follows real runtime readiness rather than masking gaps

This is the right kind of work:

- concrete
- adoption-oriented
- tied to real templates and dogfooding
- supportive of governance and isolation

## Caution-Zone Work

The following can be valid, but only after the critical path is real:

- Helm chart polish
- advanced values and overlay design
- richer observability surfaces
- moderate HA preparation
- generalized cloud-compatible backend interfaces

These are allowed only when they do not delay:

- the real platform runtime on Kubernetes
- the real agent lifecycle path
- the real Pipeline path
- template adoption and design-partner readiness

## Out-Of-Scope Work For The Current Window

The following should be treated as out of scope unless strategy changes
explicitly:

- equal-depth support for multiple clouds
- bespoke Kubernetes operator work before the first credible path is real
- advanced autoscaling programs
- tenancy, billing, or hosted-product scope
- provider-specific deep optimization that does not improve adoption
- Kubernetes marketing language that overshadows governance and control-plane
  value

## Architectural Safety Rules

Kubernetes work must not erode the existing platform architecture.

Specifically:

- `HiveAgent` must remain the single runtime model
- upper layers must continue to depend on `AgentPool`, not concrete runtime
  backends
- Gateway must remain control-plane oriented
- core runtime code must remain business-agnostic
- trust, approval, audit, and rollback must remain more important than raw
  execution power

If a Kubernetes design pushes provider-specific behavior into core runtime
modules or makes cluster semantics the dominant abstraction, that is drift.

## Priority Order

Kubernetes work should follow this order:

1. real platform runtime on Kubernetes
2. real agent lifecycle on Kubernetes
3. real pipeline deployment and status on Kubernetes
4. operator diagnostics
5. packaging and install polish

OpenHive must not package an incomplete Kubernetes story before the runtime
story is real.

## Adoption Filter

Before starting any Kubernetes initiative, answer these questions:

1. Which official template becomes easier to adopt because of this work?
2. Which internal dogfooding workflow becomes more credible because of this work?
3. Does this improve governance or only infrastructure surface area?
4. Does this improve first-run deployment credibility?
5. Would a serious design partner find this materially useful?

If the work does not produce a convincing answer for at least one of those
questions, it should not start yet.

## Drift Signals

Any of the following are signs that Kubernetes work may be drifting:

- Kubernetes issues outnumber governance, template, or dogfooding issues for
  an extended period
- design docs spend more time on topology and cluster mechanics than on user
  workflow outcomes
- packaging work starts before runtime gaps are closed
- K8s-specific logic begins leaking into core runtime layers
- local preview and dogfooding become harder because of K8s-driven design
- PRs optimize for cloud credibility without improving adoption or trust
- discussions increasingly frame OpenHive as infrastructure instead of control
  plane

## Stop Rules

Pause and review Kubernetes scope immediately if either of these becomes true:

1. Kubernetes work no longer makes any official template easier to adopt
2. Kubernetes work makes the local preview or dogfooding path worse

If either stop rule triggers, no new Kubernetes-scope work should start until a
scope review confirms the direction.

## Issue And PR Checklist

Every `area:k8s` issue or PR should answer these prompts:

- Which of the five focus outcomes does this improve?
- Does this strengthen control-plane credibility or only compute orchestration?
- Which real scenario is blocked until this lands?
- Does this keep the local preview path intact?
- Does this preserve the existing architectural boundaries?
- Is this on the critical path, or is it packaging and polish that can wait?

Recommended lightweight checklist:

- [ ] improves official template usability, dogfooding, trust, first-run
      credibility, or design-partner adoption
- [ ] does not turn OpenHive into a thin cloud launcher
- [ ] does not push K8s-specific complexity into core runtime layers
- [ ] does not make the local preview path worse
- [ ] is on the real runtime path, not premature packaging polish

## Review Cadence

Kubernetes scope should be reviewed:

- whenever a new K8s epic is proposed
- whenever the stop rules trigger
- at each milestone review for preview readiness

The purpose of the review is not to stop all Kubernetes work. It is to confirm
that Kubernetes remains a credible backend path for OpenHive rather than
becoming the product center of gravity.

## Milestone Review Checklist

When maintainers review a milestone with active `area:k8s` issues, they should
check:

- at least one active issue clearly improves template adoption, dogfooding,
  governance foundations, first-run credibility, or design-partner readiness
- runtime-critical work still outranks packaging and polish
- the local preview path remains intact
- K8s-specific behavior is not leaking into core runtime layers
- milestone language still describes OpenHive as a governed control plane first

If the checklist fails, pause new K8s-scope issue intake until the milestone is
re-scoped.
