# OpenHive Issue Drafts

This document converts the current platform backlog into issue-ready drafts that
can be copied into GitHub with minimal editing.

It is intentionally split across two project surfaces:

- `openhive` - the main runtime, dashboard, local marketplace, and channel work
- `openhive-marketplace` - the separate community marketplace project

Use this file when maintainers want to:

- create milestone boards
- batch-create issues
- coordinate parallel AI coding streams
- keep issue wording aligned with the current public docs

## Related Docs

- `docs/IMPLEMENTATION-BACKLOG.md`
- `docs/ROADMAP.md`
- `docs/MARKETPLACE.md`
- `docs/MARKETPLACE-API.md`
- `docs/CHANNELS.md`
- `docs/EXTENSIONS.md`
- `docs/issue-drafts/credential-isolation-and-relay-hardening.md`
- `docs/issue-drafts/kubernetes-productization.md`
- `docs/kubernetes-scope-guardrail.md`

## Recommended Milestones

### Main Repo: `openhive`

- `0.3.x Runtime Base`
- `0.5.x Extension Base`
- `0.7.x Channel Base`
- `0.8.x Marketplace And Governance Base`
- `0.9.x External Preview`
- `1.0.0 GA Hardening`

### Separate Repo: `openhive-marketplace`

- `0.1 Catalog Contract`
- `0.2 Marketplace Service Base`
- `0.3 Review And Publisher Flow`

## Recommended Labels

Use a consistent label system to keep issue triage fast.

### Area Labels

- `area:sandbox`
- `area:workspace`
- `area:capabilities`
- `area:policy`
- `area:extensions`
- `area:marketplace-local`
- `area:marketplace-community`
- `area:channels`
- `area:identity`
- `area:audit`
- `area:dashboard`
- `area:k8s`

### Type Labels

- `type:epic`
- `type:feature`
- `type:api`
- `type:data-model`
- `type:ui`
- `type:docs`
- `type:hardening`

### Priority Labels

- `P0`
- `P1`
- `P2`

## Dependency Legend

When copying these into GitHub, keep the dependency order explicit in issue
descriptions.

Short form used below:

- `depends on:`
- `blocks:`

## Project `openhive` Issue Drafts

### OH-01 - Define workspace task core models

- Repo: `openhive`
- Milestone: `0.3.x Runtime Base`
- Labels:
  - `area:workspace`
  - `area:sandbox`
  - `type:data-model`
  - `P0`

Summary:

Add the first stable backend models for governed workspace execution.

Scope:

- define `WorkspaceTaskRequest`
- define `WorkspaceTaskStatus`
- define `WorkspaceCommandRequest`
- define task state values and artifact references

Acceptance criteria:

- models are implemented in backend code
- models are documented in code comments or related docs
- the shapes are suitable for future OpenAPI exposure

Depends on:

- none

Blocks:

- OH-02
- OH-03
- OH-16

### OH-02 - Add workspace task create/status/artifact API

- Repo: `openhive`
- Milestone: `0.3.x Runtime Base`
- Labels:
  - `area:workspace`
  - `area:sandbox`
  - `type:api`
  - `P0`

Summary:

Implement the first end-to-end API path for governed workspace task creation,
status polling, and artifact collection.

Scope:

- task create endpoint
- status endpoint
- artifact list/read path
- basic task lifecycle wiring

Acceptance criteria:

- one workspace task can be created and observed end to end
- artifacts are retrievable through a bounded path
- no default unrestricted shell path is required

Depends on:

- OH-01

Blocks:

- OH-03
- OH-18
- OH-25

### OH-03 - Add argv-based workspace command execution

- Repo: `openhive`
- Milestone: `0.3.x Runtime Base`
- Labels:
  - `area:workspace`
  - `type:feature`
  - `P0`

Summary:

Add argv-based command execution inside workspace tasks and explicitly reject
free-form shell-string execution by default.

Acceptance criteria:

- command execution accepts argv input
- command execution respects task/profile boundaries
- shell-string execution is not the default path

Depends on:

- OH-01
- OH-02

Blocks:

- OH-17

### OH-04 - Add execution profile models and policy adapter wiring

- Repo: `openhive`
- Milestone: `0.3.x Runtime Base`
- Labels:
  - `area:sandbox`
  - `area:policy`
  - `type:data-model`
  - `P0`

Summary:

Introduce execution profiles and wire them into sandbox policy translation.

Scope:

- define `ExecutionProfile`
- map profile settings into sandbox profile generation
- support network mode, path rules, timeouts, and runtime budgets

Acceptance criteria:

- at least one task can run with a named execution profile
- profile restrictions affect runtime behavior

Depends on:

- none

Blocks:

- OH-05
- OH-17

### OH-05 - Add initial governed recipes

- Repo: `openhive`
- Milestone: `0.3.x Runtime Base`
- Labels:
  - `area:workspace`
  - `type:feature`
  - `P1`

Summary:

Add the first recipe definitions for governed workspace tasks.

Scope:

- `recipe.tabular_analysis`
- `recipe.prompt_eval`
- `recipe.web_dashboard_builder`

Acceptance criteria:

- each recipe can be selected for at least one task
- each recipe can produce at least one useful artifact in preview

Depends on:

- OH-04

Blocks:

- OH-25
- OH-26
- OH-27

### OH-05A - Add bounded workspace read/search/list primitives

- Repo: `openhive`
- Milestone: `0.3.x Runtime Base`
- Labels:
  - `area:workspace`
  - `area:sandbox`
  - `type:feature`
  - `P0`

Summary:

Add the first governed workspace file inspection primitives so tasks can locate
and inspect files without falling back to general shell commands.

Scope:

- bounded `search_files` capability with structured hits
- bounded `read_file` capability with range and size limits
- bounded `glob_files` or file-listing capability for task-local workspaces
- workspace-root validation and output caps
- internal acceleration through trusted local utilities such as `rg`, while
  keeping the public contract Python-native and structured

Acceptance criteria:

- one governed workspace task can search text, list files, and read file ranges
- path traversal outside the task workspace is rejected explicitly
- large search/read results are truncated or summarized before prompt reinjection
- the feature does not require exposing a generic `bash`-style tool to the
  agent runtime

Suggested implementation checklist:

- define typed request and response models for `search_files`, `read_file`, and
  `glob_files` or `list_files`
- add workspace-root path resolver helpers shared by read/search/list paths
- implement bounded `read_file` with line-range and char-limit enforcement
- implement bounded `glob_files` or file-listing with deterministic result caps
- implement bounded `search_files` with structured hit payloads and trusted `rg`
  acceleration behind the runtime boundary
- wire result truncation and artifact-reference behavior through the existing
  tool-output compaction path
- map the new primitives to capability metadata and execution-profile checks
- add backend tests for path traversal rejection, result caps, and successful
  reads/searches inside approved workspaces

Depends on:

- OH-01
- OH-02
- OH-03
- OH-04

Blocks:

- OH-05
- OH-25
- OH-26
- OH-27

### OH-05B - Add bounded workspace write/patch primitives

- Repo: `openhive`
- Milestone: `0.3.x Runtime Base`
- Labels:
  - `area:workspace`
  - `area:sandbox`
  - `type:feature`
  - `P1`

Summary:

Add the first governed workspace mutation primitives so tasks can create files
and apply narrow edits inside approved writable roots.

Scope:

- bounded `write_file` capability
- deterministic `patch` capability for single-occurrence search/replace edits
- writable-root validation and mutation audit metadata
- atomic-write behavior where practical
- diff or mutation preview for patch operations

Acceptance criteria:

- one governed workspace task can create a file and patch an existing file
- writes outside approved writable roots are rejected explicitly
- ambiguous or missing patch targets fail loudly
- the feature stays task-local and does not turn free-form shell writes into the
  default mutation path

Suggested implementation checklist:

- define typed request and response models for `write_file` and `patch`
- add writable-root validation helpers shared by mutation paths
- implement `write_file` with explicit overwrite behavior and atomic-write
  semantics where practical
- implement phase-1 `patch` as deterministic single-occurrence search/replace,
  not generic unified diff parsing
- emit mutation preview or diff metadata suitable for audit and future artifact
  capture
- map mutation primitives to capability metadata and stricter execution-profile
  checks than read-only primitives
- add backend tests for blocked writes, missing patch targets, ambiguous patch
  matches, and successful mutations inside approved roots

Depends on:

- OH-04
- OH-05A

Blocks:

- OH-25
- OH-26
- OH-27

### OH-06 - Create capability registry and core capability models

