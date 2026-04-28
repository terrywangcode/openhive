# OpenHive Marketplace API And Data Model

This document defines the recommended API and data-model shape for the
marketplace system described in `docs/MARKETPLACE.md`.

It covers two surfaces:

- the local marketplace APIs exposed by an OpenHive instance
- the catalog contract exposed by a separate community marketplace project

The goal is to keep the two layers compatible without forcing them into one
codebase or one deployment.

## Related Docs

- `docs/MARKETPLACE.md`
- `docs/community-marketplace-bootstrap.md`
- `docs/EXTENSIONS.md`
- `docs/ROADMAP.md`
- `docs/VERSIONING.md`
- `docs/IMPLEMENTATION-BACKLOG.md`
- `docs/dashboard-api-contracts.md`

## Design Principles

- the dashboard should talk only to the local OpenHive API
- the local marketplace may sync from one or more remote registries
- the community marketplace should publish a stable catalog contract
- public catalog contracts and local operational APIs should be separated
- OpenAPI remains the canonical source of truth for dashboard-facing API
  contracts

## 1. Two API Planes

### 1.1 Local Marketplace API

This API is part of the main OpenHive backend.

It is used by:

- dashboard extension hub views
- install/enable/disable flows
- assignment flows for projects and agents
- local audit and review surfaces

This is the API that should be represented in FastAPI and exported into
`packages/shared/`.

### 1.2 Community Marketplace Catalog API

This API belongs to the separate marketplace project.

It is used by:

- OpenHive local marketplace sync/import jobs
- extension browser pages on the community marketplace itself
- publisher tooling

This contract should be versioned and documented, but it should not be mixed
into the main dashboard OpenAPI unless the OpenHive backend is proxying it.

## 2. Local Marketplace Data Model

The local marketplace needs to distinguish:

- what exists in a source catalog
- what is installed locally
- what is enabled locally
- what is assigned to a project or agent

### 2.1 Source Types

```python
MarketplaceSourceType = Literal[
    "built_in",
    "community_registry",
    "private_registry",
    "local_upload",
]
```

### 2.2 Trust Tier

```python
TrustTier = Literal[
    "first_party",
    "verified_public",
    "private_signed",
    "private_unreviewed",
    "experimental",
]
```

### 2.3 Extension Catalog Record

This is what the local instance knows about an extension discovered from some
source.

```python
class ExtensionCatalogRecord(BaseModel):
    extension_id: str
    extension_type: Literal["plugin", "skill_pack", "bundle", "blueprint"]
    version: str
    publisher: str
    display_name: str
    description: str
    source_type: MarketplaceSourceType
    source_id: str
    trust_tier: TrustTier
    review_status: str
    runtime: Literal["builtin", "sandboxed_package", "remote_plugin"]
    supported_channel_providers: list[str] = []
    capabilities_provided: list[str] = []
    capabilities_required: list[str] = []
    install_ref: str | None = None
    docs_url: str | None = None
```

Current operator wording for optional built-in capability packs such as
`plugin.governed.browser` and `plugin.live.search` should come from the
existing catalog fields (`display_name`, `description`, `runtime`,
`source_type`, and `docs_url`). A dedicated `capability_pack` boolean is not
required for the current preview slice as long as those built-in descriptions
state the proof boundary truthfully.

### 2.4 Installed Extension Record

This is local operational state.

```python
class InstalledExtensionRecord(BaseModel):
    extension_id: str
    version: str
    installed_from_source_id: str
    installed_from_source_type: MarketplaceSourceType
    install_state: Literal["installed", "failed", "pending", "removed"]
    enabled: bool
    installed_at: datetime
    installed_by: str
    local_runtime_ref: str | None = None
    error: str | None = None
```

### 2.5 Project Assignment Record

```python
class ProjectExtensionAssignment(BaseModel):
    project_id: str
    extension_id: str
    version: str
    assignment_type: Literal["project", "agent", "blueprint_default"]
    agent_id: str | None = None
    enabled: bool = True
    assigned_at: datetime
    assigned_by: str
```

### 2.6 Registry Source Record

```python
class MarketplaceSourceRecord(BaseModel):
    source_id: str
    source_type: MarketplaceSourceType
    display_name: str
    base_url: str | None = None
    enabled: bool = True
    priority: int = 100
    requires_auth: bool = False
    last_sync_at: datetime | None = None
    last_sync_status: str | None = None
```

## 3. Local Marketplace API

Recommended path prefix:

- `/api/extensions/*`

### 3.1 List Catalog Entries

`GET /api/extensions/catalog`

Purpose:

- power the admin dashboard Extension Hub platform-management view
- merge built-in, community, private, and local-upload sources

Access:

