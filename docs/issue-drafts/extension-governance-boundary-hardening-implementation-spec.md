# Structural Spec: Extension Governance Boundary Hardening For Admin, PM Visibility, And Legacy Skill Compatibility

> April 28, 2026 correction: the implemented product model has been revised
> from project-scoped admin authorization to PM user-level extension
> entitlement. Admins grant and revoke extension rights for PM users; PMs then
> assign entitled extensions to projects and agents they manage. Retired
> project-authorization route references in this draft are historical context,
> not current product truth.

Use this implementation-facing spec with:

- `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`
- `docs/EXTENSIONS.md`
- `server/hive/gateway/api/extensions.py`
- `server/hive/gateway/api/projects.py`
- the April 28, 2026 review findings captured in the current task thread

This spec is intentionally narrower than the broader extension-first draft. It
focuses on the remaining repo-truth gaps between the intended layered extension governance model
and the current implementation.

## 1. Summary

- Problem:
  - OpenHive already models PM user-level extension entitlement, but the
    governance layers are still blurred.
  - Instance-scoped Extension Hub lifecycle routes are still available to any
    authenticated user, so a PM can currently install, enable, disable, remove,
    inspect installed extensions, and sync marketplace sources.
  - The global extension catalog is still effectively one shared logged-in view,
    while PM usability filtering only happens on the project usable-extension
    endpoint. That means "admin listed it", "PM can see it", and "PM can use
    it" are not distinct truths.
  - Legacy raw skill governance still leaks into PM semantics through
    `skill_policy.install_grants`, project skill-policy responses, and the
    public `skills/catalog` route.
  - `GET /api/projects/{project_id}/skills/catalog` still trusts the request
    `actor_role`, which lets a PM ask for `admin` semantics and compute a
    broader catalog than the PM session should ever see.
- Desired outcome:
  - Admin owns all instance-scoped extension hub lifecycle operations and
    platform governance metadata.
  - PM-facing extension discovery is split into a platform visibility layer and
    a separate PM entitlement plus project/agent access layer.
  - PM entitlement is the user-level grant boundary, and project/agent access
    plus runtime assignment remains required for actual use.
  - PM-facing extension flows no longer depend on raw skill catalogs,
    client-supplied actor roles, or `skill_policy.install_grants` semantics.
  - Legacy skill-policy surfaces remain only as explicit admin/system
    compatibility lanes until they can be retired without breaking runtime
    internals.
- Primary users/roles affected:
  - `admin`
  - `pm`
  - `system`
  - Keeper
  - Scout
  - maintainers of builtin extensions, catalog metadata, and dashboard policy
    surfaces
- Assumptions:
  - OpenHive's main isolation boundary remains the project, not the PM account.
  - Installed skills remain the runtime materialization layer; this slice does
    not try to remove them from the backend runtime.
  - Gateway flows must stay LLM-free.
  - The first truthful implementation slice may keep some compatibility data in
    project config, but PM product semantics must stop depending on it.
  - Platform visibility can be introduced with conservative defaults and admin
    tooling before every future marketplace workflow is polished.
- Non-goals:
  - treating PM-global entitlement as sufficient without project/agent access
    and runtime assignment checks
  - introducing organization-wide RBAC beyond current admin/PM/system roles
  - redesigning the full marketplace publishing model
  - removing installed-skill internals from runtime execution in this slice
  - claiming multi-user live proof without saved evidence

## 2. Classification

- Goal:
  - Make OpenHive's extension governance follow the intended layered model:
    platform governance, PM visibility, PM entitlement, project/agent access, and runtime assignment.
- Initiative:
  - Extension-first project operations hardening.
- Epic(s):
  - instance-scoped extension governance lockdown
  - PM-visible extension directory and entitlement layering
  - legacy raw skill compatibility retirement from PM flows
  - validation, docs, and migration hardening
