# OpenHive Community Marketplace Bootstrap

This document makes the current `#183` bootstrap decision explicit for the
separate community marketplace project and defines the first catalog contract
that OpenHive preview instances are expected to consume.

## Decision Summary

For the preview-era marketplace rollout, `openhive-marketplace` should be
bootstrapped as a separate GitHub repository from the main `openhive` runtime
repo.

Recommended bootstrap target:

- repository: `terrywangcode/openhive-marketplace`
- role: public community catalog and install-reference publication
- release model: independent from `openhive`, but aligned on catalog-contract
  compatibility

This keeps the runtime product, local operational state, and dashboard UX in
`openhive`, while discovery and public catalog publication live in a separate
project with its own release cadence.

## Why This Repo Split Is The Current Default

The preview milestone needs the contract boundary to be explicit before the
external service is fully built.

Using a separate repo now gives OpenHive three benefits:

- the local Extension Hub can ship without coupling runtime releases to public
  catalog publishing
- the community catalog can evolve with its own review and moderation workflow
- future private or mirrored registries can follow the same contract without
  depending on one monolithic codebase

If the ownership model later moves into an OpenHive organization, preserve the
same repo-level split:

- `openhive` owns local marketplace behavior
- `openhive-marketplace` owns the public catalog contract and publication path

## Ownership Split

### Main `openhive` Repository

Owns:

- local marketplace APIs under `/api/extensions/*`
- dashboard Extension Hub UX
- marketplace source configuration
- sync/import jobs from remote registries
- local install, enable, disable, and assignment state
- policy enforcement for install and activation

### Separate `openhive-marketplace` Repository

Owns:

- the public community catalog contract
- public catalog hosting and search
- publisher-facing metadata publication
- trust and review metadata publication
- install-reference publication for extension versions

## Bootstrap Scope For `openhive-marketplace`

The first separate-project milestone should stay intentionally small.

Required bootstrap outputs:

- a repo with marketplace-specific docs and issue tracker
- one minimal community catalog API implementation
- catalog records for a small preview set of extensions
- stable install references that OpenHive can resolve during sync

Not required for the bootstrap:

- polished publisher onboarding
- ratings, comments, or social discovery
- advanced moderation tooling
- a full package-signing portal

Those belong in follow-up marketplace issues after the preview contract is in
use.

## Initial Community Catalog Contract

The initial contract should match the current local sync adapter in
`server/hive/extensions/sync.py`.

### Endpoint

`GET /api/catalog/extensions`

Response shape:

```json
{
  "items": [
    {
      "extension_id": "plugin.community",
      "extension_type": "plugin",
      "version": "1.2.3",
      "publisher": "openhive-labs",
      "display_name": "Community Plugin",
      "description": "Community catalog description",
      "trust_tier": "verified_public",
      "review_status": "approved",
      "supported_channel_providers": ["feishu", "web"],
      "capabilities_provided": ["analysis"],
      "capabilities_required": ["storage"],
      "install_ref": "/artifacts/plugin.community/extension.json",
      "docs_url": "/extensions/plugin.community",
      "homepage_url": "https://marketplace.example/extensions/plugin.community"
    }
  ]
}
```

Required fields per item:

- `extension_id`
- `extension_type`
- `version`
- `publisher`
- `display_name`
- `description`
- `trust_tier`
- `review_status`
- `install_ref`

Optional fields per item:

- `supported_channel_providers`
- `capabilities_provided`
- `capabilities_required`
- `docs_url`
- `homepage_url`

### Version Detail Contract

The next contract slice should add:

- `GET /api/catalog/extensions/{extension_id}/versions/{version}`

This endpoint is not required for the first local sync path, but it should be
the next community-marketplace issue after the listing contract is live.

### Publisher Metadata Contract

The next public metadata slice should add:

- `GET /api/catalog/publishers/{publisher}`

This keeps publisher identity and trust context in the marketplace project
instead of leaking that concern into the runtime repo.

## Install Reference Rules

For bootstrap, `install_ref` should resolve to a manifest file that OpenHive
can fetch directly:

- absolute URL, or
- repo-relative path resolved against the marketplace `base_url`

Accepted manifest formats:

- `extension.json`
- `extension.yaml`
- `extension.yml`

During local sync, OpenHive will:

1. fetch `GET /api/catalog/extensions`
2. resolve each `install_ref` against the source `base_url`
3. fetch the referenced manifest
4. import the record into the local catalog with community review metadata

## Local Dashboard Sync Model

The main dashboard does not talk to `openhive-marketplace` directly.

The supported flow is:

1. an OpenHive admin configures a marketplace source of type
   `community_registry`
2. the local backend sync job calls the community catalog contract
3. imported entries are stored in the local catalog roots
4. the dashboard Extension Hub reads only from the local `/api/extensions/*`
   APIs

This preserves the product rule from `docs/MARKETPLACE.md`:

- discovery and publishing happen in the community marketplace
- installation and assignment happen in the local OpenHive instance

## Bootstrap Milestones

Recommended issue order across the two repos:

1. `openhive#183` - make the repo split and initial contract explicit
2. `openhive-marketplace#1` - define the community catalog schema
3. `openhive-marketplace#2` - publish the minimal catalog API
4. `openhive-marketplace#3` - publish trust and review metadata
5. `openhive-marketplace#5` - publish stable install references on detail pages
6. `openhive#200` and `openhive#201` - complete local sync/import support

## Related Docs

- `docs/MARKETPLACE.md`
- `docs/MARKETPLACE-API.md`
- `docs/SPRINT-PLAN.md`
- `docs/IMPLEMENTATION-BACKLOG.md`
