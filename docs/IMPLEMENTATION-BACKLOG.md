# OpenHive Implementation Backlog

This document translates the current platform design into an issue-ready
backlog for the next implementation phase.

It is written as a tracked planning document so maintainers can:

- convert items into GitHub issues
- group work into milestones and sprints
- assign parallel AI coding streams
- avoid drifting away from the public docs

## Related Docs

- `docs/ROADMAP.md`
- `docs/VERSIONING.md`
- `docs/EXTENSIONS.md`
- `docs/MARKETPLACE.md`
- `docs/MARKETPLACE-API.md`
- `docs/CHANNELS.md`
- `docs/ISSUE-DRAFTS.md`
- `docs/ARCHITECTURE.md`

## How To Use This Backlog

Treat each backlog item below as one of:

- an epic
- a deliverable issue
- or a tightly related issue cluster

The wording is intentionally close to issue titles and acceptance criteria so
it can be moved into GitHub with minimal rewriting.

## Milestone Overview

This backlog follows the current preview path:

- Milestone A: `0.3.x` runtime and execution base
- Milestone B: `0.5.x - 0.6.x` capabilities, extensions, and local marketplace
- Milestone C: `0.7.x - 0.8.x` channels, governance, first-party local chat, and community marketplace
- Milestone D: `0.9.0-preview` integration and preview-readiness
- Milestone E: `1.0.0` GA hardening and stabilization

## Workstream 1 - Governed Workspace Execution

### Epic 1.1 - Freeze Workspace Task Contracts

Goal:

- define the first stable API for governed workspace task execution

Deliverables:

- backend models for workspace task request and status
- backend models for workspace command argv execution
- profile-aware task creation path
- task-local artifact and log model

Acceptance:

- one workspace task can be created, executed, inspected, and collected
- the path does not require default unrestricted shell access

Suggested issue titles:

- `Define WorkspaceTaskRequest and WorkspaceTaskStatus models`
- `Add argv-based workspace command execution contract`
- `Bind workspace tasks to execution profiles`

### Epic 1.2 - Add Minimal Workspace File Operations

Goal:

- support bounded read/write/list semantics inside task-local workspaces

Deliverables:

- bounded file read API
- bounded text search API with structured hit output
- bounded file write API
- bounded file listing API
- bounded file patch API for deterministic single-occurrence edits
- path validation against workspace root
- writable-root enforcement for mutations
- internal acceleration via trusted local utilities such as `rg`, without exposing
  generic shell semantics as the primary file/search interface

Acceptance:

- workspace tasks can read and write only approved task-local paths
- the first governed coding/docs workflow can inspect, edit, and verify files
  without default unrestricted shell access

Recommended delivery slices:

- Slice A - typed read/search/list request and result models
- Slice B - shared workspace-root and writable-root validators
- Slice C - bounded `read_file` and `glob_files` or `list_files`
- Slice D - bounded `search_files` with trusted `rg` acceleration behind a
  structured runtime wrapper
- Slice E - bounded `write_file` and deterministic phase-1 `patch`
- Slice F - tests, capability metadata mapping, and execution-profile wiring

Suggested issue titles:

- `Add bounded workspace read/search/list primitives`
- `Add bounded workspace write/patch primitives`

### Epic 1.3 - Add Initial Recipes

Goal:

- define the first governed task environments

Deliverables:

- `recipe.tabular_analysis`
- `recipe.prompt_eval`
- `recipe.web_dashboard_builder`

Acceptance:

- each recipe can produce at least one useful artifact

## Workstream 2 - Capability And Policy Layer

### Epic 2.1 - Add Capability Registry

Goal:

- introduce capability as the main governance unit

Deliverables:

- capability models
- capability registry
- initial built-in capability definitions

Acceptance:

- at least a first wave of built-in tools and workspace actions map to
  capability IDs

Suggested issue titles:

- `Create capability registry and core capability models`
- `Map built-in tools to capability metadata`

### Epic 2.2 - Add Capability Bundle Support

Goal:

- let operators assign ability sets through bundles instead of raw tool lists

Deliverables:

- capability bundle model
- capability bundle assignment support
- bundle-aware dashboard API model

Acceptance:

- a project or agent can be assigned a named capability bundle

### Epic 2.3 - Add Policy Decision Layer

Goal:

- enforce install, execution, and publish decisions using capability and trust
  metadata

Deliverables:

- policy decision model
- trust-tier checks
- approval-required checks
- policy effect audit events

Acceptance:

- at least install/enable/execute decisions emit structured allow/deny results

## Workstream 3 - Extension Model And Local Marketplace

