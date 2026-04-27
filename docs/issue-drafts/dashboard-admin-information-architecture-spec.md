# Structural Spec: Dashboard Admin Information Architecture

## 1. Summary

- Problem:
  - the dashboard currently exposes one generic `Admin` sidebar entry that opens a single long page combining Queen monitoring, runtime maintenance, invite codes, user activation, platform AI settings, and provider management.
  - admins must already know that platform user management lives inside `Admin` instead of under a clearer `Users`, `Access`, or `Members` entry.
  - `Account` and `Admin` are technically separated today, but the information architecture does not make the distinction obvious: `Account` is self-service, while platform access management is buried mid-page inside `Admin`.
- Desired outcome:
  - the dashboard keeps `Account` as the current-user self-service surface at `/settings`, while the admin-only control plane becomes a discoverable management area with explicit task modules for `Users & Access`, `Platform Ops`, and `AI Governance`.
  - `/admin` becomes a lightweight overview or stable landing route instead of the only place where every platform control renders at once.
- Primary users/roles affected:
  - admins operating platform health, access, maintenance, and AI/provider settings.
  - PM users who need clearer role boundaries when they cannot access admin routes.
  - maintainers extending dashboard modules and validating shell/navigation behavior.
- Assumptions:
  - the first slice can preserve current backend endpoint ownership under `/api/admin/*`.
  - the authenticated shell stays unified; this is an IA and route decomposition change, not a shell redesign.
  - nested admin routes such as `/admin/access`, `/admin/platform`, and `/admin/ai` are preferred over tabs because the problem is discoverability and shareable navigation, not only visual organization.
  - existing deep links such as `/admin?queenRun=<id>` should remain supported through compatibility redirects or route-aware selection.
- Non-goals:
  - changing backend authorization semantics solely to support frontend route structure.
  - renaming or moving `/settings` away from current-user account management.
  - a broad dashboard-wide shell redesign outside the existing harness.
  - removing any current Admin capability.

## 2. Classification

- Goal:
  - make platform administration discoverable, task-oriented, and truthful to the distinction between self-service account settings and admin-managed platform access.
- Initiative:
  - dashboard operator UX hardening.
- Epics:
  - Epic A: discoverable admin module navigation.
  - Epic B: route-split Admin modules and lazy query loading.
  - Epic C: deep-link and rollout compatibility.
- Existing backlog / issue / protocol references:
  - companion spec: `docs/issue-drafts/dashboard-admin-access-lifecycle-spec.md`.
  - companion spec: `docs/issue-drafts/dashboard-risky-action-guardrails-spec.md`.
  - companion spec: `docs/issue-drafts/dashboard-project-operations-navigation-spec.md`.
  - relevant UI rules: `web/DASHBOARD_UI_HARNESS.md`.
  - relevant current implementation: `web/src/components/navbar.tsx`, `web/src/app/admin/admin-client-page.tsx`, `web/src/app/settings/page.tsx`.

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - no required backend contract change for the first slice.
  - optional follow-up if a lighter overview endpoint is later justified.
- Dashboard:
  - `web/src/components/navbar.tsx`
  - `web/src/components/ui/sidebar-nav.tsx`
  - `web/src/app/admin/page.tsx`
  - `web/src/app/admin/admin-client-page.tsx`
  - new route files under `web/src/app/admin/` such as `access/`, `platform/`, and `ai/`
  - possible shared module components under `web/src/app/admin/_components/`
  - dashboard i18n catalogs under `web/src/lib/i18n/`
- Shared contracts:
  - none required for the route split alone.
- Kubernetes/deploy:
  - none.
- Docs/protocol:
  - `web/DASHBOARD_UI_HARNESS.md` if Admin sub-navigation becomes a reusable shell rule.
  - `docs/project-layout.md` if the dashboard route map is described there later.
- Public surfaces:
  - none.
- External dependencies / environment:
  - none for source and fixture-backed proof.

## 4. Scope Breakdown By Epic

### Epic A: Discoverable admin module navigation

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - the current `Admin` entry is technically accurate but not task-discoverable. Admins must remember that user lifecycle work is hidden inside a generic catch-all route.
- In scope:
  - preserve `/settings` as the self-service `Account` surface.
  - introduce explicit admin-only navigation for:
    - `Users & Access`
    - `Platform Ops`
    - `AI Governance`
  - keep `/admin` as either:
    - a lightweight overview page that routes operators into those modules, or
    - a stable redirect target that lands in the recommended first admin module.
  - ensure the admin navigation model works on desktop, tablet, and stacked mobile shell states.
