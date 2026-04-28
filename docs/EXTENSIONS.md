# OpenHive Extensions

OpenHive supports a governed extension model so the platform can remain
scenario-agnostic while still supporting diverse business workflows.

This document describes the public extension concepts. Maintainer-only
implementation notes may live in the private companion docs repo, but the
public extension contract should stay in this doc and the related public docs.

Related docs:

- `docs/ROADMAP.md` for when extension and marketplace milestones are expected
- `docs/VERSIONING.md` for the current preview-to-GA release policy
- `docs/MARKETPLACE.md` for the two-layer marketplace architecture
- `docs/MARKETPLACE-API.md` for the local and community marketplace API shape
- `docs/IMPLEMENTATION-BACKLOG.md` for implementation slices derived from the
  public extension roadmap
- `docs/DOC-ALIGNMENT.md` for how extension terminology relates to older
  "skill marketplace" wording
- `docs/ARCHITECTURE.md` for the rule that core runtime stays scenario-agnostic

## Goals

The extension system exists to solve two competing needs at the same time:

- agents must stay flexible enough to support new business workflows
- the core runtime must stay stable, maintainable, and secure

OpenHive therefore does not solve every new scenario by adding more built-in
core code or by granting unrestricted shell access. Instead, it combines:

- built-in atomic capabilities
- governed workspace task execution
- extensions that add capabilities or higher-level workflows

## Extension Types

OpenHive uses one public umbrella term: `extension`.

Under that umbrella, there are four concrete types.

OpenHive currently uses the existing `plugin` type for optional built-in
capability packs such as governed browser and governed live search. Those
entries are still plugins in the catalog and API; "capability pack" is
operator-facing wording for how those first-class tool families are packaged
and activated.

### Plugin

A plugin adds new platform capabilities.

Typical plugin responsibilities:

- new data connectors
- new artifact renderers
- new deploy targets
- new execution recipes
- new policy packs

Use a plugin when the platform needs a new thing it can do.

### Skill Pack

A skill pack adds reusable task logic on top of existing capabilities.

Typical skill pack responsibilities:

- prompts
- routing logic
- evaluation logic
- domain workflow logic
- reusable transformation steps

Use a skill pack when the platform already has the needed capabilities and you
want a better way to use them.

### Bundle

A bundle packages multiple extensions together into one installable solution.

A bundle can include:

- plugins
- skill packs
- policy defaults
- recommended recipes
- dashboard presets

Use a bundle when users should install one complete solution instead of
assembling parts by hand.

### Blueprint

A blueprint is a project or agent template.

A blueprint typically defines:

- an agent archetype
- the required bundle set
- default schedules
- default policies
- default channel bindings

Use a blueprint when you want a ready-to-run starting point for a use case such
as governed review loops, tabular analysis, or support QA.

## Relationship Between Plugins And Skills

The distinction must stay clear:

- plugins add capabilities
- skill packs consume capabilities

This keeps the core model understandable and keeps security review focused.

Examples:

- a Twitter connector belongs in a plugin
- a trend-analysis workflow belongs in a skill pack
- an "industry monitoring" solution belongs in a bundle

## Built-In Capabilities Vs Governed Workspace Tasks

OpenHive supports two ways for agents to get work done.

### Built-In Atomic Capabilities

These are stable, structured capabilities such as:

- file parsing
- table writing
- artifact generation
- approval requests
- message sending

These are the default path for common workflows.

### Governed Workspace Tasks

Some tasks are too open-ended for a fixed capability set:

- prompt evaluation
- model training orchestration
- web dashboard generation
- code generation
- preview deployment

For those cases, OpenHive uses a governed workspace task lane instead of giving
agents unrestricted shell access on the host.

The governed workspace lane is:

- task-local
- recipe-bound
- profile-bound
- auditable
- policy-controlled

## Extension Sources

An OpenHive instance can work with extensions from multiple sources:

- built-in extensions shipped with OpenHive
- official remote marketplace extensions
- private remote registry extensions
- local uploaded bundles

The dashboard should show these through one `Extension Hub`, while still making
the source visible.

For the full local-vs-community marketplace model, see `docs/MARKETPLACE.md`.

## Trust Tiers

Extensions are not all trusted equally.

Recommended trust tiers:

- `first_party`
- `verified_public`
- `private_signed`
- `private_unreviewed`
- `experimental`

The trust tier influences:

- whether the extension can run in production
- whether it can use sensitive secrets
- whether it can request network access
- whether it can be auto-upgraded