### Epic 3.1 - Freeze Extension Manifest Models

Goal:

- define the first stable manifest shape for:
  - plugin
  - skill pack
  - bundle
  - blueprint

Deliverables:

- backend manifest models
- loader validation
- manifest compatibility checks

Acceptance:

- the system can load and validate example manifests for all four extension
  types

### Epic 3.2 - Add Local Marketplace Catalog

Goal:

- make the dashboard able to browse extensions known to one OpenHive instance

Deliverables:

- catalog record model
- installed extension record model
- marketplace source record model
- source-merging service

Acceptance:

- the dashboard can list built-in, community-synced, private, and local-upload
  entries through one API

Suggested issue titles:

- `Add local marketplace catalog models and service`
- `Add Extension Hub list API`

### Epic 3.3 - Add Install / Enable / Assign Flows

Goal:

- make extensions operational inside one deployment

Deliverables:

- install API
- enable/disable API
- project/agent assignment API
- assignment persistence model

Acceptance:

- one extension can be installed, enabled, and assigned to a project or agent

### Epic 3.4 - Ship First Official Extensions

Goal:

- make the extension system concrete with first-party examples

Deliverables:

- Excel Analysis Bundle
- Prompt Eval Bundle
- Trend Monitor Bundle

Acceptance:

- all three bundles appear in the Extension Hub and can be assigned

## Workstream 4 - Community Marketplace Project

This workstream is intentionally separate from the main OpenHive runtime repo.

Recommended project:

- `openhive-marketplace`

This can be:

- a separate repository
- or an OpenHive organization subproject

### Epic 4.1 - Define Community Catalog Contract

Goal:

- define the public catalog API contract consumed by local OpenHive instances

Deliverables:

- extension listing contract
- extension version detail contract
- publisher metadata contract
- install reference contract

Acceptance:

- a local OpenHive instance can sync a minimal remote catalog

Suggested issue titles:

- `Define community marketplace catalog schema`
- `Publish minimal catalog API contract`

### Epic 4.2 - Build Minimal Community Marketplace Service

Goal:

- stand up the first external marketplace service

Deliverables:

- catalog storage
- listing endpoints
- extension detail endpoints
- basic publisher metadata

Acceptance:

- community-hosted catalog can be browsed and synced from one OpenHive instance

### Epic 4.3 - Add Review And Trust Publication

Goal:

- expose public review and trust metadata

Deliverables:

- review status model
- trust tier model
- public metadata publication path

Acceptance:

- local OpenHive policy can consume review/trust metadata from the community
  marketplace

### Epic 4.4 - Add Publisher Submission Workflow

Goal:

- support publisher-facing submission and update flow

Deliverables:

- publisher registration
- submission workflow
- review queue basics

Acceptance:

- a publisher can submit an extension version into the community marketplace

Note:

- this is not required to block the first `0.9.0-preview` if a static or admin
  seeded catalog is enough for preview

## Workstream 5 - Provider-Neutral Channels

### Epic 5.1 - Add Channel Core Models

Goal:

- add provider-neutral channel contracts to the main repo

Deliverables:

- `InboundMessage`
- `OutboundMessage`
- `EndpointBinding`
- `ChannelProvider` protocol

Acceptance:

- routing logic can consume a normalized inbound message object

### Epic 5.2 - Refactor Feishu Behind The Channel Interface

Goal:

- make Feishu the first provider adapter instead of a special case in core

Deliverables:

- Feishu inbound parser adapter
- Feishu outbound sender adapter
- binding integration with existing Keeper/Scout flows

Acceptance:

- current Feishu behavior still works through the new shared channel interface

### Epic 5.3 - Add First-Party Web Channel And Local Chat

Goal:

- make the provider-neutral channel model usable without external IM setup

Deliverables:

- `web_local` provider definition and routing rules
- direct Keeper web chat as a normalized channel path
- group-style Scout local rooms for dashboard-native collaboration
- migration of legacy `web` session sources into explicit direct/group values

Acceptance:

- a new user can complete one Keeper + Scout interaction loop without external
  IM credentials
- web-local transcripts, runs, and traces remain visible through existing
  inspection views

### Epic 5.4 - Add Second External Provider Proof Of Concept

Goal:

- prove that the channel abstraction is real across more than one external
  provider

Candidate providers:

- Telegram
- DingTalk
- Discord

Acceptance:

- one external provider besides Feishu can complete at least one end-to-end
  agent path

## Workstream 6 - Identity, Binding, And Trust

### Epic 6.1 - Align External Identity And Endpoint Binding

Goal:

- connect provider identity and endpoint binding without conflating them

Deliverables:

- provider identity model refinements
- endpoint binding persistence model
- binding-aware routing checks

Acceptance:

- project-scoped Keeper pairing and group-scoped Scout registration both map
  cleanly into the new binding model

### Epic 6.2 - Generalize Trust Models

Goal:

- support `person_bound`, `group_bound`, `token_bound`, and `schedule_bound`
  interactions

Acceptance:

- trust model becomes explicit in binding and routing decisions

## Workstream 7 - Governance, Audit, And Lineage

### Epic 7.1 - Add Extension And Capability Usage Audit

Goal:

- make extension usage visible and reviewable

Deliverables:

- capability usage events
- extension install/enable audit events
- policy decision audit events

Acceptance:

- preview demos produce readable audit data

### Epic 7.2 - Add Artifact Lineage

Goal:

- trace outputs back to tasks, capabilities, and extensions

Deliverables:

- artifact reference model
- artifact lineage model
- lineage persistence for preview flows

Acceptance:

- one generated report can be traced back to its source task and extensions

### Epic 7.3 - Add Review Gate For High-Risk Actions

Goal:

- make publish and other risky actions subject to explicit approval

Acceptance:

- high-risk publish paths cannot silently bypass review

## Workstream 8 - Dashboard Productization

### Epic 8.1 - Extension Hub UI

Goal:

- provide a unified dashboard experience for extensions

Deliverables:

- catalog list page
- extension detail page
- install/enable controls
- source/trust/type filters

Acceptance:

- admins can operate built-in and synced extensions from one UI

### Epic 8.2 - Source And Provider Visibility

Goal:

- make marketplace source and provider compatibility visible to operators

Deliverables:

- source badges
- trust badges
- compatible provider indicators

Acceptance:

- operators can tell whether an extension came from built-in, community,
  private, or experimental sources

### Epic 8.3 - Dashboard-First First-Run Sample Workspace

Goal:

- make the preview dashboard self-explanatory before external setup is required

Deliverables:

- first-run welcome surface
- one official sample workspace narrative and data pack
- sample overview, runs, and review/audit surfaces
- one controlled sample action such as approve or reject
- clone-from-sample conversion into real project creation

Acceptance:

- a first-time user can understand OpenHive through a dashboard-native sample
  workspace in 3 to 5 minutes
- the sample demonstrates project shape, run visibility, and governance
  without requiring external IM credentials
- the sample creates a clear bridge into real project creation instead of
  ending as a dead-end demo

## Workstream 9 - Demo Blueprints

### Epic 9.1 - Tabular Analysis Blueprint

Acceptance:

- file upload -> analysis -> sentiment labels -> artifact works end to end

### Epic 9.2 - Trend Monitoring Blueprint

Acceptance:

- monitored input -> summary -> report artifact works end to end

### Epic 9.3 - Prompt Eval Or Web Dashboard Blueprint

Acceptance:

- governed workspace task -> useful eval or preview artifact works end to end

## Workstream 10 - `1.0.0` Hardening

### Epic 10.1 - Extension Lifecycle Hardening

Acceptance:

- install, upgrade, disable, remove, and reassignment are regression-tested

### Epic 10.2 - Multi-Provider Hardening

Acceptance:

- provider routing regressions are covered
- at least two providers are stable enough for the `1.0` gate

### Epic 10.3 - Marketplace Hardening

Acceptance:

- remote catalog sync/import regressions are covered
- trust and review handling is covered

## Suggested Parallel AI Coding Tracks

When work is parallelized, use these tracks:

- Track A:
  - workspace tasks
  - recipes
  - execution profiles
- Track B:
  - capabilities
  - policy
  - audit
- Track C:
  - extension manifests
  - local marketplace
  - Extension Hub APIs
- Track D:
  - channel abstraction
  - Feishu migration
  - first-party local chat
  - second external provider proof of concept
- Track E:
  - official bundles
  - demo blueprints
  - docs
- Track F:
  - community marketplace project

## Recommended First Issue Batch

If maintainers want the smallest high-leverage first wave, start with:

1. Freeze workspace task models and APIs
2. Create capability registry and core capability models
3. Freeze extension manifest models
4. Add local marketplace catalog models and list API
5. Add channel core models
6. Refactor Feishu behind the channel interface

These items establish the contracts that the rest of the platform depends on.

## Explicit Non-Goals For The First Backlog Wave

Do not block the first implementation wave on:

- polished ratings and reviews in the community marketplace
- final provider parity for rich UI features
- advanced marketplace social features
- every possible bundle or blueprint
- unrestricted shell support

The first wave should optimize for architectural correctness and preview
usability, not maximal feature count.
