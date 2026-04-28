# Extension Governance Boundary Hardening File-By-File Plan

> April 28, 2026 correction: the active target model is PM user-level extension
> entitlement plus PM project/agent access, not admin project-scoped extension
> authorization. Any remaining project-authorization wording is historical
> context for the earlier draft, not current product truth.

Use this plan with:

- `docs/issue-drafts/extension-governance-boundary-hardening-implementation-spec.md`
- `docs/issue-drafts/extension-governance-boundary-hardening-implementation-checklist.md`
- `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`

This file plan stays intentionally narrow. It focuses on the smallest likely
file set needed to harden the three permission boundaries identified in the
April 28, 2026 review.

## Implementation stance

- Preferred first pass:
  - lock down backend admin boundaries before changing dashboard behavior
  - introduce explicit visibility/entitlement contracts before polishing PM hub
    UX
  - keep PM entitlement plus project/agent access as the usage boundary and
    layer PM visibility on top of it
  - treat raw skill-policy remnants as compatibility-only until they can be
    fully retired safely
- Explicit defer for this slice:
  - no org-wide RBAC redesign
  - no replacement of installed-skill runtime internals
  - no live multi-user proof claims
  - no full marketplace application/request workflow unless needed for the
    chosen entitlement model

## Required target modules

### 1. Platform route enforcement: `server/hive/gateway/api/extensions.py`

- Purpose:
  - make instance-level extension management admin-only and add scope-aware
    extension catalog behavior
- Expected changes:
  - add `_require_admin_user()` to platform routes
  - define or consume the PM-visible discovery contract
  - filter `/projects/{project_id}/authorized` by platform visibility for
    non-admin users
- Why this file is required:
  - it currently hosts the exact routes named in the review findings

### 2. Legacy project skill route hardening: `server/hive/gateway/api/projects.py`

- Purpose:
  - eliminate client-controlled actor-role widening and reduce PM dependence on
    raw skill catalog/policy routes
- Expected changes:
  - derive actor role from `current_user` or server-internal context
  - deny or hide PM access to compatibility-only skill routes
  - keep admin/system compatibility behavior explicit if still required
- Why this file is required:
  - it currently exposes `skills/catalog`, skill-policy routes, and PM-facing
    compatibility semantics

### 3. Project default seeding: `server/hive/gateway/project_service.py`

- Purpose:
  - stop new project defaults from teaching PM raw skill grants as the canonical
    product model
- Expected changes:
  - remove PM-facing product dependence on seeded `skill_policy.install_grants`
    or clearly label the remaining data as compatibility-only
- Why this file is required:
  - current project creation still writes the raw install-grant matrix into new
    config files

### 4. Platform governance persistence: `server/hive/db/models.py`

- Purpose:
  - host durable platform visibility and optional PM entitlement state
- Expected changes:
  - add one or more new ORM models for platform extension governance and, if
    chosen, PM-specific entitlements
- Why this file is likely required:
  - platform visibility and PM entitlement need durable, DB-backed state

### 5. Scope registration / DB access: `server/hive/db/scoped.py`

- Purpose:
  - keep new governance tables reachable through approved scoped DB patterns
- Expected changes:
  - register any new governance model that belongs in scoped access helpers
- Why this file may be required:
  - repo architecture requires scoped database access through the shared
    abstraction

### 6. Alembic migration(s): `server/hive/db/migrations/versions/*`

- Purpose:
  - materialize the chosen persistence changes safely
- Expected contents:
  - platform governance table creation
  - optional entitlement table creation
  - safe defaults/backfill strategy for existing catalog entries
- Why these files are required:
  - visibility and entitlement state should not live only in code defaults

### 7. Shared API contracts: `packages/shared/api_types.py` and `packages/shared/api_types.ts`

- Purpose:
  - keep backend and dashboard aligned on visibility states, entitlement,
    scoped catalog responses, and any reduced legacy skill-policy exposure
- Expected changes:
  - add platform governance and PM-visible catalog types
  - remove or narrow public client-facing `actor_role` inputs where appropriate
- Why these files are required:
  - this slice changes contracts consumed by both server and web

### 8. Web API client: `web/src/lib/api.ts`

- Purpose:
  - route admin and PM clients to the correct scoped extension endpoints
- Expected changes:
  - separate admin hub calls from PM-visible discovery calls
  - stop PM flows from depending on raw skill-policy fetches
  - adjust mocks/helpers for the new contract
- Why this file is required:
  - it is the typed client bridge for all extension and project API usage in
    the dashboard

### 8a. Frontend copy and mocks

- `web/src/lib/i18n/dashboard-module-catalogs.ts`
- `web/src/lib/e2e-mocks.ts`

Purpose:

- keep PM/admin wording and mocked API behavior aligned with the new scoped
  contracts

Expected changes:

- add or revise copy for visible-versus-authorized states
- update mock extension and project responses so tests stop depending on PM raw
  skill-policy semantics

Why these files are likely required:

- the dashboard already centralizes extension copy there, and e2e/unit mocks
  currently encode old API expectations

### 9. Admin and PM hub surfaces

- `web/src/app/extensions/extensions-client-page.tsx`
- `web/src/app/extensions/[extensionId]/extension-detail-client-page.tsx`

