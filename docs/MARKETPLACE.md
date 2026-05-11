# OpenHive Marketplace Architecture

This document defines the recommended marketplace architecture for OpenHive.

The key design choice is that OpenHive should support two marketplace layers at
the same time:

- a local, instance-scoped marketplace inside the OpenHive dashboard
- a separate community marketplace project that is operated outside the main
  OpenHive application repository

This mirrors the general product model used by editors such as VS Code:

- the main product includes an in-product extension browser and installer
- the public extension catalog and submission workflow live in a separate
  service

## Goals

The marketplace model must support all of the following:

- first-party built-in extensions
- public community extensions
- private organization-specific extensions
- experimental or draft extensions
- controlled installation by admins
- policy-aware PM entitlement and assignment of extensions to agents and projects

It must also avoid two failure modes:

- turning the main OpenHive repository into a dumping ground for business-specific
  code
- forcing every OpenHive deployment to depend directly on a single public
  hosted service

## Terms

OpenHive uses the extension model described in `docs/EXTENSIONS.md`.

Marketplace-facing extension types are:

- plugin
- skill pack
- bundle
- blueprint

In product UI, these should all appear through a single `Extension Hub`
experience, with filtering by type, source, trust, and install state.

## Two-Layer Marketplace Model

### 1. Local Marketplace

The local marketplace is part of each OpenHive deployment.

It lives inside the product experience:

- dashboard APIs
- dashboard installation UI
- local install/enable/disable flows
- project and agent assignment flows

The local marketplace is the operational control point for a specific instance.

Responsibilities:

- list built-in extensions through admin platform-management APIs
- expose a separate PM-visible directory filtered by platform visibility and
  annotated with PM entitlement state
- list installed extensions
- import or sync extension indexes
- install extensions into the instance
- enable or disable extensions
- assign extensions, bundles, or blueprints to projects and agents
- manage PM user extension entitlements for PM-facing project operations
- apply trust-tier and policy checks before activation

### 2. Community Marketplace

The community marketplace is a separate project or subproject.

It should not be tightly coupled to the main OpenHive application repository or
runtime deployment.

Recommended positioning:

- separate service
- separate domain
- separate submission and review workflow
- independent release cycle

Responsibilities:

- publisher registration
- extension metadata hosting
- public listing and search
- version publishing
- compatibility metadata
- trust and review status publication
- downloadable extension manifests and artifacts

The community marketplace can be:

- an official OpenHive-operated service
- an OpenHive subproject
- or a separately deployed compatible implementation

The important part is the contract, not a hard dependency on one server.

## Relationship Between The Two Layers

The local marketplace consumes metadata or packages from one or more registries.

Possible sources:

- built-in catalog bundled with OpenHive
- official community marketplace index
- private organization marketplace index
- local uploaded extension bundles

The local marketplace should never assume that the public community service is
the only source of extensions.

## Current Bootstrap Decision

For the current preview track, the separate community marketplace should be
bootstrapped as its own repository:

- `terrywangcode/openhive-marketplace`

That repository is the planned home for:

- the public community catalog contract
- public listing and publisher metadata
- trust and review publication
- install-reference publication

The main `openhive` repository remains responsible for the local Extension Hub,
source sync/import, install/enable flows, and assignment policy.

See `docs/community-marketplace-bootstrap.md` for the explicit bootstrap plan
and the first contract slice expected by the local sync implementation.

## Project Authorization Layer

The marketplace install state is not the full project-governance story.
OpenHive now separates four concerns:

- platform governance — whether admins have installed/enabled the extension and
  whether the listing is `hidden`, `internal`, or `published`
- PM visibility — whether a PM can discover the extension
- PM entitlement — whether a PM may assign or customize the extension across
  projects they manage
- project/agent access — whether the PM controls the target project or agent
- concrete assignment — which Keeper or Scout target currently carries the extension-derived runtime copy

This keeps PM-facing project operations extension-first without collapsing the
runtime back into raw skill-governance terms. Raw installed-skill policy remains
an admin/system compatibility layer, not the PM product catalog.

## Product Model

### What Users See In The Dashboard

Admins and PMs interact with role-scoped views of one in-product `Extension Hub`.
Admins manage instance lifecycle, sources, visibility, and PM entitlements;
PMs browse visible entries and assign entitled extensions to projects or agents
they manage.

The admin UI should show extensions from multiple sources in one place, similar
to VS Code:

- Built-in
- Community
- Private
- Experimental

Each entry should make the source explicit.

For first-party built-ins like `plugin.governed.browser` and
`plugin.live.search`, the Extension Hub should describe them as optional
built-in capability packs. That wording describes packaging and activation, not
proof breadth: browser is currently proven only for deterministic local fixture
automation, while live search has deterministic fixture coverage plus
provider-backed Tavily proof.

Recommended filters:

- type
- source
- trust tier
- installed state
- enabled state
- compatible channels

### What The Community Marketplace Shows

The community marketplace should be the broader discovery and publishing
surface.