- Repo: `openhive`
- Milestone: `0.5.x Extension Base`
- Labels:
  - `area:capabilities`
  - `type:data-model`
  - `P0`

Summary:

Introduce capability as the main governance and assignment unit.

Scope:

- define `CapabilitySpec`
- define capability registry
- define first built-in capability set

Acceptance criteria:

- backend can register and resolve named capabilities
- capability IDs are stable and documented

Depends on:

- none

Blocks:

- OH-07
- OH-08
- OH-11

### OH-07 - Map built-in tools to capability metadata

- Repo: `openhive`
- Milestone: `0.5.x Extension Base`
- Labels:
  - `area:capabilities`
  - `type:feature`
  - `P0`

Summary:

Map existing built-in tools and workspace actions to capability IDs.

Acceptance criteria:

- a first wave of built-in tools is capability-aware
- discovery output can expose capability metadata

Depends on:

- OH-06

Blocks:

- OH-08
- OH-21

### OH-08 - Add policy decision model for capability-aware checks

- Repo: `openhive`
- Milestone: `0.5.x Extension Base`
- Labels:
  - `area:policy`
  - `area:capabilities`
  - `type:feature`
  - `P0`

Summary:

Introduce a structured `PolicyDecision` model for install, enable, and execute
checks.

Acceptance criteria:

- allow/deny/restrict/approval outcomes are represented explicitly
- at least capability execution and extension enablement use the new model

Depends on:

- OH-06
- OH-07

Blocks:

- OH-12
- OH-22

### OH-09 - Define extension manifest models

- Repo: `openhive`
- Milestone: `0.5.x Extension Base`
- Labels:
  - `area:extensions`
  - `type:data-model`
  - `P0`

Summary:

Define backend manifest models for plugin, skill pack, bundle, and blueprint.

Acceptance criteria:

- all four extension types have stable backend models
- example manifests validate correctly

Depends on:

- none

Blocks:

- OH-10
- OH-11
- OH-24

### OH-10 - Build local extension loader and validator

- Repo: `openhive`
- Milestone: `0.5.x Extension Base`
- Labels:
  - `area:extensions`
  - `type:feature`
  - `P0`

Summary:

Implement local extension loading and manifest validation.

Acceptance criteria:

- built-in and local/private example extensions can be loaded
- dependency and manifest validation failures are surfaced clearly

Depends on:

- OH-09

Blocks:

- OH-11
- OH-12

### OH-11 - Add local marketplace catalog models and service

- Repo: `openhive`
- Milestone: `0.5.x Extension Base`
- Labels:
  - `area:marketplace-local`
  - `area:extensions`
  - `type:feature`
  - `P0`

Summary:

Add the local marketplace catalog layer used by the dashboard Extension Hub.

Scope:

- catalog record model
- installed extension record model
- source record model
- merge service for built-in/private/imported sources

Acceptance criteria:

- one API service can return a merged list of extension catalog entries

Depends on:

- OH-06
- OH-09
- OH-10

Blocks:

- OH-12
- OH-13

### OH-12 - Add Extension Hub list/install/enable APIs

- Repo: `openhive`
- Milestone: `0.5.x Extension Base`
- Labels:
  - `area:marketplace-local`
  - `area:dashboard`
  - `type:api`
  - `P0`

Summary:

Expose the first dashboard-facing APIs for the local marketplace.

Scope:

- list catalog entries
- list installed extensions
- install extension
- enable/disable extension

Acceptance criteria:

- APIs are implemented in FastAPI
- APIs fit the shared API contract generation workflow

Depends on:

- OH-08
- OH-11

Blocks:

- OH-13
- OH-14

### OH-13 - Add project and agent extension assignment API

- Repo: `openhive`
- Milestone: `0.5.x Extension Base`
- Labels:
  - `area:marketplace-local`
  - `type:api`
  - `P1`

Summary:

Allow admins or project owners to assign extensions, bundles, or blueprints to
projects and agents.

Acceptance criteria:

- project-level assignment works
- agent-level assignment works

Depends on:

- OH-11
- OH-12

Blocks:

- OH-25
- OH-26
- OH-27

### OH-14 - Build Extension Hub dashboard pages

- Repo: `openhive`
- Milestone: `0.5.x Extension Base`
- Labels:
  - `area:dashboard`
  - `area:marketplace-local`
  - `type:ui`
  - `P1`

Summary:

Build the first dashboard Extension Hub pages and flows.

Scope:

- catalog list view
- extension detail view
- install/enable actions
- source/trust/type filters

Acceptance criteria:

- built-in and imported extensions can be browsed and installed from one UI

Depends on:

- OH-12

Blocks:

- OH-28

### OH-15 - Add capability bundle models and assignment support

- Repo: `openhive`
- Milestone: `0.5.x Extension Base`
- Labels:
  - `area:capabilities`
  - `type:feature`
  - `P1`

Summary:

Add named capability bundles as an operator-facing ability assignment unit.

Acceptance criteria:

- a project or agent can be assigned a named capability bundle

Depends on:

- OH-06

Blocks:

- OH-13

### OH-16 - Add channel core models and provider protocol

- Repo: `openhive`
- Milestone: `0.7.x Channel Base`
- Labels:
  - `area:channels`
  - `type:data-model`
  - `P0`

Summary:

Add provider-neutral channel core contracts.

Scope:

- `InboundMessage`
- `OutboundMessage`
- `EndpointBinding`
- `ChannelProvider`

Acceptance criteria:

- normalized message objects exist
- channel routing code can target the new model

Depends on:

- OH-01

Blocks:

- OH-17
- OH-18
- OH-19

### OH-17 - Refactor Feishu behind the channel provider interface

- Repo: `openhive`
- Milestone: `0.7.x Channel Base`
- Labels:
  - `area:channels`
  - `type:feature`
  - `P0`

Summary:

Refactor Feishu into the first concrete provider adapter.

Acceptance criteria:

- current Feishu direct/group flows work through the shared channel interface

Depends on:

- OH-03
- OH-16

Blocks:

- OH-18
- OH-19

### OH-18 - Align routing logic to normalized inbound messages

- Repo: `openhive`
- Milestone: `0.7.x Channel Base`
- Labels:
  - `area:channels`
  - `type:feature`
  - `P0`

Summary:

Update gateway routing to use normalized inbound messages and endpoint
bindings.

Acceptance criteria:

- router behavior no longer depends directly on provider payload shapes

Depends on:

- OH-02
- OH-16
- OH-17

Blocks:

- OH-19
- OH-29

### OH-19 - Add second external provider proof of concept

- Repo: `openhive`
- Milestone: `0.7.x Channel Base`
- Labels:
  - `area:channels`
  - `type:feature`
  - `P1`

Summary:

Add one external provider beyond Feishu to validate the shared channel model.

Candidate:

- Telegram
- DingTalk
- Discord

Acceptance criteria:

- at least one end-to-end agent path works for the second external provider

Depends on:

- OH-16
- OH-17
- OH-18

Blocks:

- OH-29
- OH-35

### OH-20 - Add extension and capability usage audit events

- Repo: `openhive`
- Milestone: `0.7.x Channel Base`
- Labels:
  - `area:audit`
  - `area:policy`
  - `type:feature`
  - `P1`

Summary:

Make extension and capability use visible in structured audit records.

Acceptance criteria:

- capability execution emits audit data
- extension install/enable actions emit audit data

Depends on:

- OH-08

Blocks:

- OH-21
- OH-28

### OH-21 - Add artifact lineage for preview flows

- Repo: `openhive`
- Milestone: `0.8.x Marketplace And Governance Base`
- Labels:
  - `area:audit`
  - `type:feature`
  - `P1`

Summary:

Trace artifacts back to source tasks, capabilities, and extensions.

Acceptance criteria:

- one report artifact can be traced back to its task and extensions

Depends on:

- OH-07
- OH-20

Blocks:

- OH-25
- OH-26
- OH-27

### OH-22 - Add review gate for high-risk publish actions

- Repo: `openhive`
- Milestone: `0.8.x Marketplace And Governance Base`
- Labels:
  - `area:policy`
  - `area:audit`
  - `type:feature`
  - `P1`

Summary:

Add explicit review gating for high-risk publish or release paths.

Acceptance criteria:

- high-risk actions cannot bypass review silently

Depends on:

- OH-08

Blocks:

- OH-28

### OH-23 - Add local marketplace source sync/import jobs

- Repo: `openhive`
- Milestone: `0.8.x Marketplace And Governance Base`
- Labels:
  - `area:marketplace-local`
  - `type:feature`
  - `P1`

Summary:

Add sync/import jobs for built-in, community, private, and local-upload
extension sources.

