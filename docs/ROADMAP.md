# OpenHive Roadmap

This document defines the public roadmap for OpenHive as it evolves from a
private repository and earlier prototype baseline into a stable open-source control plane for governed
agent systems.

The roadmap intentionally uses `0.x` versions first. OpenHive is still in a
rapid architecture-shaping phase, and the project should not promise `1.0`
stability until the extension model, safety model, execution model, and
multi-channel model are all complete and proven in real usage.

Related docs:

- `docs/VERSIONING.md` for release semantics
- `docs/current-status.md` for the current execution focus and gap snapshot
- `docs/EXTENSIONS.md` for the extension model
- `docs/MARKETPLACE.md` for the local/community marketplace split
- `docs/MARKETPLACE-API.md` for the marketplace contract shape
- `docs/CHANNELS.md` for the provider-neutral channel model
- `docs/IMPLEMENTATION-BACKLOG.md` for execution slices derived from the public
  roadmap
- `docs/ISSUE-DRAFTS.md` for public follow-up draft scopes
- `docs/DOC-ALIGNMENT.md` for how to read older early-prototype documents
- `docs/ARCHITECTURE.md` for the current architecture invariants

## Status Snapshot

This roadmap remains the directional planning document.

For the latest execution status as of April 14, 2026:

- the compressed preview sprint issue set `#177` through `#214` is complete
- the current active issue stream has moved to Kubernetes productization,
  deployment hardening, provider management, and runtime governance
- the current gap-driven follow-up items are tracked in
  `docs/current-status.md` and
  `docs/issue-drafts/skill-governance-and-validation-gaps.md`

## Roadmap Principles

- Ship the platform in `0.x` while the core contracts are still moving.
- Use AI coding workflows to compress implementation time, but do not compress
  stability requirements into the same release window.
- Keep `HiveAgent` as the only runtime. New behavior should come from
  capabilities, extensions, recipes, and policies rather than new runtime
  classes.
- Preserve the existing architecture rules:
  - scoped data access goes through `ScopedDB`
  - gateway remains control-plane oriented
  - business behavior belongs in plugins, skills, bundles, and blueprints
- Prefer a governed workspace execution lane over direct unrestricted shell
  access.
- Keep the core runtime business-agnostic; scenario value should come from
  templates, bundles, plugins, skill packs, and policies.
- Prefer a small number of strong official templates over a large number of
  shallow demos.
- Treat approvals, audit, rollback, and trusted extension flows as first-class
  product surfaces, not later polish.

## Public Direction

OpenHive is not being developed as a single vertical AI application.

The platform direction is:

- a governed runtime and control plane for agent systems
- with trusted extension installation and execution
- and a small number of opinionated official starting points

The current official direction is to make OpenHive legible through a few
workload families rather than through a blank "build anything" surface.

The current template direction is:

- `Secure Internal Agents` — coding, research, documentation, and internal ops
- `Research And Monitoring Workflows` — recurring analysis, alerts, and reports
- `Agent Fleets For Customer And Operations` — many related agents under one
  control plane

These should be understood as official starting points, not as limits on what
OpenHive can support later.

## Version Line

### `0.3.x` - Runtime And Execution Base

Focus:

- stabilize sandbox runtime contracts
- add minimal workspace file operations
- introduce execution profiles
- introduce the first workspace task lane

Expected outcomes:

- agents can run bounded workspace tasks without default unrestricted shell
- task-local artifacts, logs, and status are persisted and inspectable
- platform contracts are ready for higher-level capabilities

### `0.5.x` - Capability And Extension Skeleton

Focus:

- add capability registry
- add extension manifest model
- add local extension installation flow
- map built-in tools and skills to capability metadata

Expected outcomes:

- permissions can be assigned at the capability level instead of only by tool
- built-in, private, and installed extensions become first-class concepts
- local extension management appears in the dashboard

### `0.7.x` - Channel Abstraction And Second Provider

Focus:

- introduce provider-neutral channel abstractions
- refactor Feishu integrations behind a channel adapter
- add a second messaging provider proof of concept

Expected outcomes:

- Keeper and Scout become official archetypes on top of generic channel and
  trust models
- direct, group, and scheduled interaction models are no longer Feishu-bound

### `0.8.x` - Marketplace And Governance Base

Focus:

- add a community marketplace index prototype
- add local marketplace sync/install flows
- add the first artifact lineage and audit slice
- add the first controlled evolution draft/eval/promote slice

Expected outcomes:

- instances can browse built-in, public, private, and experimental extensions
- the platform can trace which extension and capability produced a result
- agents can propose draft skill improvements inside a governed loop

### `0.9.x` - External Preview

Focus:

- stabilize the extension installation flow
- stabilize workspace task recipes
- publish official bundles and blueprints for the first template families
- document platform contracts and operations

Expected outcomes:

- design partners can install and evaluate OpenHive in preview mode
- at least three official-template demos work end to end
- the `1.0` stabilization checklist can begin

### `1.0.0` - Stable General Availability

OpenHive should release `1.0.0` only when:

- the extension model is complete and documented
- the governed workspace execution path is stable
- local and community marketplace flows are usable
- at least two messaging providers are supported with the same channel model
- audit, approval, lineage, and review gates are operational
- the project passes the maintainer-only `1.0` GA checklist from the private
  companion docs repo, with public release semantics still documented in
  `docs/VERSIONING.md`

## Compressed Three-Week Delivery Plan

The current implementation plan assumes AI coding support and targets a strong
`0.x` preview within three weeks, not a rushed `1.0`.

Issue-level sprint mapping lives in `docs/SPRINT-PLAN.md`.

### Week 1 - Contracts And Execution

Goals:

- freeze the first version of:
  - capability spec
  - execution profile
  - extension manifest
  - channel provider contract
  - workspace task request contract
- complete the first governed workspace task lane
- wire capability metadata into existing built-in tools and skills

Target milestone:

- `0.3.0-dev`

### Week 2 - Extensions And Providers

Goals:

- ship local marketplace basics
- ship extension loading for plugin, skill pack, bundle, and blueprint
- ship first official bundles
- move Feishu under the provider-neutral channel layer
- add one more provider proof of concept

Target milestone:

- `0.6.0-alpha`

### Week 3 - Preview Integration

Goals:

- ship a minimal community marketplace registry/index flow
- ship the first artifact lineage and audit slice
- ship draft/eval/promote for controlled skill evolution
- ship docs and demo blueprints
- run cross-module hardening and permission review

Target milestone:

- `0.9.0-preview`

## Demo Scenarios Required Before External Preview

Before claiming `0.9.0-preview`, OpenHive should demonstrate:

- governed internal coding or docs workflow using the workspace task lane
- recurring research or monitoring workflow -> alert or report artifact
- one multi-agent fleet workflow with scoped rollout and traceable responses

These scenarios intentionally cover:

- governed workspace execution
- scheduled or recurring workflow automation
- multi-agent coordination under audit and version discipline

## What Changes After `1.0`

After `1.0`, version meaning changes:

- `1.x` for additive, compatible platform expansion
- `2.x` only for major contract shifts such as runtime ABI, marketplace ABI, or
  execution-plane redesign

Until then, OpenHive should favor honest `0.x` releases over premature claims of
stability.
