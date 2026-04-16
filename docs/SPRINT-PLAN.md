# OpenHive Sprint Plan

This document turns the `0.x -> 1.0` roadmap into a public sprint structure
aligned with the issue set that shaped the preview build-out.

It assumes:

- a compressed three-week delivery cycle with AI coding support
- `0.9.x` preview quality in three weeks
- a separate hardening window before `1.0.0`

Roadmap reference:

- `docs/ROADMAP.md`
- `docs/current-status.md`
- `docs/IMPLEMENTATION-BACKLOG.md`
- `docs/ISSUE-DRAFTS.md`

## Status Snapshot

This sprint plan records the compressed preview delivery structure that shaped
the initial `0.x` build-out.

Current status on April 14, 2026:

- all sprint-scoped issues `#177` through `#214` are closed
- preview-sprint implementation has effectively moved into follow-on hardening
  and productization work
- the currently open execution stream is concentrated in issues `#250` through
  `#294`, especially provider management, channel hardening, and Kubernetes
  deployment readiness

Use `docs/current-status.md` for the live status summary and
`docs/issue-drafts/skill-governance-and-validation-gaps.md` for the
gap-driven follow-up identified after the preview sprint closed.

## Planning Rules

- Sprint scope is defined by the tracked issue set, not only by narrative
  roadmap text.
- `openhive` remains the platform runtime repo.
- `openhive-marketplace` remains the separate community marketplace project.
- `1.0.0` hardening work is intentionally outside the three-week preview sprint
  window.

## Sprint 1 - Contracts And Execution

Duration:

- Days 1-5

Target outcome:

- `0.3.0-dev`

Primary goal:

- freeze the first contract layer and ship the first governed workspace task
  lane

Primary issues in `TerryWongCode/openhive`:

- `#177` - Workspace task core models
- `#178` - Execution profile models and policy adapter wiring
- `#179` - Capability registry and core capability models
- `#180` - Extension manifest models
- `#182` - Channel core models and provider contract
- `#184` - Workspace task create/status/artifact API
- `#185` - Argv-based governed command execution
- `#213` - Bounded workspace read/search/list primitives
- `#214` - Bounded workspace write/patch primitives
- `#190` - Initial governed recipes
- `#191` - Capability metadata mapping for built-in tools

Execution focus:

- finalize typed backend contracts
- keep shell access governed through task and profile boundaries
- add file/search primitives through the governed workspace lane rather than as
  broad host-level atomic shell tools
- ensure all new contracts stay scenario-agnostic inside `server/hive/`

Sprint exit criteria:

- one governed workspace task can be created, run, inspected, and return
  artifacts
- one governed workspace task can search, read, write, and patch approved
  workspace-local files under profile and path controls
- capability, manifest, execution profile, and channel contracts are stable
  enough for downstream API and extension work

## Sprint 2 - Local Extensions And Channel Layer

Duration:

- Days 6-10

Target outcome:

- `0.6.0-alpha`

Primary goal:

- turn contracts into a usable local extension plane and provider-neutral
  runtime layer

Primary issues in `TerryWongCode/openhive`:

- `#181` - Local catalog models and source merge service
- `#186` - Capability-aware policy decision model
- `#187` - Local loader and manifest validator
- `#188` - Extension Hub list/install/enable APIs
- `#189` - Refactor Feishu behind the provider interface
- `#192` - Project and agent extension assignment API
- `#193` - Extension Hub dashboard pages
- `#194` - Capability bundle models and assignment support
- `#195` - Align routing logic to normalized inbound messages
- `#196` - Second provider proof of concept
- `#197` - Extension and capability usage audit events

Execution focus:

- ship a usable local Extension Hub path in backend and dashboard
- move Feishu behind the shared provider contract without breaking current flows
- prove the channel model with one additional provider

Sprint exit criteria:

- built-in and local extensions can be discovered, loaded, installed, and
  assigned
- Feishu is routed through the channel provider abstraction
- one second-provider path works end to end

## Sprint 3 - Preview Integration

Duration:

- Days 11-15

Target outcome:

- `0.9.0-preview`

Primary goal:

- integrate community catalog sync, lineage, governance, and preview bundles

Primary issues in `TerryWongCode/openhive`:

- `#183` - Bootstrap separate `openhive-marketplace` integration path
- `#198` - Artifact lineage for preview flows
- `#199` - Review gate for high-risk publish actions
- `#200` - Local marketplace source sync/import jobs
- `#201` - Community marketplace sync contract support
- `#202` - Excel Analysis Bundle and blueprint
- `#203` - Trend Monitor Bundle and blueprint
- `#204` - Prompt Eval or Web Dashboard Bundle and blueprint
- `#205` - Extension Hub observability and governance UI
- `#206` - Identity and binding alignment for provider-neutral channels
- `#207` - Local policy checks for install, enable, and assignment
- `#211` - Draft/eval/promote flow for project-local skill evolution
- `#212` - Provider compatibility in extensions and dashboard

Primary issues in `TerryWongCode/openhive-marketplace`:

- `#1` - Community catalog schema
- `#2` - Minimal catalog API
- `#3` - Trust and review metadata publication
- `#5` - Install reference publication on extension detail pages

Bootstrap reference:

- `docs/community-marketplace-bootstrap.md`

Execution focus:

- make the local Extension Hub consume the separate marketplace project
- make preview artifacts traceable to task, extension, and capability context
- ship cross-domain demo bundles for preview evaluation

Sprint exit criteria:

- one OpenHive instance can browse or sync a minimal remote marketplace catalog
- at least three preview demos work end to end
- review, lineage, and install policy checks are visible to operators

## Outside The Three-Week Preview Window

These issues are important, but they are not required to claim the compressed
preview target:

- `TerryWongCode/openhive#208` - Harden extension lifecycle flows
- `TerryWongCode/openhive#209` - Harden multi-provider routing
- `TerryWongCode/openhive#210` - Harden marketplace sync/import flows
- `TerryWongCode/openhive-marketplace#4` - Publisher registration and
  submission workflow

They should run in the post-preview stabilization window before `1.0.0`.

## Recommended Working Cadence

- start each sprint by confirming contract ownership and dependency order
- keep backend contracts ahead of dashboard work by at least one day
- demo one end-to-end flow before closing each sprint
- treat security, scope isolation, and audit visibility as release gates, not
  cleanup work