- Out of scope:
  - a dashboard-wide rename of every top-level navigation group.
  - adding new roles beyond `admin` and `pm`.
  - backend endpoint renames from `/api/admin/*` to a new namespace.
- Dependencies:
  - agreement that nested routes are the primary mechanism, not a single long page with tabs only.
- Risks:
  - overloading the sidebar with too many top-level entries if the admin modules are not grouped clearly.
  - confusing `Account` and `Users & Access` again if labels are not explicit in all locales.
- Proof level required: `tested`
- Current truth / evidence already available:
  - `web/src/components/navbar.tsx` exposes `Account` and a single admin-only `Admin` item.
  - `web/src/app/settings/page.tsx` is already current-user-only.
  - `web/src/app/admin/admin-client-page.tsx` already groups users, invite codes, Queen, runtime maintenance, AI settings, and provider management as separate sections on one page.
- Missing proof still required:
  - admins can reach platform user management directly without scanning the full Admin page.
  - the navigation model remains clear in both English and Chinese catalogs.

#### Stories

##### Story: Admin sees `Users & Access` as a first-class destination

- As an admin:
  - I want platform user lifecycle controls to live behind a direct, truthful admin navigation destination.
- So that:
  - I do not have to guess that user activation and invite flows are buried inside a generic `Admin` page.
- Acceptance criteria:
  - the authenticated shell exposes an admin-only route entry or route group entry labelled `Users & Access`.
  - the route is stable and shareable.
  - `/settings` remains the current-user `Account` surface and does not inherit platform user-management controls.
  - the route copy explains that it manages platform access, activation, and onboarding rather than personal preferences.
  - locale catalogs keep the distinction between `Account` and `Users & Access` explicit.
- Proof level required: `tested`
- Status: `open`

##### Story: Admin sees `Platform Ops` as a first-class destination

- As an admin:
  - I want Queen monitoring, runtime cleanup, and platform audit entry points grouped together.
- So that:
  - platform health work is not mixed with access or AI policy work.
- Acceptance criteria:
  - an admin-only route entry or route group entry labelled `Platform Ops` is available.
  - Queen monitor and orphaned runtime project controls live under that destination.
  - platform audit entry remains nearby and readable as part of platform operations.
  - task copy does not imply that access or AI settings belong in the same module.
- Proof level required: `tested`
- Status: `open`

##### Story: Admin sees `AI Governance` as a first-class destination

- As an admin:
  - I want platform AI profiles and provider controls grouped as one governance area.
- So that:
  - I can reason about profile policy and provider backing state without scanning unrelated platform modules.
- Acceptance criteria:
  - an admin-only route entry or route group entry labelled `AI Governance` is available.
  - platform AI settings and provider management remain reachable from the same module while staying visually separate.
  - provider secret posture remains status-first and write-only.
- Proof level required: `tested`
- Status: `open`

#### Enablers

##### Enabler: Sidebar and route-context navigation model for admin modules

- Purpose:
  - define how the shell exposes admin-only child modules without breaking the current grouped navigation system.
- Why needed:
  - the current shell expects first-class route entries, and a generic `Admin` item does not solve the discoverability gap.
- Done when:
  - the shell has a documented admin navigation structure that fits desktop and mobile states.
  - route context and active-item logic work for `/admin`, `/admin/access`, `/admin/platform`, and `/admin/ai`.
  - tests cover the nav labels and active state for admin users.
- Likely files/surfaces:
  - `web/src/components/navbar.tsx`
  - `web/src/components/ui/sidebar-nav.tsx`
  - navigation tests under `web/src/components/`
- Proof level required: `tested`
- Status: `open`

### Epic B: Route-split Admin modules and lazy query loading

- Type:
  - enabler epic.
- Current status: `open`
- Why it exists:
  - even if the shell labels improve, a single giant `Admin` page still fetches and renders unrelated modules together.
- In scope:
  - split the current Admin surface into route-focused modules under `/admin/*`.
  - extract shared admin sections into route-owned components.
  - enable queries only for the active admin module.
  - keep overview counts cheap and scoped if `/admin` remains an overview.
- Out of scope:
  - backend aggregation endpoints unless the route split proves the need.
  - changing admin permissions through client-only route logic.
- Dependencies:
  - Epic A navigation decision.
  - existing `adminApi` query surfaces remain reusable.
- Risks:
  - route split without query gating still creates a hidden all-at-once load cost.
  - copied logic across routes causes cache invalidation drift.
- Proof level required: `tested`
- Current truth / evidence already available:
  - the current Admin page already uses separate TanStack queries per concern.
  - `ConsoleSectionDirectory` proves the UI sections are already logically separable.