- Existing backlog / issue / protocol references:
  - `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `server/hive/gateway/api/extensions.py`
  - `server/hive/gateway/api/projects.py`
  - `server/hive/gateway/project_service.py`
  - `server/tests/test_gateway/test_api_extensions.py`
  - `server/tests/test_gateway/test_api_projects.py`
  - `web/e2e/extensions.spec.ts`
  - `web/e2e/project-extension-operations.spec.ts`
  - `web/e2e/project-skill-governance.spec.ts`

Major item classification:

- bug:
  - PM can invoke instance-level extension lifecycle and source-management APIs
  - global catalog visibility is not actually separated from project
    authorization
  - project skill catalog trusts client-supplied `actor_role`
- enabler:
  - add durable platform visibility and PM entitlement contract
  - remove PM dependence on raw skill-policy surfaces while preserving runtime
    compatibility
- story:
  - admin manages extension listing and visibility independently from project
    usage rights
  - PM sees only the right catalog at the right scope and uses only extension-
    first flows
- spike:
  - none required before starting; current repo truth is already strong enough
    to shape the implementation

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/gateway/api/extensions.py`
  - `server/hive/gateway/api/projects.py`
  - `server/hive/gateway/project_service.py`
  - `server/hive/extensions/policy.py`
  - `server/hive/db/models.py`
  - `server/hive/db/scoped.py`
  - new Alembic migration(s) under `server/hive/db/migrations/versions/`
- Dashboard:
  - `web/src/app/extensions/extensions-client-page.tsx`
  - `web/src/app/extensions/[extensionId]/extension-detail-client-page.tsx`
  - `web/src/components/project-extension-entitlement-section.tsx`
  - `web/src/lib/i18n/dashboard-module-catalogs.ts`
  - PM project settings extension surfaces and admin extension-governance
    surfaces that consume shared API contracts
- Shared contracts:
  - `packages/shared/api_types.py`
  - `packages/shared/api_types.ts`
- Docs/protocol:
  - `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `docs/release-acceptance-test-plan.md`
- Tests:
  - `server/tests/test_gateway/test_api_extensions.py`
  - `server/tests/test_gateway/test_api_projects.py`
  - `server/tests/test_e2e/test_api_smoke.py`
  - `web/src/components/project-extension-entitlement-section.test.tsx`
  - `web/src/lib/extensions-hub.test.ts`
  - `web/src/lib/e2e-mocks.ts`
  - `web/e2e/extensions.spec.ts`
  - `web/e2e/project-extension-operations.spec.ts`
  - `web/e2e/project-skill-governance.spec.ts`
- External dependencies / environment:
  - none required for source and tested proof
  - any multi-user deployment proof remains `blocked_by_environment` until real
    operator evidence exists

## 4. Scope Breakdown By Epic

### Epic: Instance-Scoped Extension Governance Lockdown

- Type:
  - bug + enabler
- Current status: `open`
- Why it exists:
  - platform lifecycle authority is supposed to be admin-owned, but the current
    API still exposes it to any logged-in PM.
- In scope:
  - require admin role for instance-scoped extension catalog management,
    installed-extension inspection, marketplace source inspection/sync, and
    lifecycle writes
  - make the Extension Hub page role-aware so PM does not keep a broken or
    misleading instance-management UI
  - preserve PM project extension usage through the usable-extension endpoint
    instead of broad hub rights
- Out of scope:
  - removing the admin extension hub
  - changing runtime assignment behavior for already-assigned project extensions
- Dependencies:
  - current auth session role resolution
  - extension audit logging already in place
- Risks:
  - PM-facing pages may still call admin-only endpoints and fail noisily until
    the dashboard is updated in the same slice
  - over-hardening only write routes while leaving instance-global reads
    available would keep the governance model inconsistent
- Proof level required: `tested`
- Current truth / evidence already available:
  - `extensions.py` already has `_require_admin_user()` helpers and already uses
    them for PM entitlement plus project/agent access routes
  - project `/authorized` already returns enough installed-state context for PM
    extension operations
- Missing proof still required:
  - instance-level routes are consistently admin-only
  - PM dashboard no longer depends on admin-only hub endpoints

#### Stories

##### Story: Admin exclusively controls instance extension lifecycle

- As a admin:
  - I want:
    - only admins to install, enable, disable, remove, inspect, and sync
      platform extensions and marketplace sources
  - So that:
    - platform extension governance matches the intended trust boundary
- Acceptance criteria:
  - these routes require admin and return a clear auth failure for PM:
    - `GET /api/extensions/catalog` when used in full platform-management mode
    - `GET /api/extensions/installed`
    - `GET /api/extensions/sources`
    - `POST /api/extensions/sources/{source_id}/sync`
    - `POST /api/extensions/install`
    - `POST /api/extensions/{extension_id}/enable`
    - `DELETE /api/extensions/{extension_id}`
  - admin audit events remain intact for successful lifecycle actions
  - PM users still retain project/agent-scoped read/use flows through usable
    extension APIs
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Make the extension hub API explicitly scope-aware

- Purpose:
  - avoid repeating the current ambiguity where one endpoint mixes admin
    platform management and PM discovery use cases
- Why needed:
  - role-based restrictions alone are not enough if the client still cannot ask
    for the correct scope explicitly
- Done when:
  - admin platform-management routes are separate from PM-visible discovery
    routes in contract and UI usage
  - endpoint naming or query semantics make scope obvious
- Likely files/surfaces:
  - `packages/shared/api_types.*`
  - `server/hive/gateway/api/extensions.py`
  - `web/src/lib/api.ts`
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Bugs

##### Bug: PM can call instance-level extension lifecycle routes

- Expected:
  - PM should not install, enable, remove, or sync instance-level extensions or
    marketplace sources
- Actual:
  - those routes currently only require a logged-in session
- Repro / trigger:
  - authenticate as PM and call the instance-level extension hub write routes
    directly or through the current hub UI
- Likely root cause:
  - missing `_require_admin_user()` enforcement on platform routes
- Fix direction:
  - add backend role enforcement and update PM UI not to call those routes
- Regression test needed:
  - yes
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Restrict platform routes to admin-only access

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/gateway/api/extensions.py`
  - `server/tests/test_gateway/test_api_extensions.py`
  - `server/tests/test_e2e/test_api_smoke.py`
