# Extension Governance Boundary Hardening Implementation Checklist

> April 28, 2026 correction: remaining work follows PM user-level extension
> entitlement. Project-scoped admin authorization checklist items are superseded
> by PM entitlement, project/agent access checks, and runtime assignment.

Use this checklist with:

- `docs/issue-drafts/extension-governance-boundary-hardening-implementation-spec.md`
- `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`

This checklist is implementation-facing. It turns the April 28, 2026 review
findings into concrete execution phases without expanding product truth on its
own.

## Current truth to preserve

- Project-scoped admin extension authorization is retired as the product boundary.
- PM assignment, version update, and local-copy flows check PM user entitlement
  rights plus project/agent access.
- PM direct skill install/upgrade/remove compatibility paths are already
  blocked.
- Installed skills remain the runtime materialization layer even though PM
  product semantics are moving extension-first.

## Exit target for this checklist

- Admin alone controls instance-scoped extension hub lifecycle and source state.
- PM-visible extension discovery is separate from PM-entitled usage.
- PM project settings no longer depend on raw skill catalogs or trusted
  client-supplied `actor_role`.
- Legacy skill-policy semantics, if still present, are clearly admin/system-only
  compatibility lanes.

## Phase 1 - Lock down instance-level extension management

- [x] Require admin for:
  - `GET /api/extensions/catalog` in platform-management mode
  - `GET /api/extensions/installed`
  - `GET /api/extensions/sources`
  - `POST /api/extensions/sources/{source_id}/sync`
  - `POST /api/extensions/install`
  - `POST /api/extensions/{extension_id}/enable`
  - `DELETE /api/extensions/{extension_id}`
- [x] Add deny-path tests for PM callers in
  `server/tests/test_gateway/test_api_extensions.py`.
- [x] Update API smoke coverage so admin-only expectations are explicit.
- [x] Ensure PM project operations still work through
  `/api/extensions/projects/{project_id}/authorized`.

Phase gate:

- [x] A PM cannot mutate or inspect instance-global extension state through the
  platform hub routes.

## Phase 2 - Introduce platform visibility and PM entitlement layering

- [x] Choose the durable storage shape for platform extension governance.
- [x] Add typed visibility states such as:
  - `hidden`
  - `internal`
  - `published`
- [x] Model PM usage permission as explicit user-level entitlement rows with
  per-extension rights.
- [x] Add shared API types for:
  - platform extension governance records
  - optional PM entitlements
  - PM-visible discovery responses
- [x] Add admin endpoints to list and update platform visibility state.
- [x] Add one PM-visible discovery endpoint or explicit catalog scope.
- [x] Filter project `/authorized` responses by PM entitlement, project/agent
  access, and platform visibility for non-admin callers.

Phase gate:

- [x] The backend can distinguish:
  - platform-manageable catalog
  - PM-visible directory
  - PM-entitled project/agent usable list

## Phase 3 - Move dashboard surfaces onto the scoped contracts

- [x] Update the admin extension hub to use admin-only management endpoints.
- [x] Remove PM install/source/enable/remove actions from PM-facing hub flows.
- [x] Show PM a visibility-aware extension directory instead of the admin hub
  management surface.
- [x] Keep PM entitlement editing as an admin view that grants or revokes a PM's
  rights for an extension without granting directly to a project or agent.
- [x] Ensure PM project operations consume only the filtered project usable list.
- [x] Add or update UI copy for these states:
  - visible but not entitled for this PM
  - entitled but not installed/enabled
  - no platform-visible extensions available

Phase gate:

- [x] PM cannot reach or infer admin-only platform controls from the dashboard.

## Phase 4 - Retire PM dependence on raw skill-policy semantics

- [x] Remove or ignore public `actor_role` inputs on project skill APIs.
- [x] Add a regression test that a PM sending `actor_role=admin` gains nothing.
- [x] Stop using `/api/projects/{project_id}/skills/catalog` as a PM install
  source.
- [x] Make any remaining raw skill-policy route explicitly admin-only or
  internal-only.
- [x] Rework new-project config seeding so it no longer teaches PM empty raw
  skill grants as the canonical product model.
- [x] Update compatibility docs to explain any remaining internal use of
  `skill_policy.install_grants`.

Phase gate:

- [x] PM-visible product semantics are extension-first even if some compatibility
  config still exists behind admin/system-only paths.

## Phase 5 - Regression coverage and docs

- [x] Extend backend tests for:
  - admin-only platform route enforcement
  - PM-visible catalog filtering
  - PM entitlement and project/agent access filtering with visibility gates
  - actor-role spoof denial
- [x] Extend frontend/unit tests for:
  - PM/admin extension hub surface separation
  - PM entitlement plus project/agent access management behavior
  - PM empty and deny states
- [x] Extend Playwright coverage for:
  - admin platform-governance path
  - PM discovery path
  - PM project extension operations path
  - removal of PM raw skill-governance dependence
- [x] Update docs to make the layered extension governance model canonical.
- [x] Cross-link the new implementation SPEC set from the broader extension-first
  draft.

Minimum validation commands for this phase:

- [x] `cd server && ./.venv/bin/python -m pytest tests/test_gateway/test_api_extensions.py -q`
- [x] `cd server && ./.venv/bin/python -m pytest tests/test_gateway/test_api_projects.py -q`
- [x] `cd server && ./.venv/bin/python -m pytest tests/test_e2e/test_api_smoke.py -q`
- [x] `cd server && uv run ruff check hive/ tests/`
- [x] `cd web && npm run test`
- [ ] `cd web && npm run test:e2e`
  - Playwright note: blocked in the current macOS sandbox because Chromium cannot register `org.chromium.Chromium.MachPortRendezvousServer` (`Permission denied (1100)`).

Phase gate:

- [x] The layered extension governance model is enforced in backend, reflected in UI,
  and explained in docs without raw-skill ambiguity.

## Do not do

- [x] Do not treat PM-global entitlement as sufficient without project/agent
  access and runtime assignment checks.
- [x] Do not keep PM on admin-only hub data sources and call that separation.
- [x] Do not trust request `actor_role` anywhere on a public PM path.
- [x] Do not claim PM extension-first completion while raw PM skill-policy paths
  remain visible.
- [x] Do not broaden platform visibility defaults without an explicit migration
  decision.

## Done checklist

- [x] Source complete
- [x] Shared API contracts updated
- [x] DB migration/backfill strategy implemented if needed
- [x] Backend role-boundary tests green
- [x] Frontend/unit tests green
- [ ] Playwright coverage green
- [x] Docs updated and cross-linked
- [ ] Proof level remains `tested` unless real multi-user evidence is saved
  - Done proof note: source, backend, shared-contract, frontend unit/build, and repo quick validation are tested; browser E2E remains `blocked_by_environment`.