- admin only
- PM discovery must use the PM-visible catalog endpoint below

Suggested query params:

- `type`
- `source_type`
- `trust_tier`
- `installed`
- `enabled`
- `q`
- `channel_provider`

Suggested response:

```python
class ListExtensionCatalogResponse(BaseModel):
    items: list[ExtensionCatalogRecord]
    total: int
```

### 3.2 List Installed Extensions

`GET /api/extensions/installed`

Admin-only local install-state view.

Suggested response:

```python
class ListInstalledExtensionsResponse(BaseModel):
    items: list[InstalledExtensionRecord]
```

### 3.3 Get Extension Detail

`GET /api/extensions/catalog/{extension_id}`

Suggested response should combine:

- catalog metadata
- install state
- source info
- assignment summary

### 3.4 Install Extension

`POST /api/extensions/install`

Admin-only instance lifecycle operation.

Suggested request:

```python
class InstallExtensionRequest(BaseModel):
    source_id: str
    extension_id: str
    version: str
```

Suggested response:

```python
class InstallExtensionResponse(BaseModel):
    extension_id: str
    version: str
    install_state: str
```

### 3.5 Enable Or Disable Extension

`POST /api/extensions/{extension_id}/enable`

Admin-only instance lifecycle operation.

```python
class SetExtensionEnabledRequest(BaseModel):
    enabled: bool
```

### 3.5a Platform Extension Governance

`GET /api/extensions/governance`

Admin reads platform visibility state for catalog entries.

`PUT /api/extensions/governance/{extension_id}`

Admin sets only the platform visibility state. PM usage rights are managed by
`/api/extensions/entitlements`; governance updates must not create or revoke PM
entitlement rows.

Visibility values:

- `hidden` — not generally PM-visible; direct PM entitlements can still surface
  the extension to those PM users only
- `internal` — PM-visible inside the platform, still requiring PM entitlement
  before use
- `published` — PM-visible in the general platform catalog, still requiring PM
  entitlement before use

Suggested request:

```python
class UpdatePlatformExtensionGovernanceRequest(BaseModel):
    visibility: Literal["hidden", "internal", "published"]
```

### 3.5b PM-Visible Extension Catalog

`GET /api/extensions/visible-catalog`

Returns extensions visible to the current PM. Items include platform-visible
extensions plus otherwise hidden extensions directly entitled to the current PM.
Items also include the current PM's entitlement record when access has been
granted, or `request_access_required=true` when the listing is generally visible
but the PM must ask an admin for permission.

### 3.5c Platform Extension Entitlements

`GET /api/extensions/entitlements`

Admin lists PM user extension entitlements. Optional query filters:
`extension_id` and `operator_user_id`.

`PUT /api/extensions/entitlements/{extension_id}/{operator_user_id}`

Admin grants or updates one PM user's usage rights for an extension.

`DELETE /api/extensions/entitlements/{extension_id}/{operator_user_id}`

Admin revokes one PM user's extension usage rights.

Entitlement rights:

- `can_assign`
- `can_edit_local_copy`
- `can_pin_version`
- `can_upgrade_version`
- `can_override_source`
- `can_promote_shared`

### 3.6 Assign Extension To Project Or Agent

`POST /api/extensions/assign`

For starter `skill_pack` and `bundle` extensions, successful assignment should
also materialize extension-managed installed-skill entries into the target
Keeper or Scout config so the runtime effect is visible through the existing
installed-skill governance model.

Suggested request:

```python
class AssignExtensionRequest(BaseModel):
    project_id: str
    extension_id: str
    version: str
    assignment_type: Literal["project", "agent", "blueprint_default"]
    agent_id: str | None = None
```

### 3.6a Retired Project Extension Authorization

`GET /api/extensions/projects/{project_id}/authorizations`

Retired compatibility lane. The route returns `410 Gone`; admin grants
extension permissions to PM users through `/api/extensions/entitlements`.

`PUT /api/extensions/projects/{project_id}/authorizations/{extension_id}`

Retired compatibility lane. The route returns `410 Gone`.

`DELETE /api/extensions/projects/{project_id}/authorizations/{extension_id}`

Retired compatibility lane. The route returns `410 Gone`.

### 3.6b List PM-Usable Extensions

`GET /api/extensions/projects/{project_id}/authorized`

Returns only the extensions usable by the current operator in the current
project, plus the matching PM entitlement record and any concrete assignment
rows.

For non-admin callers this endpoint applies PM user entitlement and normal
project access. Generally visible extensions require entitlement before use;
direct entitlement can also make a hidden extension usable for that PM. This is
the PM-facing project install source.
It intentionally replaces the raw skill-catalog view as the normal PM dashboard
abstraction.

### 3.7 List Marketplace Sources