## Typical Installation Flow

1. A platform admin opens the Extension Hub management view.
2. The admin chooses a built-in, public, private, or local extension.
3. OpenHive validates compatibility, trust tier, and policy requirements.
4. The extension is installed locally into the instance.
5. The admin sets platform visibility and grants PM user entitlements as needed.
6. An entitled PM assigns the extension to a project or agent they manage.
7. For `skill_pack` and `bundle` starter extensions, assignment materializes the
   governed installed-skill entries for the target Keeper or Scout.
8. PMs can later revoke one project or Scout target with `unassign`
   without disabling the extension instance-wide.
9. The platform exposes only the capabilities allowed by policy.

## PM Entitlement And Project Operations

OpenHive now treats extensions as the PM-facing project operations model.
Installed skills still exist, but they are the runtime activation lane rather
than the primary product abstraction.

The permission model has five distinct layers:

1. platform governance: admins install, enable, remove, sync sources, and set
   whether each extension is `hidden`, `internal`, or `published`
2. PM visibility: PM extension discovery shows all platform-visible extensions
   (`internal` or `published`) even when the PM does not yet have usage rights;
   a direct PM entitlement also makes an otherwise `hidden` extension visible to
   that PM only
3. PM entitlement: admins grant or revoke extension usage rights for a PM user,
   including `can_assign`, `can_edit_local_copy`, `can_pin_version`,
   `can_upgrade_version`, `can_override_source`, and `can_promote_shared`
4. project/agent access: PMs may apply entitled extensions only inside projects
   and agent targets they are allowed to manage
5. runtime assignment / materialization: assigning a starter extension
   materializes auditable installed-skill entries for the selected Keeper or
   Scout target

Current project rules:

- instance-level install, enable, and trust decisions still happen in the
  admin Extension Hub
- PM Extension Hub discovery is a platform-visible directory, not the admin
  lifecycle/source-management surface
- admin grants extension permissions to PM users, not directly to projects or
  agents
- PM project operations require a PM user entitlement and normal project/agent
  access; platform-visible extensions can be discovered before entitlement, and
  directly entitled hidden extensions are visible only to that PM
- each PM entitlement can independently control `can_assign`,
  `can_edit_local_copy`, `can_pin_version`, `can_upgrade_version`,
  `can_override_source`, and `can_promote_shared`
- PM project settings show only extensions the current PM is entitled to use;
  the global Extension Hub may still show visible but unentitled extensions with
  an ask-admin/access-needed state
- PM local-copy editing is allowed by default for extension-managed installed
  copies unless admin revokes that right
- direct skill-install APIs remain advanced or admin compatibility lanes during
  migration; they are not the normal PM flow
- raw `skill_policy.install_grants` remains a runtime compatibility contract;
  public PM flows must not depend on client-supplied `actor_role` or raw skill
  catalogs

This keeps the public model simple: admin controls platform trust and PM
entitlements, PM assigns entitled extensions to their own project targets, and
the runtime still executes auditable installed-skill assignments and materialized
agent-local copies.

## What Ships With OpenHive

OpenHive should ship with:

- built-in atomic capabilities
- a small official extension set
- a few official bundles and blueprints

Recommended first-party bundles:

- Governed Browser Tools (`plugin.governed.browser`) as an optional built-in
  capability pack for the first-class browser tool family, kept as a built-in
  extension surface rather than a business-specific core feature. Current proof
  remains limited to deterministic local fixture automation, not unrestricted
  external browsing.
- Governed Live Search (`plugin.live.search`) as an optional built-in
  capability pack for the first-class `search_live` tool. Current proof
  includes deterministic fixture coverage plus provider-backed Tavily evidence;
  the built-in package itself does not broaden provider or scope claims.
- Excel Analysis Bundle
- Prompt Eval Bundle
- Trend Monitor Bundle
- Document Assistant Bundle (`bundle.document.assistant`) backed by
  `skill_pack.document.reader`
- Presentation Workflow Bundle (`bundle.presentation.authoring`) backed by the
  governed sandbox presentation recipe instead of a direct PPTX-writing skill

## What Should Not Live In Core

To keep the repository maintainable, OpenHive should avoid merging every
business-specific extension into the core repository.

Core should keep:

- runtime contracts
- extension contracts
- loader and installer infrastructure
- policy infrastructure
- official curated extensions

Third-party or organization-specific extensions should live outside the core
repository and be installed through the extension system.
