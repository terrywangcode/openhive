# Extension Governance Boundary Hardening Implementation Checklist

Use this checklist with:

- `docs/issue-drafts/extension-governance-boundary-hardening-implementation-spec.md`
- `docs/issue-drafts/extension-first-project-authorization-and-local-customization.md`

This checklist is implementation-facing. It turns the April 28, 2026 review
findings into concrete execution phases without expanding product truth on its
own.

## Current truth to preserve

- Project-scoped extension authorization already exists and should remain the
  main usage boundary.
- PM assignment, version update, and local-copy flows already check project
  authorization rights.
- PM direct skill install/upgrade/remove compatibility paths are already
  blocked.
- Installed skills remain the runtime materialization layer even though PM
  product semantics are moving extension-first.

## Exit target for this checklist

- Admin alone controls instance-scoped extension hub lifecycle and source state.
- PM-visible extension discovery is separate from project-authorized usage.
- PM project settings no longer depend on raw skill catalogs or trusted
  client-supplied `actor_role`.
- Legacy skill-policy semantics, if still present, are clearly admin/system-only
  compatibility lanes.

## Phase 1 - Lock down instance-level extension management

- [ ] Require admin for:
  - `GET /api/extensions/catalog` in platform-management mode
  - `GET /api/extensions/installed`
  - `GET /api/extensions/sources`
  - `POST /api/extensions/sources/{source_id}/sync`
  - `POST /api/extensions/install`
  - `POST /api/extensions/{extension_id}/enable`
  - `DELETE /api/extensions/{extension_id}`
- [ ] Add deny-path tests for PM callers in
  `server/tests/test_gateway/test_api_extensions.py`.
- [ ] Update API smoke coverage so admin-only expectations are explicit.
- [ ] Ensure PM project operations still work through
  `/api/extensions/projects/{project_id}/authorized`.

Phase gate:

- [ ] A PM cannot mutate or inspect instance-global extension state through the
  platform hub routes.

## Phase 2 - Introduce platform visibility and PM entitlement layering

- [ ] Choose the durable storage shape for platform extension governance.
- [ ] Add typed visibility states such as:
  - `hidden`
  - `internal`
  - `published`
- [ ] Define whether PM-specific visibility is modeled as explicit entitlement
  rows or an equivalent narrow contract.
- [ ] Add shared API types for:
  - platform extension governance records
  - optional PM entitlements
  - PM-visible discovery responses
- [ ] Add admin endpoints to list and update platform visibility state.
- [ ] Add one PM-visible discovery endpoint or explicit catalog scope.
- [ ] Filter project `/authorized` responses by both project authorization and
  platform visibility for non-admin callers.

Phase gate:

- [ ] The backend can distinguish:
  - platform-manageable catalog
  - PM-visible directory
  - project-authorized usable list

## Phase 3 - Move dashboard surfaces onto the scoped contracts

- [ ] Update the admin extension hub to use admin-only management endpoints.
- [ ] Remove PM install/source/enable/remove actions from PM-facing hub flows.
- [ ] Show PM a visibility-aware extension directory instead of the admin hub
  management surface.
- [ ] Keep project authorization editing as an admin view that can authorize
  hidden/internal entries.
- [ ] Ensure PM project operations consume only the filtered authorized list.
- [ ] Add or update UI copy for these states:
  - visible but not authorized for this project
  - authorized but not installed/enabled
  - no platform-visible extensions available

Phase gate:

- [ ] PM cannot reach or infer admin-only platform controls from the dashboard.

## Phase 4 - Retire PM dependence on raw skill-policy semantics

- [ ] Remove or ignore public `actor_role` inputs on project skill APIs.
- [ ] Add a regression test that a PM sending `actor_role=admin` gains nothing.
- [ ] Stop using `/api/projects/{project_id}/skills/catalog` as a PM install
  source.
- [ ] Make any remaining raw skill-policy route explicitly admin-only or
  internal-only.
- [ ] Rework new-project config seeding so it no longer teaches PM empty raw
  skill grants as the canonical product model.
- [ ] Update compatibility docs to explain any remaining internal use of
  `skill_policy.install_grants`.

Phase gate:

- [ ] PM-visible product semantics are extension-first even if some compatibility
  config still exists behind admin/system-only paths.

## Phase 5 - Regression coverage and docs

- [ ] Extend backend tests for:
  - admin-only platform route enforcement
  - PM-visible catalog filtering
  - project-authorized filtering with visibility gates
  - actor-role spoof denial
- [ ] Extend frontend/unit tests for:
  - PM/admin extension hub surface separation
  - project authorization management behavior
  - PM empty and deny states
- [ ] Extend Playwright coverage for:
  - admin platform-governance path
  - PM discovery path
  - PM project extension operations path
  - removal of PM raw skill-governance dependence
- [ ] Update docs to make the three-layer model canonical.
- [ ] Cross-link the new implementation SPEC set from the broader extension-first
  draft.

Minimum validation commands for this phase:

- [ ] `cd server && ./.venv/bin/python -m pytest tests/test_gateway/test_api_extensions.py -q`
- [ ] `cd server && ./.venv/bin/python -m pytest tests/test_gateway/test_api_projects.py -q`
- [ ] `cd server && ./.venv/bin/python -m pytest tests/test_e2e/test_api_smoke.py -q`
- [ ] `cd server && uv run ruff check hive/ tests/`
- [ ] `cd web && npm run test`
- [ ] `cd web && npm run test:e2e`

Phase gate:

- [ ] The three-layer permission model is enforced in backend, reflected in UI,
  and explained in docs without raw-skill ambiguity.

## Do not do

- [ ] Do not replace project authorization with PM-global entitlement only.
- [ ] Do not keep PM on admin-only hub data sources and call that separation.
- [ ] Do not trust request `actor_role` anywhere on a public PM path.
- [ ] Do not claim PM extension-first completion while raw PM skill-policy paths
  remain visible.
- [ ] Do not broaden platform visibility defaults without an explicit migration
  decision.

## Done checklist

- [ ] Source complete
- [ ] Shared API contracts updated
- [ ] DB migration/backfill strategy implemented if needed
- [ ] Backend role-boundary tests green
- [ ] Frontend/unit tests green
- [ ] Playwright coverage green
- [ ] Docs updated and cross-linked
- [ ] Proof level remains `tested` unless real multi-user evidence is saved