`GET /api/extensions/sources`

Admin-only source-management view.

Suggested response:

```python
class ListMarketplaceSourcesResponse(BaseModel):
    items: list[MarketplaceSourceRecord]
```

### 3.8 Sync A Source

`POST /api/extensions/sources/{source_id}/sync`

This should trigger a sync/import job for a remote or uploaded source.
It is an admin-only source-management operation.

Suggested response:

```python
class SyncMarketplaceSourceResponse(BaseModel):
    source_id: str
    accepted: bool
    status: str
```

## 4. Community Marketplace Catalog Contract

The community marketplace should expose a stable catalog contract that local
instances can consume.

For the preview bootstrap decision and repo split, see
`docs/community-marketplace-bootstrap.md`.

Recommended path prefix:

- `/api/catalog/*`

### 4.1 List Catalog Entries

`GET /api/catalog/extensions`

Suggested filters:

- `type`
- `trust_tier`
- `channel_provider`
- `q`

Suggested response:

```python
class CommunityCatalogExtensionRecord(BaseModel):
    extension_id: str
    extension_type: str
    version: str
    publisher: str
    display_name: str
    description: str
    trust_tier: str
    review_status: str
    supported_channel_providers: list[str] = []
    capabilities_provided: list[str] = []
    capabilities_required: list[str] = []
    install_ref: str
    docs_url: str | None = None
    homepage_url: str | None = None
```

Bootstrap note:

- this listing contract is the first required contract for
  `openhive-marketplace`
- the current local sync client already consumes this record shape from
  `server/hive/extensions/sync.py`
- `install_ref` should point to a fetchable manifest path or URL

### 4.2 Get Extension Version Detail

`GET /api/catalog/extensions/{extension_id}/versions/{version}`

This should return the installable metadata for one exact version.

### 4.3 Publisher Metadata

`GET /api/catalog/publishers/{publisher}`

Useful for:

- publisher trust context
- public profile
- ownership display

### 4.4 Download Or Install Reference

The marketplace does not need to dictate one package distribution mechanism.

Supported patterns may include:

- signed package URL
- OCI reference
- manifest URL with artifact refs

The community contract only needs a stable install reference field that the
local marketplace knows how to resolve.

For the first bootstrap slice, `install_ref` should resolve directly to one of:

- `extension.json`
- `extension.yaml`
- `extension.yml`

## 5. Review And Trust State Model

Suggested review states:

- `draft`
- `submitted`
- `scan_failed`
- `under_review`
- `approved`
- `rejected`
- `deprecated`

Suggested rule:

- community marketplace publishes review status
- local marketplace enforces trust consequences

Examples:

- `approved + verified_public` may be installable on preview instances
- `submitted + experimental` may be visible but not installable by default
- `deprecated` may remain installed locally but should be flagged for review

## 6. Local Policy Checks Before Install Or Enable

The local OpenHive instance should apply policy checks before:

- install
- enable
- assignment

Checks should include:

- trust tier policy
- extension/runtime compatibility
- required channel provider support
- required secret class policy
- environment restrictions

The local dashboard should display policy failures clearly instead of silently
hiding them.

## 7. Recommended Ownership Split

### Main OpenHive Project

Should own:

- local marketplace API
- local install state
- project and agent assignment
- policy enforcement
- dashboard UI

### Community Marketplace Project

Should own:

- public catalog
- publisher workflow
- public review workflow
- trust metadata publication
- package or install-reference publication

## 8. Dashboard UX Implications

The Extension Hub should show one merged list, but each entry should expose:

- source
- trust tier
- install state
- enabled state
- compatible channels
- assignment summary

Recommended detail-page sections:

- Overview
- Source
- Trust And Review
- Capabilities
- Channels
- Install State
- Assignments

## 9. OpenAPI Guidance

For the main OpenHive repo:

- local marketplace APIs should be implemented in FastAPI
- generated through the same flow documented in
  `docs/dashboard-api-contracts.md`
- exported into `packages/shared/`

The community marketplace project may choose its own API tooling, but it should
publish a stable, documented catalog contract.

## 10. Preview-Era Scope Recommendation

For `0.9.0-preview`, the minimum useful slice is:

- local marketplace API for built-in, private, and imported catalog entries
- one community catalog contract implementation, even if minimal
- dashboard Extension Hub wired to local API
- install/enable/assign path working
- explicit repo ownership split between `openhive` and `openhive-marketplace`

Do not block preview on:

- a fully polished publisher portal
- ratings, reviews, or social features
- sophisticated package signing UX

## 11. Suggested Follow-Up Design Docs

After this document, the next logical design slices are:

- dashboard Extension Hub page design
- extension review workflow
- marketplace sync job design
- extension package format and signing