- Depends on:
  - none
- Done when:
  - PM gets auth failure on all instance-level read/write routes and admin tests
    still pass
- Validation owner / lane:
  - backend

##### Task: Remove PM dependence on admin hub data sources

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - `web/src/app/extensions/extensions-client-page.tsx`
  - `web/src/app/extensions/[extensionId]/extension-detail-client-page.tsx`
  - `web/src/lib/api.ts`
  - `web/e2e/extensions.spec.ts`
- Depends on:
  - scope-aware endpoint decisions
- Done when:
  - PM hub experience only uses PM-visible discovery data and no longer calls
    admin-only install/source endpoints
- Validation owner / lane:
  - frontend + e2e

### Epic: PM-Visible Extension Directory And Entitlement Layering

- Type:
  - story + enabler
- Current status: `open`
- Why it exists:
  - OpenHive currently distinguishes PM entitlement plus project/agent access from assignment, but
    not platform listing/visibility from PM discovery.
- In scope:
  - introduce platform extension visibility states such as
    `hidden` / `internal` / `published`
  - optionally introduce PM-specific entitlement records for internal entries
  - add one PM-visible catalog endpoint that evaluates platform visibility and,
    when applicable, PM entitlement
  - keep project `/authorized` as the usable-extension catalog and ensure it
    returns only extensions that are platform-visible, PM-entitled, and
    reachable through the PM's project/agent access
  - let admin manage visibility separately from PM user entitlements
- Out of scope:
  - treating PM entitlements as sufficient without project/agent access
  - building full marketplace application workflows for "request access"
- Dependencies:
  - shared contract changes
  - likely new governance persistence in the DB
- Risks:
  - visibility defaults that are too broad would preserve the current leak
  - visibility defaults that are too narrow can break PM discovery if admin
    tooling does not ship in the same slice
  - inconsistent filtering between global visible catalog and project
    authorized catalog would recreate confusion under a new name