Acceptance criteria:

- one remote catalog can be synced into the local marketplace

Depends on:

- OH-11

Blocks:

- OH-24
- OH-30

### OH-24 - Add community marketplace sync contract support

- Repo: `openhive`
- Milestone: `0.8.x Marketplace And Governance Base`
- Labels:
  - `area:marketplace-local`
  - `type:api`
  - `P1`

Summary:

Implement the local side of the community catalog contract.

Acceptance criteria:

- local OpenHive can consume one remote catalog record shape from the separate
  community marketplace project

Depends on:

- OH-09
- OH-23
- OM-01

Blocks:

- OH-30

### OH-25 - Ship Excel Analysis Bundle and blueprint

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:extensions`
  - `type:feature`
  - `P1`

Acceptance criteria:

- upload file -> analyze -> label -> produce artifact works end to end

Depends on:

- OH-02
- OH-05
- OH-13
- OH-21

### OH-26 - Ship Trend Monitor Bundle and blueprint

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:extensions`
  - `type:feature`
  - `P1`

Acceptance criteria:

- monitored input -> summary -> report artifact works end to end

Depends on:

- OH-13
- OH-21
- OH-24

### OH-27 - Ship Prompt Eval or Web Dashboard Bundle and blueprint

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:extensions`
  - `type:feature`
  - `P1`

Acceptance criteria:

- governed workspace task -> useful eval or preview artifact works end to end

Depends on:

- OH-03
- OH-05
- OH-13
- OH-21

### OH-28 - Add Extension Hub observability and governance UI

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:dashboard`
  - `area:audit`
  - `type:ui`
  - `P2`

Summary:

Expose source, trust, install state, and governance context in the Extension
Hub UI.

Depends on:

- OH-14
- OH-20
- OH-22

### OH-29 - Align identity and binding models with provider-neutral channels

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:identity`
  - `area:channels`
  - `type:feature`
  - `P1`

Acceptance criteria:

- Keeper and Scout binding flows map cleanly to explicit trust and endpoint
  binding models

Depends on:

- OH-18

### OH-30 - Add local policy checks for install, enable, and assignment

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:policy`
  - `area:marketplace-local`
  - `type:feature`
  - `P1`

Acceptance criteria:

- install, enable, and assignment can fail with structured policy reasons

Depends on:

- OH-08
- OH-24

### OH-31 - Harden extension lifecycle flows

- Repo: `openhive`
- Milestone: `1.0.0 GA Hardening`
- Labels:
  - `area:extensions`
  - `type:hardening`
  - `P0`

Acceptance criteria:

- install/upgrade/disable/remove/reassign paths are regression-tested

Depends on:

- OH-12
- OH-13
- OH-30

### OH-32 - Harden multi-provider routing

- Repo: `openhive`
- Milestone: `1.0.0 GA Hardening`
- Labels:
  - `area:channels`
  - `type:hardening`
  - `P0`

Acceptance criteria:

- at least two providers are stable enough for the `1.0` gate

Depends on:

- OH-19
- OH-29

### OH-33 - Harden marketplace sync/import flows

- Repo: `openhive`
- Milestone: `1.0.0 GA Hardening`
- Labels:
  - `area:marketplace-local`
  - `type:hardening`
  - `P1`

Acceptance criteria:

- remote catalog sync/import regressions are covered

Depends on:

- OH-23
- OH-24
- OH-30

### OH-34 - Add draft/eval/promote flow for project-local skill evolution

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:extensions`
  - `type:feature`
  - `P2`

Acceptance criteria:

- one project-local skill draft can be evaluated and promoted through a
  governed path

Depends on:

- OH-02
- OH-09
- OH-20

### OH-35 - Surface provider compatibility in extensions and dashboard

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:channels`
  - `area:extensions`
  - `type:feature`
  - `P2`

Acceptance criteria:

- extension metadata and dashboard UI can show compatible providers

Depends on:

- OH-19
- OH-14
- OH-40