- Missing proof still required:
  - only the active admin route fires its heavy queries after auth resolves.

#### Stories

##### Story: Each admin route loads only its own control plane data

- As an admin:
  - I want each admin module to load only the data needed for that task.
- So that:
  - one provider-catalog failure does not make user management feel broken, and initial load stays focused.
- Acceptance criteria:
  - `/admin/access` does not fetch Queen or provider catalog data on initial render.
  - `/admin/platform` does not fetch user and invite data on initial render unless a small overview summary explicitly needs it.
  - `/admin/ai` does not fetch unrelated maintenance or access data on initial render.
  - local loading and error states are route-specific.
- Proof level required: `tested`
- Status: `open`

##### Story: Admin landing preserves orientation without recreating the long page problem

- As an admin:
  - I want `/admin` to orient me quickly without becoming another giant catch-all page.
- So that:
  - existing bookmarks remain useful while daily work still happens in the focused modules.
- Acceptance criteria:
  - `/admin` either shows a compact overview with clear entry cards or redirects to the default first module with a stable rationale.
  - the landing behavior is documented in tests and route-context logic.
  - the landing view does not eagerly render every current admin module in one page.
- Proof level required: `tested`
- Status: `open`

#### Enablers

##### Enabler: Extract current Admin sections into route-owned components

- Purpose:
  - make the current long page decomposable without duplicating business logic.
- Why needed:
  - each route needs a bounded write and test surface.
- Done when:
  - access, platform ops, and AI governance each have their own route module or dedicated child component tree.
  - shared helpers stay centralized where they support more than one route.
  - targeted tests can render one admin route without mocking unrelated route queries.
- Likely files/surfaces:
  - `web/src/app/admin/admin-client-page.tsx`
  - new files under `web/src/app/admin/`
  - `web/src/app/admin/admin-client-page.test.tsx`
- Proof level required: `tested`
- Status: `open`

##### Enabler: Query-gated admin module boundaries

- Purpose:
  - ensure route decomposition also improves load and fault isolation.
- Why needed:
  - a visual split alone would not close the operational gap.
- Done when:
  - query enablement follows the active route.
  - cache keys stay consistent across route transitions.
  - refresh semantics are local by default, with an explicit broader refresh only if intentionally kept.
- Likely files/surfaces:
  - admin route files under `web/src/app/admin/`
  - `web/src/lib/api.ts`
  - React Query tests for route-specific fetches.
- Proof level required: `tested`
- Status: `open`

### Epic C: Deep-link and rollout compatibility

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - IA improvements must not strand existing admin bookmarks, audit links, or route query patterns.
- In scope:
  - compatibility for `/admin?queenRun=<id>`.
  - compatibility plan for old hash-based links such as `#authorized-users` where reasonable.
  - return paths from audit into the correct admin module.
  - consistent active-route behavior after redirects or compatibility rewrites.
- Out of scope:
  - global browser history redesign.
  - preserving every old scroll position from the long page.
- Dependencies:
  - route split from Epic B.
- Risks:
  - breaking saved operator bookmarks.
  - silently dropping selected Queen run state during redirects.
- Proof level required: `tested`
- Current truth / evidence already available:
  - Queen monitor already reads `queenRun` from search params.
  - Admin includes platform audit links today.
- Missing proof still required:
  - legacy admin links still land operators in the correct new module.

#### Stories

##### Story: Queen run deep links land in `Platform Ops`

- As an admin:
  - I want a Queen run link to open in the monitoring context automatically.
- So that:
  - I can inspect the run without hunting for the correct module first.
- Acceptance criteria:
  - `/admin?queenRun=<id>` or its compatibility equivalent lands in the `Platform Ops` route context automatically.
  - the selected run detail still loads.
  - clearing the run selection does not unexpectedly leave the platform route.
- Proof level required: `tested`
- Status: `open`

##### Story: Legacy access-related bookmarks remain understandable during rollout

- As an operator:
  - I want old `/admin` and hash-based links to degrade safely during the route split.
- So that:
  - bookmarks and internal docs do not fail silently.
- Acceptance criteria:
  - if a legacy hash target maps cleanly to a new route, the app redirects there.
  - if an old hash cannot be preserved, the app lands in the closest relevant admin route with visible context.
  - tests cover at least one access bookmark and one Queen run bookmark migration.
- Proof level required: `tested`
- Status: `open`

## 5. Validation Plan

### Unit / Contract

- Verify:
  - admin navigation definitions and active-route helpers.
  - route-context labels for `/admin`, `/admin/access`, `/admin/platform`, and `/admin/ai`.
  - query enablement boundaries per route.