- Proof level required: `tested`
- Current truth / evidence already available:
  - PM entitlement rows already exist and carry PM rights
  - `/projects/{project_id}/authorized` already combines catalog metadata,
    installed-state metadata, and entitlement state
- Missing proof still required:
  - one durable platform visibility contract exists
  - PM-visible and project-usable catalog layers are distinct and enforced

#### Stories

##### Story: Admin controls extension listing visibility independently from PM use

- As a admin:
  - I want:
    - to decide whether an extension is hidden, internal, or broadly published
      before any PM-level entitlement decision
  - So that:
    - platform discovery and project usage are not conflated
- Acceptance criteria:
  - platform governance state can express at least:
    - `hidden`: admin-only visibility
    - `internal`: visible only to explicitly entitled PMs or equivalent future
      operator scope
    - `published`: visible to all logged-in PMs, subject to PM entitlement and
      project/agent access for actual use
  - admin can read and update that governance state through typed API
  - current catalog entries get a conservative migration/backfill strategy that
    does not silently grant broader PM visibility than intended
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: PM can browse a truthful platform-visible extension directory

- As a PM:
  - I want:
    - one hub view that shows only extensions visible to me at the platform
      layer
  - So that:
    - I can discover what exists without confusing that with what my current
      PM is entitled to use in that project or agent context
- Acceptance criteria:
  - PM-visible discovery uses a dedicated role-aware endpoint or explicit scope
    on the catalog contract instead of the admin management list
  - the PM-visible catalog never returns hidden entries
  - internal entries appear only when the current PM is entitled to them
  - PM-visible catalog items clearly distinguish "visible" from "entitled for
    this PM"
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: PM sees only PM-entitled extensions in project operations

- As a PM:
  - I want:
    - project settings to show only extensions that are visible to me, entitled
      to me, and applicable to the project or target agent I manage
  - So that:
    - assignment, version pinning, and local-copy edits operate on one truthful
      project-usable list
- Acceptance criteria:
  - `/api/extensions/projects/{project_id}/authorized` filters by platform
    visibility, PM entitlement, and project/agent access for non-admin users
  - the PM empty state distinguishes:
    - no platform-visible extensions
    - visible but not entitled for this PM
    - entitled but not installed/enabled
  - admin retains a separate PM entitlement management view that can grant or
    revoke a PM's rights without granting directly to a project or agent
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Add platform extension governance and entitlement persistence

- Purpose:
  - provide one durable backend source of truth for platform visibility and
    PM-specific internal visibility
- Why needed:
  - catalog manifests alone do not capture operator-managed visibility or
    per-PM entitlement
- Done when:
  - DB or equivalent durable storage exists for platform visibility state
  - PM entitlement records can be stored without granting directly to a project
    or agent
  - shared contracts expose the governance fields cleanly
- Likely files/surfaces:
  - `server/hive/db/models.py`
  - `server/hive/db/migrations/versions/*`
  - `server/hive/gateway/api/extensions.py`
  - `packages/shared/api_types.*`
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Bugs

##### Bug: Global catalog visibility and PM entitlement plus project/agent access are still mixed together

- Expected:
  - PM should be able to distinguish what is globally visible from what is
    usable inside the current project
- Actual:
  - current global catalog is a broad authenticated view, while PM usability
    filtering only happens inside the project usable-extension endpoint
- Repro / trigger:
  - log in as PM, open the extension hub, and compare it with the project usable
    extension list
- Likely root cause:
  - no platform visibility layer or PM-visible catalog contract exists yet
- Fix direction:
  - add explicit visibility/entitlement governance plus distinct PM-visible and
    project usable-extension endpoints
- Regression test needed:
  - yes
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Define platform visibility and entitlement API types

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - `packages/shared/api_types.py`
  - `packages/shared/api_types.ts`
  - OpenAPI/generated route consumers
- Depends on:
  - visibility-state field decisions
- Done when:
  - backend and frontend share typed models for platform visibility,
    entitlement, and PM-visible catalog responses
- Validation owner / lane:
  - shared contract + backend + frontend