It should allow users to:

- browse extensions
- search by use case and type
- review extension metadata
- read documentation
- see trust/review status
- publish updates
- download or reference install metadata

OpenHive dashboard users do not need to leave the dashboard for every install,
but the external marketplace remains the canonical public catalog.

## Why The Community Marketplace Should Be A Separate Project

This separation is recommended for both architectural and operational reasons.

### Architectural reasons

- marketplace publishing concerns differ from runtime concerns
- review and trust pipelines evolve differently from agent runtime code
- public catalog APIs should not be blocked on product deployment cadence

### Operational reasons

- the marketplace can scale independently
- it can have its own moderation or abuse controls
- it can be open-sourced separately or operated as a managed service
- private OpenHive deployments can choose not to connect to it

### Ecosystem reasons

- extension authors can target one shared catalog API
- the marketplace can outlive one release cycle of the main app
- the extension ecosystem becomes broader than a single repo tree

## Recommended Marketplace Contracts

The external marketplace should publish a catalog contract that the local
marketplace can consume.

At minimum, the local marketplace needs:

- extension ID
- extension type
- version
- publisher
- trust/review tier
- compatibility metadata
- supported channel providers
- required capabilities or provided capabilities
- download or install reference

The local marketplace should then resolve:

- whether the extension may be installed
- whether it may be enabled
- whether it may be assigned to a project or agent

## Trust And Review Model

The marketplace is not just a package browser. It is also a trust boundary.

Recommended trust tiers:

- `first_party`
- `verified_public`
- `private_signed`
- `private_unreviewed`
- `experimental`

The community marketplace should publish trust metadata.

The local marketplace should enforce the consequences of that metadata.

Examples:

- a `verified_public` skill pack may be installable in preview environments
- a `private_signed` plugin may be allowed in production for one organization
- an `experimental` draft may be visible but blocked from production enablement

## Review Scope By Extension Type

Different extension types should be reviewed at different levels.

### Plugin

Plugins add capability surface and therefore need the strongest review.

Typical checks:

- manifest validity
- dependency and package scan
- network and secret declarations
- compatibility validation
- sandbox boundary review

### Skill Pack

Skill packs usually add workflow logic, prompts, and evaluation behavior.

Typical checks:

- manifest validity
- declared capability usage
- prompt and safety review
- subprocess/runtime restrictions

### Bundle

Bundles need composition review:

- are dependencies valid
- do included trust tiers conflict
- does the bundle make sense as one installable solution

### Blueprint

Blueprints need product review:

- does the agent archetype match the use case
- are default bundles and policies coherent
- do the default channels and schedules make sense

## Local Installation Flow

Recommended local flow:

1. Admin opens the Extension Hub.
2. Admin browses built-in, community, private, or experimental extensions.
3. Admin inspects trust tier, version, and compatibility.
4. OpenHive validates local policy constraints.
5. Admin installs the extension into the instance.
6. Admin enables it globally or for a target project.
7. Project owner assigns it to one or more agents or blueprints.

The important distinction is:

- the community marketplace is where discovery and publishing happen
- the local marketplace is where operational installation and assignment happen

## Private Marketplace Support

OpenHive should also support private registries.

Examples:

- a company-internal extension registry
- an air-gapped artifact mirror
- a partner-operated registry

The local marketplace should treat these as alternate sources, not as special
cases bolted onto the side.

## Relationship To Skills And Plugins

The dashboard marketplace should not expose a confusing split between "skills"
and "plugins" as two unrelated systems.

Instead:

- the product surface is `extensions`
- filtering reveals whether an item is a plugin, skill pack, bundle, or
  blueprint

This keeps the user experience simpler while preserving the internal type
system.

## Recommended Project Layout

The marketplace architecture should evolve toward:

- `openhive` - main runtime, dashboard, local marketplace integration
- `openhive-marketplace` - separate public marketplace service
- `openhive-extension-sdk` - manifest and packaging SDK
- `openhive-official-extensions` - official extension collection

Current bootstrap choice:

- separate repositories with a documented contract boundary

Future organization layout may still group these under one owner or org, but
the runtime product and the public marketplace should remain separate projects
with separate release cadence and issue tracking.

## Base-To-Preview Recommendation

For the current `0.x` phase:

- first ship the local marketplace inside OpenHive
- define the external catalog contract early
- keep the first community marketplace implementation minimal
- do not block local install flows on a polished public marketplace product
- keep the `openhive-marketplace` bootstrap small and contract-first

This lets OpenHive ship a strong preview while keeping the long-term ecosystem
path open.

## Related Docs

- `docs/EXTENSIONS.md`
- `docs/MARKETPLACE-API.md`
- `docs/community-marketplace-bootstrap.md`
- `docs/IMPLEMENTATION-BACKLOG.md`
- `docs/ISSUE-DRAFTS.md`
- `docs/ROADMAP.md`
- `docs/VERSIONING.md`
- `docs/DOC-ALIGNMENT.md`