Purpose:

- make the extension hub truthful for both admin and PM roles

Expected changes:

- admin sees platform management controls
- PM sees a visibility-aware discovery experience without install/source/remove
  controls
- any detail page respects the same scoped contract

Why these files are required:

- they currently consume global catalog/installed/source endpoints directly

### 10. Admin PM entitlement surface: `web/src/components/project-extension-entitlement-section.tsx`

- Purpose:
  - keep PM extension entitlement explicitly admin-managed while making it aware
    of hidden/internal catalog items
- Expected changes:
  - consume admin-scoped governance data where needed
  - preserve entitlement editing without leaking PM-only discovery semantics
- Why this file is required:
  - it is the current dashboard surface for PM extension entitlement

### 11. Backend regression tests

- `server/tests/test_gateway/test_api_extensions.py`
- `server/tests/test_gateway/test_api_projects.py`
- `server/tests/test_e2e/test_api_smoke.py`

Purpose:

- prove admin boundary enforcement, PM visibility layering, PM-entitled project
  usable filtering, and actor-role spoof denial

Why these files are required:

- they already cover the relevant extension and project API surfaces

### 12. Frontend regression tests and E2E

- `web/src/lib/extensions-hub.test.ts`
- `web/src/components/project-extension-entitlement-section.test.tsx`
- `web/e2e/extensions.spec.ts`
- `web/e2e/project-extension-operations.spec.ts`
- `web/e2e/project-skill-governance.spec.ts`

Purpose:

- prove PM/admin surface separation and the removal of PM raw skill-governance
  dependence

Why these files are required:

- they already map closely to extension hub and project settings behavior

### 13. Docs and issue-draft truth

- `docs/EXTENSIONS.md`
- `docs/MARKETPLACE.md`
- `docs/MARKETPLACE-API.md`
- `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`

Purpose:

- make the layered extension governance model canonical and cross-link the new
  spec set

Why these files are required:

- current docs still leave room for old skill-first or single-layer catalog
  interpretations

## Files explicitly not required for the first pass

- `server/hive/agent/**`
  - agent runtime execution should not need architectural rewrites for this
    permission-boundary slice
- `deploy/k8s/**`
  - no deployment-manifest change is required for source/test proof
- `web/src/lib/i18n/dashboard-admin-module-catalogs.ts`
  - only touch if admin wording changes beyond existing extension-governance
    vocabulary

## Recommended commit slices

### Slice 1 - Backend admin boundary lock

Suggested files:

- `server/hive/gateway/api/extensions.py`
- `server/tests/test_gateway/test_api_extensions.py`
- `server/tests/test_e2e/test_api_smoke.py`

Suggested commit message:

- `Restrict platform extension routes to admins`

Suggested validation:

- `cd server && ./.venv/bin/python -m pytest tests/test_gateway/test_api_extensions.py -q`
- `cd server && ./.venv/bin/python -m pytest tests/test_e2e/test_api_smoke.py -q`
- `cd server && uv run ruff check hive/ tests/`

### Slice 2 - Visibility and entitlement contract

Suggested files:

- `server/hive/db/models.py`
- `server/hive/db/scoped.py`
- `server/hive/db/migrations/versions/*`
- `server/hive/gateway/api/extensions.py`
- `packages/shared/api_types.py`
- `packages/shared/api_types.ts`
- `server/tests/test_gateway/test_api_extensions.py`

Suggested commit message:

- `Add scoped extension visibility governance`

Suggested validation:

- `cd server && ./.venv/bin/python -m pytest tests/test_gateway/test_api_extensions.py -q`
- `cd server && uv run ruff check hive/ tests/`

### Slice 3 - PM hub and project UI migration

Suggested files:

- `web/src/lib/api.ts`
- `web/src/app/extensions/extensions-client-page.tsx`
- `web/src/app/extensions/[extensionId]/extension-detail-client-page.tsx`
- `web/src/components/project-extension-entitlement-section.tsx`
- related frontend tests and e2e files

Suggested commit message:

- `Split PM extension discovery from admin hub controls`

Suggested validation:

- `cd web && npm run test`
- `cd web && npm run test:e2e`

### Slice 4 - Legacy skill-policy hardening

Suggested files:

- `server/hive/gateway/api/projects.py`
- `server/hive/gateway/project_service.py`
- `packages/shared/api_types.py`
- `packages/shared/api_types.ts`
- `server/tests/test_gateway/test_api_projects.py`
- `web/e2e/project-skill-governance.spec.ts`

Suggested commit message:

- `Retire PM raw skill policy access paths`

Suggested validation:

- `cd server && ./.venv/bin/python -m pytest tests/test_gateway/test_api_projects.py -q`
- `cd server && uv run ruff check hive/ tests/`
- `cd web && npm run test:e2e`

### Slice 5 - Docs and cross-links

Suggested files:

- `docs/EXTENSIONS.md`
- `docs/MARKETPLACE.md`
- `docs/MARKETPLACE-API.md`
- `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`
- the new spec/checklist/file-plan set if wording shifts during implementation

Suggested commit message:

- `Document extension governance layering`

Suggested validation:

- doc review against the final route and UI truth
- rerun any touched backend/frontend checks from earlier slices if contracts
  changed during documentation cleanup