##### Task: Add admin governance endpoints and PM-visible discovery endpoint

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/gateway/api/extensions.py`
  - persistence/service helpers for platform governance state
  - `server/tests/test_gateway/test_api_extensions.py`
- Depends on:
  - governance persistence enabler
- Done when:
  - admin can manage visibility and PM can read only the entitled visible
    catalog
- Validation owner / lane:
  - backend

##### Task: Make PM entitlement management explicitly admin-scoped and visibility-aware

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - `web/src/components/project-extension-entitlement-section.tsx`
  - `web/src/components/project-extension-entitlement-section.test.tsx`
  - `server/hive/gateway/api/extensions.py`
- Depends on:
  - admin governance endpoint availability
- Done when:
  - admin PM entitlement UI can grant or revoke PM rights while PM project
    operations only see the filtered usable list
- Validation owner / lane:
  - backend + frontend

### Epic: Legacy Raw Skill Compatibility Retirement From PM Flows

- Type:
  - bug + enabler
- Current status: `open`
- Why it exists:
  - even after extension-first work, PM-facing semantics still leak through raw
    skill-policy config, raw skill catalog routes, and request-driven actor-role
    computation.
- In scope:
  - stop trusting client-supplied `actor_role` in public projects APIs
  - remove PM access to raw skill catalog and skill-policy semantics
  - keep old skill-policy routes only as explicit admin/system compatibility
    lanes if still required by runtime internals
  - stop seeding new projects with PM-facing default semantics that imply raw
    skill grants are the canonical product model
- Out of scope:
  - rewriting every runtime internal that still references installed skills in
    one slice
  - deleting admin/system compatibility paths before replacements are proven
- Dependencies:
  - extension-first PM surfaces already exist and must stay functional
- Risks:
  - changing config seeding too aggressively could break older tests or runtime
    assumptions
  - leaving public PM access to compatibility routes would preserve confusing
    semantics even if the main UI migrates
- Proof level required: `tested`
- Current truth / evidence already available:
  - PM direct skill install/upgrade/remove compatibility flows are already
    blocked
  - PM extension assignment/version/local-copy operations already check PM
    entitlement rights
- Missing proof still required:
  - PM can no longer widen raw-skill visibility via client parameters
  - PM-facing project settings no longer expose raw skill policy or skill
    catalog as the normal workflow

#### Stories

##### Story: PM cannot influence policy resolution by supplying actor role

- As a PM:
  - I want:
    - the API to enforce my real session role instead of trusting request role
      parameters
  - So that:
    - visibility and policy decisions stay server-truthful and cannot be widened
      by client input
- Acceptance criteria:
  - public project APIs derive actor role from `current_user` or internal
    server context, never from PM-controlled query/body parameters
  - a PM sending `actor_role=admin` or equivalent input cannot broaden the
    resulting catalog, policy, or compatibility behavior
  - admin/system flows still work through server-derived or explicitly internal
    code paths
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: PM project settings no longer expose raw skill-policy semantics

- As a PM:
  - I want:
    - extension-first project settings without raw `install_grants` policy
      vocabulary
  - So that:
    - the product surface matches the intended PM mental model
- Acceptance criteria:
  - PM-facing routes and UI stop using `/api/projects/{project_id}/skills/catalog`
    as the main install source
  - PM-facing routes and UI stop surfacing `skill_policy.install_grants` as the
    normal permission model
  - if raw skill-policy routes remain, they are clearly admin-only advanced
    compatibility surfaces and not linked from PM workflows
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: New projects no longer encode PM raw skill grants as product truth

- As a maintainer:
  - I want:
    - new project defaults to reflect extension-first governance instead of
      hardcoding PM-facing empty raw skill grants
  - So that:
    - future sessions do not keep rebuilding the old mental model from default
      config files
- Acceptance criteria:
  - new project setup either stops writing PM grant matrices entirely or writes
    clearly compatibility-only internal defaults that are not exposed as PM
    product truth
  - docs explain any compatibility-only remnants precisely
  - tests are updated to assert the new canonical truth
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Separate compatibility-only skill policy from PM product contracts

- Purpose:
  - preserve runtime compatibility without letting old config shapes define PM
    UX or public API semantics
- Why needed:
  - some internals still consume skill-policy concepts, but PM product flows
    should not depend on them
- Done when:
  - skill-policy compatibility paths are clearly labeled admin/system-only
  - PM product routes and docs use extension-first terminology exclusively
- Likely files/surfaces:
  - `server/hive/gateway/api/projects.py`
  - `server/hive/gateway/project_service.py`
  - `packages/shared/api_types.*`
  - `docs/EXTENSIONS.md`
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Bugs

##### Bug: Project skill catalog trusts request `actor_role`

- Expected:
  - server policy evaluation should use the authenticated user's real role
- Actual:
  - the route still accepts `actor_role` as a public parameter and feeds it into
    raw skill-policy computation
- Repro / trigger:
  - call `GET /api/projects/{project_id}/skills/catalog?actor_role=admin` as PM
- Likely root cause:
  - compatibility route exposes internal policy inputs directly on the public
    API surface
- Fix direction:
  - derive role server-side and either reject PM use entirely or reduce the
    route to admin/system compatibility only
- Regression test needed:
  - yes
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Remove or harden public actor-role inputs on project skill APIs

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/gateway/api/projects.py`
  - `server/tests/test_gateway/test_api_projects.py`
  - `packages/shared/api_types.*`