### OH-36 - Reposition public docs and milestones around platform preview

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:dashboard`
  - `area:channels`
  - `type:docs`
  - `P0`

Summary:

Align public-facing docs, release copy, and milestone names with OpenHive's
platform-preview positioning.

Acceptance criteria:

- public docs no longer use `Feishu-first` as product positioning
- public docs no longer describe the overall release stage as `MVP`
- Feishu is described as the current baseline integration where relevant

### OH-37 - Define Web Channel and Local Chat as a first-party provider

- Repo: `openhive`
- Milestone: `0.7.x Channel Base`
- Labels:
  - `area:channels`
  - `type:docs`
  - `type:api`
  - `P0`

Summary:

Define the first-party `web_local` provider and the Local Chat product surface
for zero-dependency onboarding.

Acceptance criteria:

- channel docs define `web_local` as a first-party provider
- the design covers direct Keeper chat and group-style Scout collaboration
- required API, routing, and session-source changes are decision-complete

Blocks:

- OH-38
- OH-39
- OH-40

### OH-38 - Add `web_local` direct Keeper chat and migrate web session sources

- Repo: `openhive`
- Milestone: `0.7.x Channel Base`
- Labels:
  - `area:channels`
  - `area:dashboard`
  - `type:feature`
  - `P0`

Acceptance criteria:

- dashboard-originated Keeper chat runs through the normalized channel model
- legacy `web` session sources migrate to explicit direct-chat source values
- web-local direct transcripts still link cleanly to runs and traces

Depends on:

- OH-16
- OH-17
- OH-18
- OH-37

### OH-39 - Add `web_local` Scout rooms and local group routing

- Repo: `openhive`
- Milestone: `0.7.x Channel Base`
- Labels:
  - `area:channels`
  - `area:dashboard`
  - `type:feature`
  - `P1`

Acceptance criteria:

- Local Chat supports group-style rooms for Scout collaboration
- room messages support explicit sender identity without external IM accounts
- Scout replies and follow-up tool messages persist in the same local-room
  transcript flow

Depends on:

- OH-18
- OH-29
- OH-37

### OH-40 - Make Local Chat the zero-dependency public onboarding path

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:dashboard`
  - `area:channels`
  - `type:ui`
  - `type:docs`
  - `P1`

Acceptance criteria:

- a public-preview user can complete one Keeper + Scout loop without external
  IM credentials
- docs and UI clearly present Local Chat as the zero-dependency evaluation path
- release guidance explains that Feishu is optional baseline integration rather
  than the product definition

Depends on:

- OH-38
- OH-39

### OH-41 - Add dashboard-first sample workspace for first-run evaluation

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:dashboard`
  - `type:ui`
  - `type:docs`
  - `P2`

Acceptance criteria:

- first-run dashboard users can enter a sample workspace instead of only seeing
  an empty projects path
- the sample explains one project-shaped story through overview, runs, review,
  and audit surfaces
- the sample includes one controlled action such as approve or reject so users
  experience governance rather than passive reading
- the sample points users into real project creation through clone or
  template-based conversion
- copy and docs describe this as a dashboard-first evaluation surface, not a
  public unrestricted playground

Depends on:

- OH-36

Notes:

- this issue does not require Local Chat in the first slice
- if Local Chat is later folded into the sample flow, coordinate with OH-40
- recommended execution order: OH-41B -> OH-41A -> OH-41C -> OH-41D -> OH-41E
- recommended ownership bias: frontend-first, backend-optional for the first
  slice

Recommended breakdown:

- OH-41A
- OH-41B
- OH-41C
- OH-41D
- OH-41E

### OH-41A - Add first-run welcome surface and sample entry point

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:dashboard`
  - `type:ui`
  - `P2`

Acceptance criteria:

- first-run users with no projects see a welcome surface instead of only the
  default empty projects state
- the welcome surface explains OpenHive through templates, operations, and
  governance rather than provider-specific setup
- the primary CTA opens the sample workspace
- the secondary CTA opens normal project creation

Depends on:

- OH-36

### OH-41B - Define seeded sample workspace data and narrative contract

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:dashboard`
  - `type:data-model`
  - `type:docs`
  - `P2`

Acceptance criteria:

- one official sample project narrative is documented and reviewed
- the sample has defined data for project summary, agents, runs, sessions,
  pending approval, audit history, and a small metric trend
- the sample data can be served through a stable mock or seeded path without
  requiring external IM credentials
- docs clearly describe the sample as a pre-release evaluation surface

Depends on:

- OH-41A

### OH-41C - Add sample project overview and highlighted activity surfaces

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:dashboard`
  - `type:ui`
  - `P2`

Acceptance criteria:

- the sample project overview includes a project story, system-shape summary,
  recent activity, pending approval summary, and audit snapshot
- the runs page highlights one review-linked Keeper run before the full table
- the sessions page highlights one operator or Scout thread before the full
  transcript table
- the sample UI keeps the recommended journey centered on overview, runs,
  review, and audit

Depends on:

- OH-41B

### OH-41D - Add sample review action and project-scoped audit feedback

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:dashboard`
  - `area:governance`
  - `type:ui`
  - `P2`

Acceptance criteria:

- the sample exposes one clear pending review surface with change summary,
  scope, expected impact, and linked run context
- a user can approve or reject the sample change without entering external
  setup flows
- the action updates visible sample state such as approval status and audit
  timeline
- the audit feedback makes it obvious that OpenHive governs project changes
  rather than only showing agent outputs

Depends on:

- OH-41C

### OH-41E - Add clone-from-sample conversion into real project creation

- Repo: `openhive`
- Milestone: `0.9.x External Preview`
- Labels:
  - `area:dashboard`
  - `type:ui`
  - `type:feature`
  - `P2`

Acceptance criteria:

- the sample includes a clear conversion CTA such as Clone This Sample or
  Create From Template
- conversion lands in a real project-create path rather than a dead-end sample
- initial create fields are prefilled from the chosen sample or template where
  possible
- post-conversion copy makes external integrations optional follow-up work, not
  the first-run prerequisite

Depends on:

- OH-41D

## Project `openhive-marketplace` Issue Drafts

### OM-01 - Define community marketplace catalog schema

- Repo: `openhive-marketplace`
- Milestone: `0.1 Catalog Contract`
- Labels:
  - `area:marketplace-community`
  - `type:data-model`
  - `P0`

Summary:

Define the public catalog schema consumed by local OpenHive instances.

Acceptance criteria:

- schema covers extension ID, type, version, publisher, trust, review, install
  ref, capabilities, and provider compatibility

Depends on:

- none

Blocks:

- OM-02
- OH-24

### OM-02 - Build minimal catalog listing API

- Repo: `openhive-marketplace`
- Milestone: `0.2 Marketplace Service Base`
- Labels:
  - `area:marketplace-community`
  - `type:api`
  - `P0`

Summary:

Implement the first community catalog listing and detail endpoints.

Acceptance criteria:

- one OpenHive instance can sync a minimal remote catalog

Depends on:

- OM-01

Blocks:

- OM-03
- OH-24

### OM-03 - Add trust and review metadata publication

- Repo: `openhive-marketplace`
- Milestone: `0.2 Marketplace Service Base`
- Labels:
  - `area:marketplace-community`
  - `type:feature`
  - `P1`

Acceptance criteria:

- catalog entries expose review status and trust tier metadata

Depends on:

- OM-02

Blocks:

- OM-04
- OH-30

### OM-04 - Add publisher registration and submission workflow

- Repo: `openhive-marketplace`
- Milestone: `0.3 Review And Publisher Flow`
- Labels:
  - `area:marketplace-community`
  - `type:feature`
  - `P2`

Acceptance criteria:

- a publisher can submit a new extension version to the marketplace

Depends on:

- OM-03

### OM-05 - Add extension detail docs and install reference publication

- Repo: `openhive-marketplace`
- Milestone: `0.2 Marketplace Service Base`
- Labels:
  - `area:marketplace-community`
  - `type:feature`
  - `P1`

Acceptance criteria:

- extension detail pages include install metadata that local OpenHive can
  resolve

Depends on:

- OM-02

## Suggested First Issue Creation Batch

If maintainers want the best first execution batch, open these first:

- OH-01
- OH-04
- OH-06
- OH-09
- OH-11
- OH-16
- OM-01

These establish the contracts that most of the platform work depends on.

When the public-repositioning and Local Chat work starts, add:

- OH-36
- OH-37

## Suggested Second Batch

After the first contract batch is in progress, open:

- OH-02
- OH-03
- OH-08
- OH-10
- OH-12
- OH-17
- OM-02

## Notes For GitHub Conversion

When turning these into GitHub issues:

- preserve the milestone mapping
- preserve dependency notes in issue bodies
- keep acceptance criteria explicit
- use the repo split strictly for community marketplace work

In particular:

- do not put community marketplace service implementation into the main
  `openhive` runtime issue board
- do not block local marketplace work on a fully polished external service