- Minimum pass condition:
  - targeted React and navigation tests pass.
- Required for done: yes.

### Integration

- Verify:
  - route transitions preserve cache correctness and do not trigger unrelated module fetches.
  - compatibility redirects preserve selected run state and safe return paths.
- Minimum pass condition:
  - admin route tests assert route-specific API calls and compatibility behavior.
- Required for done: yes.

### E2E / Operator Workflow

- Verify:
  - an admin can enter each new admin module from the shell.
  - an admin can perform at least one existing action in each module.
  - a Queen run deep link lands in the correct module.
- Minimum pass condition:
  - fixture-backed Playwright or equivalent E2E coverage for route entry, module isolation, and one compatibility path.
- Required for done: yes.

### Smoke / Deployment / Live Proof

- Verify:
  - optional live admin spot check across the new admin modules.
- Minimum pass condition:
  - source and fixture-backed tests are sufficient for merge; live proof is optional unless release hardening expands admin-route coverage.
- Required for done: no.
- Environment-gated items:
  - live admin proof is `blocked_by_environment` unless real admin credentials and local services are running.

## 6. Definition Of Done

- Source done means:
  - the dashboard has an explicit admin module navigation model, route-split admin surfaces, localized copy, and compatibility handling for the known legacy entry points.
- Tested done means:
  - targeted navigation, route, and admin module tests pass, and the chosen fixture-backed browser path proves the new route model.
- Live proven means:
  - a real admin navigates the new modules and verifies at least one compatibility deep link with saved evidence.
- Still blocked if:
  - platform user management is still only discoverable by opening the generic Admin page.
  - all admin queries still fire on initial load despite the route split.
  - legacy Queen run links no longer land in the monitoring context.

## 7. Recommended Delivery Order

1. Define the admin route model and shell labels, including how `/admin` behaves.
2. Extract the current Admin page into route-owned module components.
3. Wire `Users & Access`, `Platform Ops`, and `AI Governance` routes with localized copy and route context.
4. Add query gating and local refresh/error boundaries per route.
5. Add compatibility redirects and deep-link preservation for legacy `/admin` entry points.
6. Integrate follow-on lifecycle and risky-action work into the new `Users & Access` route.

Parallel-safe items:

- i18n copy updates can proceed alongside module extraction.
- compatibility tests can proceed after the route model is fixed.

Must stay serial:

- shell label changes should land before or together with route creation so users never see dead navigation.
- query gating should follow the real route boundaries rather than a temporary tab abstraction.

Do not start until:

- maintainers agree whether `/admin` is an overview route or an immediate redirect target.

Protocol / backlog updates required after each completed phase:

- update the relevant issue or PR notes with current status and proof level.

## 8. Ticketization

- Initiative: Dashboard operator UX hardening.
  - Epic: Discoverable admin module navigation.
    - Story: Admin sees `Users & Access` as a first-class destination.
    - Story: Admin sees `Platform Ops` as a first-class destination.
    - Story: Admin sees `AI Governance` as a first-class destination.
    - Enabler: Sidebar and route-context navigation model for admin modules.
  - Epic: Route-split Admin modules and lazy query loading.
    - Story: Each admin route loads only its own control plane data.
    - Story: Admin landing preserves orientation without recreating the long page problem.
    - Enabler: Extract current Admin sections into route-owned components.
    - Enabler: Query-gated admin module boundaries.
  - Epic: Deep-link and rollout compatibility.
    - Story: Queen run deep links land in `Platform Ops`.
    - Story: Legacy access-related bookmarks remain understandable during rollout.

Suggested labels:

- `area:dashboard`
- `area:admin`
- `type:ux-hardening`
- `type:information-architecture`
- `priority:high`

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - route and nav changes are UX only; backend admin authorization remains the security boundary.
- Secret handling:
  - AI governance and provider modules must preserve write-only secret posture and must not re-render stored secret values.
- Workspace / filesystem boundaries:
  - runtime maintenance surfaces may expose config-path state, but route decomposition must not assume filesystem availability beyond what the API already reports.
- Provider or network assumptions:
  - provider readiness copy must continue to reflect backend-checked truth rather than optimistic UI inference.
- Places people may overclaim completion:
  - adding prettier labels while leaving all admin tasks on one eager-loaded page.
  - splitting routes without preserving Queen-run deep links.
  - moving user management to a clearer label but accidentally blurring `Account` and `Users & Access` semantics in one locale.
- Docs that must change if behavior changes:
  - `web/DASHBOARD_UI_HARNESS.md` if Admin route grouping or first-class module rules are updated.
  - any repo-facing dashboard navigation docs that mention the old single-page Admin model.