- Depends on:
  - none
- Done when:
  - client-controlled actor-role widening is impossible on public routes
- Validation owner / lane:
  - backend

##### Task: Hide legacy skill-policy semantics from PM dashboard flows

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - `web/src/lib/api.ts`
  - PM project settings components and tests
  - `web/e2e/project-skill-governance.spec.ts`
- Depends on:
  - extension-first PM surfaces staying complete enough to replace the old path
- Done when:
  - PM cannot reach raw skill-policy flows from normal project operations
- Validation owner / lane:
  - frontend + e2e

##### Task: Rework project default config seeding and compatibility docs

- Owner type needed: backend + docs
- Files/surfaces likely affected:
  - `server/hive/gateway/project_service.py`
  - project setup tests and acceptance fixtures
  - `docs/EXTENSIONS.md`
- Depends on:
  - compatibility policy decisions
- Done when:
  - new-project defaults stop teaching the wrong PM governance model and tests
    reflect the new truth
- Validation owner / lane:
  - backend + docs

### Epic: Validation, Docs, And Migration Hardening

- Type:
  - enabler
- Current status: `open`
- Why it exists:
  - the permission-model change spans auth boundaries, dashboard behavior,
    shared contracts, and existing issue drafts.
- In scope:
  - backend regression tests for admin-only enforcement, visibility filtering,
    entitlement filtering, and actor-role hardening
  - dashboard regression tests for PM/admin surface separation
  - docs updates that make the layered extension governance model canonical and clearly label any
    remaining compatibility lanes
- Out of scope:
  - live multi-user deployment proof without real environment access
- Dependencies:
  - at least one working backend + UI implementation slice in each prior epic
- Risks:
  - source changes landing without updated docs would cause future Codex
    sessions to reopen the same conceptual confusion
  - tests that cover only happy paths would miss privilege-boundary regressions
- Proof level required: `tested`
- Current truth / evidence already available:
  - there is already good backend coverage for extension authorization and some
    PM assignment rights
  - there is already PM-focused project-extension e2e coverage
- Missing proof still required:
  - end-to-end regression for admin visibility -> PM entitlement plus project/agent access -> PM
    project operation under the new layering model

#### Enablers

##### Enabler: Make the layered extension governance model explicit in repo docs

- Purpose:
  - stop future contributors from collapsing platform listing, PM visibility,
    and project usage into one concept again
- Why needed:
  - the repo now has partial extension-first implementation but still mixed
    terminology around skill grants and hub visibility
- Done when:
  - `docs/EXTENSIONS.md` and related issue drafts describe:
    - platform governance
    - PM visibility/entitlement
    - PM entitlement plus project/agent access
    - runtime assignment/materialization
  - compatibility-only skill policy is clearly labeled as such
- Likely files/surfaces:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`
- Proof level required:
  - `source_only`
- Status:
  - `open`

#### Tasks

##### Task: Add backend regression coverage for all three permission boundaries

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/tests/test_gateway/test_api_extensions.py`
  - `server/tests/test_gateway/test_api_projects.py`
  - `server/tests/test_e2e/test_api_smoke.py`
- Depends on:
  - backend enforcement work from earlier epics
- Done when:
  - tests cover admin-only hub routes, PM-visible catalog filtering,
    PM entitlement and project/agent access filtering, and actor-role spoof denial
- Validation owner / lane:
  - backend

##### Task: Add dashboard regression coverage for PM/admin surface separation

- Owner type needed: frontend
- Files/surfaces likely affected:
  - `web/src/lib/extensions-hub.test.ts`
  - `web/src/components/project-extension-entitlement-section.test.tsx`
  - `web/e2e/extensions.spec.ts`
  - `web/e2e/project-extension-operations.spec.ts`
  - `web/e2e/project-skill-governance.spec.ts`
- Depends on:
  - UI/API contract stabilization
- Done when:
  - PM hub, PM project operations, and admin governance views each prove the
    correct surface and deny paths
- Validation owner / lane:
  - frontend + e2e

## 5. Stories / Enablers / Bugs / Spikes

### Stories

- Story A:
  - admin alone governs instance-level extension lifecycle and source state
- Story B:
  - PM sees one truthful platform-visible directory separate from project use
- Story C:
  - PM project operations consume only the PM-entitled project usable extension
    list
- Story D:
  - PM can no longer influence raw-skill policy via request inputs or legacy UI

### Enablers

- Enabler A:
  - platform visibility and entitlement persistence
- Enabler B:
  - scope-aware extension API contracts
- Enabler C:
  - compatibility-only skill policy isolation
- Enabler D:
  - docs and regression coverage that preserve the layered extension governance model

### Bugs

- Bug A:
  - PM can call instance-level extension management routes
- Bug B:
  - PM global visibility and PM entitlement plus project/agent access are not split cleanly
- Bug C:
  - project skill catalog trusts client-supplied `actor_role`

### Spikes

- none required before implementation

## 6. Validation Plan

### Unit / Contract

- Verify:
  - shared API types for platform visibility, PM entitlement, and scope-aware
    catalog responses serialize correctly
  - public project APIs no longer accept or trust PM-controlled actor-role
    widening
- Minimum pass condition:
  - focused backend/shared tests pass and generated consumer types remain
    aligned
- Required for done: yes

### Integration

- Verify:
  - admin-only platform-route enforcement
  - PM-visible catalog filtering by visibility and entitlement
  - PM project usable filtering by PM entitlement, project/agent access, and
    platform visibility
  - legacy PM skill-policy access is denied or hidden
- Minimum pass condition:
  - targeted gateway API tests cover happy paths and deny paths for admin and PM
- Required for done: yes

### E2E / Operator Workflow

- Verify:
  - admin manages platform visibility and PM entitlements
  - PM hub shows only visible entries
  - PM project settings show only PM-entitled usable entries and no raw
    skill-policy install lane
- Minimum pass condition:
  - Playwright coverage exists for one admin path, one PM discovery path, and
    one PM project-operations path
- Required for done: yes

### Smoke / Deployment / Live Proof

- Verify:
  - no live proof is required to land the first truthful hardening slice
- Minimum pass condition:
  - deterministic backend and frontend validation passes without overclaiming
    multi-user deployment proof
- Required for done: no
- Environment-gated items:
  - any proof that different real PM accounts see distinct entitlement-filtered
    catalogs in a deployed environment remains `blocked_by_environment` unless
    saved evidence exists

Suggested validation commands:

- `cd server && ./.venv/bin/python -m pytest tests/test_gateway/test_api_extensions.py -q`
- `cd server && ./.venv/bin/python -m pytest tests/test_gateway/test_api_projects.py -q`
- `cd server && ./.venv/bin/python -m pytest tests/test_e2e/test_api_smoke.py -q`
- `cd server && uv run ruff check hive/ tests/`
- `cd web && npm run test`
- `cd web && npm run test:e2e`

## 7. Definition Of Done

- Source done means:
  - platform governance, PM visibility, PM entitlement, project/agent access,
    runtime assignment, and compatibility boundaries are represented in source,
    shared contracts, and docs
- Tested done means:
  - backend and frontend regression coverage proves role boundaries, visibility
    filtering, and PM removal from raw skill-policy flows
- Live proven means:
  - not required for the first slice; only claim this with saved multi-user
    environment evidence
- Still blocked if:
  - PM UI still calls admin-only hub endpoints
  - project usable-extension responses are not filtered by visibility and PM
    entitlement for non-admin users
  - public project skill routes still trust client `actor_role`

## 8. Recommended Delivery Order

1. Lock down instance-level backend routes and add deny-path regression tests.
2. Introduce scope-aware catalog contracts plus platform visibility/entitlement
   persistence.
3. Move PM hub and PM project settings onto the new scoped contracts.
4. Retire PM-facing raw skill-policy semantics and harden actor-role handling.
5. Update docs and close the regression matrix.

Parallel-safe items:

- shared type drafting and docs drafting after the backend scope model is clear
- PM UI test updates after endpoint names and payloads are stable

Must stay serial:

- do not ship PM UI changes before the backend scope model exists
- do not claim raw skill-policy retirement before actor-role hardening lands

Do not start until:

- the team chooses the durable platform visibility storage shape
- the team decides whether PM-visible discovery is a new endpoint or an
  explicit scoped mode on the catalog contract

Protocol / backlog updates required after each completed phase:

- `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`
- `.artifacts/codex-run-state.md` when this work is executed as a resumable lane
- `.artifacts/codex-verification-log.md` when this work is executed as a
  resumable lane
- `.artifacts/codex-backlog-reconciliation.md` when this work is executed as a
  resumable lane

## 9. Ticketization

- Initiative: Extension-first project operations hardening
  - Epic: Instance-scoped extension governance lockdown
    - Bug: PM can call instance-level extension lifecycle routes
      - Task: Restrict platform routes to admin-only access
      - Task: Remove PM dependence on admin hub data sources
  - Epic: PM-visible extension directory and entitlement layering
    - Story: Admin controls extension listing visibility independently from
      project use
      - Task: Define platform visibility and entitlement API types
      - Task: Add admin governance endpoints and PM-visible discovery endpoint
      - Task: Make PM entitlement plus project/agent access management explicitly admin-scoped and
        visibility-aware
  - Epic: Legacy raw skill compatibility retirement from PM flows
    - Bug: Project skill catalog trusts request `actor_role`
      - Task: Remove or harden public actor-role inputs on project skill APIs
      - Task: Hide legacy skill-policy semantics from PM dashboard flows
      - Task: Rework project default config seeding and compatibility docs
  - Epic: Validation, docs, and migration hardening
    - Task: Add backend regression coverage for all three permission boundaries
    - Task: Add dashboard regression coverage for PM/admin surface separation

## 10. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - admin platform governance, PM visibility, PM entitlement, project/agent
    access, and runtime assignment are separate boundaries and must stay
    separate in both API shape and tests
- Secret handling:
  - none of these changes should expose provider or marketplace secrets; gateway
    remains the only long-running secret holder
- Workspace / filesystem boundaries:
  - any new governance persistence must remain normal application state, not
    checked-in runtime workspace data
- Provider or network assumptions:
  - no network-dependent proof is required for this hardening slice
- Places people may overclaim completion:
  - saying "PM is extension-first now" before the raw skill-policy routes are
    hidden from PM
  - saying "admin-only hub" while leaving `/installed` or `/sources` open to PM
  - saying "visibility layer exists" while `/authorized` still ignores
    visibility or PM entitlement
- Docs that must change if behavior changes:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`
