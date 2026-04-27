# Structural Spec: Dashboard Project Lifecycle Visibility

## 1. Summary

- Problem:
  - the Projects page exposes filters for paused and archived projects, but the backend only returns active projects. Admin maintenance also says archived rows can still be inspected later, but there is no visible dashboard path to inspect them.
- Desired outcome:
  - project lifecycle states are visible and navigable in a way that matches backend truth, without weakening project scope isolation.
- Primary users/roles affected:
  - admins inspecting archived or orphaned projects
  - PMs managing their active project list
  - maintainers validating dashboard/API contract consistency
- Assumptions:
  - archived projects should remain read-only unless a later restore story is approved.
  - PMs should only see their own projects regardless of status.
  - admin can see all project lifecycle states when explicitly requested.
- Non-goals:
  - implementing project restore in the first slice.
  - deleting project rows or runtime workspace directories.
  - changing core project ownership semantics.

## 2. Classification

- Goal:
  - make dashboard project lifecycle states truthful and inspectable.
- Initiative:
  - dashboard operator UX hardening.
- Epics:
  - Epic A: align project list filters with API behavior.
  - Epic B: archived project read-only inspection.
  - Epic C: admin maintenance archival traceability.
- Existing backlog / issue / protocol references:
  - no existing issue draft found for project lifecycle visibility.
  - related Admin maintenance surface: `web/src/app/admin/admin-client-page.tsx`.
  - companion spec: `docs/issue-drafts/dashboard-project-operations-navigation-spec.md`.
  - companion spec: `docs/issue-drafts/dashboard-admin-information-architecture-spec.md`.

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/gateway/api/projects.py`
  - `server/hive/gateway/api/admin.py`
  - gateway project tests.
- Dashboard:
  - `web/src/app/projects/projects-client-page.tsx`
  - `web/src/components/project-operations-table.tsx`
  - `web/src/app/projects/[id]/**`
  - `web/src/app/admin/admin-client-page.tsx`
  - dashboard i18n catalogs.
- Shared contracts:
  - `packages/shared/api_types.py` if list query params or read-only flags are added.
- Kubernetes/deploy:
  - none expected.
- Docs/protocol:
  - `docs/dashboard-api-contracts.md` if lifecycle API behavior is documented.
  - `web/DASHBOARD_UI_HARNESS.md` if archived/read-only page treatment becomes reusable.
- Public surfaces:
  - none expected.
- External dependencies / environment:
  - none.

## 4. Scope Breakdown By Epic

### Epic A: Align project list filters with API behavior

- Type:
  - bug epic.
- Current status: `open`
- Why it exists:
  - a UI filter that can never return results is misleading and makes archived projects look lost.
- In scope:
  - either add lifecycle query support to the projects API or remove unsupported filters.
  - preserve active-first defaults for normal PM workflow.
  - expose enough counts/copy to distinguish "no archived projects" from "filter cannot query archived projects."
- Out of scope:
  - restore/delete project actions.
  - changing runtime scheduler behavior.
- Dependencies:
  - shared API query parameter decision.
- Risks:
  - accidentally returning archived project details into active operational flows.
  - breaking sidebar project count semantics.
- Proof level required: `tested`
- Current truth / evidence already available:
  - frontend includes `paused` and `archived` filter options.
  - backend `list_projects` filters to `Project.status == "active"`.
  - `CurrentUser.projects` only contains active projects.
- Missing proof still required:
  - query behavior for lifecycle states is tested and reflected in the dashboard.

#### Bugs

##### Bug: Projects filter offers paused and archived states that the API never returns

- Expected:
  - selecting `Paused` or `Archived` either returns matching projects or those filters are not shown.
- Actual:
  - the filters are visible, but the backend list endpoint only returns active projects.
- Repro / trigger:
  - open Projects, choose status filter `Archived`.
- Likely root cause:
  - frontend filter options were added ahead of lifecycle-aware API support.
- Fix direction:
  - add typed status query support to `GET /api/projects` or remove filters until support exists.
- Regression test needed:
  - backend project list status query tests.
  - frontend filter tests that assert archived rows can appear when returned.
- Proof level required: `tested`
- Status: `open`

#### Stories

##### Story: Admin and PM can intentionally include non-active projects in Projects

- As an operator:
  - I want lifecycle filters to query the actual project lifecycle state.
- So that:
  - archived and paused projects are not invisible after maintenance actions.
- Acceptance criteria:
  - default Projects view remains active-only.
  - selecting `Archived` queries archived projects visible to the current user.
  - selecting `Paused` queries paused projects visible to the current user.
  - `All statuses` is explicit about whether it includes archived projects.
  - project count and pagination reflect the filtered server result, not only client-side active rows.
  - the sidebar project count remains active-project count unless explicitly redesigned.
- Proof level required: `tested`
- Status: `open`

#### Enablers

##### Enabler: Typed project list lifecycle query

- Purpose:
  - make project lifecycle filtering a backend contract instead of a frontend-only illusion.
- Why needed:
  - archived rows are filtered out before the dashboard receives data.
- Done when:
  - `GET /api/projects` accepts a typed lifecycle/status query.
  - admin access remains all visible projects for the requested status.
  - PM access remains restricted to `pm_user_id`.
  - contract tests cover role and status combinations.
- Likely files/surfaces:
  - `packages/shared/api_types.py`
  - `server/hive/gateway/api/projects.py`
  - `web/src/lib/api.ts`
- Proof level required: `tested`
- Status: `open`

### Epic B: Archived project read-only inspection

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - archived projects should be inspectable for audit/history without being accidentally operated as active workspaces.
- In scope:
  - read-only project detail rendering for archived projects.
  - archived status banner.
  - disable or hide mutating actions that require active runtime config.
  - clear "back to projects" and "open audit" paths.
- Out of scope:
  - restore, permanently delete, or migrate archived runtime files.
  - running agents for archived projects.
- Dependencies:
  - lifecycle-aware project detail API or explicit archived fetch behavior.
- Risks:
  - project detail currently assumes active runtime config may exist.
  - archived orphaned projects may not have config files on disk.
- Proof level required: `tested`
- Current truth / evidence already available:
  - Admin maintenance archives projects with missing runtime config.
  - project detail reads runtime config for several sections.
- Missing proof still required:
  - archived project detail does not crash when runtime config is missing.

#### Stories

##### Story: Archived project detail opens in read-only mode

- As an admin:
  - I want to open an archived project and inspect core metadata and audit history.
- So that:
  - maintenance archives do not make project history disappear from the dashboard.
- Acceptance criteria:
  - archived project detail renders a read-only status banner.
  - mutating controls for channels, scouts, AI settings, skills, extensions, local chat, and dev tasks are unavailable.
  - sections that depend on missing runtime config show a scoped empty/read-only state, not a generic failure page.
  - audit, runs, traces, and sessions remain accessible when the backend has persisted data.
  - PM scope is still enforced: PMs cannot inspect archived projects they do not own.
- Proof level required: `tested`
- Status: `open`

##### Story: Archived project rows communicate read-only state from the list

- As an operator:
  - I want archived project rows to show that they are inspectable but not active.
- So that:
  - I do not try to pair channels or run agents from archived workspaces.
- Acceptance criteria:
  - archived rows use neutral status styling.
  - primary action is `Inspect` or equivalent, not `Open` if the route is read-only.
  - setup/agent activity cells do not imply active runtime state when archived.
- Proof level required: `tested`
- Status: `open`

### Epic C: Admin maintenance archival traceability

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - archiving orphaned projects is safer if admins can immediately inspect what changed.
- In scope:
  - link archive success notices to archived project inspection or platform audit.
  - make archived project IDs copyable/wrappable in the result notice.
  - add audit linkage if backend records an `AgentChange` or platform change.
- Out of scope:
  - automatic restore.
  - deleting runtime directories.
- Dependencies:
  - archived project read-only inspection.
- Risks:
  - success notice currently can produce a long comma-separated string.
- Proof level required: `tested`
- Current truth / evidence already available:
  - Admin maintenance shows orphaned projects and archive result IDs.
- Missing proof still required:
  - archive result leads to a useful next action.

#### Stories

##### Story: Admin archive result has actionable trace links

- As an admin:
  - I want archive results to link to audit and archived project inspection.
- So that:
  - I can verify the operation without manually copying IDs.
- Acceptance criteria:
  - archive success notice links to platform audit filtered for the archive event.
  - each archived project ID is either linkable or copyable.
  - skipped projects explain why they were skipped if backend can provide the reason.
- Proof level required: `tested`
- Status: `open`
- Status: `open`

## 5. Validation Plan

### Unit / Contract

- Verify:
  - project list query supports lifecycle states and keeps role scoping.
  - shared contracts match dashboard API calls.
  - frontend state helpers handle status filters correctly.
- Minimum pass condition:
  - targeted backend and frontend tests pass.
- Required for done: yes.

### Integration

- Verify:
  - archived project rows returned by API render without active-only assumptions.
  - project detail handles archived/missing config cases.
- Minimum pass condition:
  - gateway tests and React tests cover archived project list/detail cases.
- Required for done: yes.

### E2E / Operator Workflow

- Verify:
  - admin archives an orphaned project, then finds it through Projects or an archive result link.
- Minimum pass condition:
  - fixture-backed Playwright or equivalent component-level flow proves navigation.
- Required for done: yes for dashboard completion.

### Smoke / Deployment / Live Proof

- Verify:
  - optional live proof with real orphaned runtime project.
- Minimum pass condition:
  - not required for source merge; mark live archival proof as environment-gated.
- Required for done: no.
- Environment-gated items:
  - real orphaned project maintenance proof is `blocked_by_environment` unless a safe local fixture/project exists.

## 6. Definition Of Done

- Source done means:
  - lifecycle query API, dashboard filters, archived read-only states, and Admin trace links are implemented.
- Tested done means:
  - backend scope/status tests, frontend filter/read-only tests, and contract sync pass.
- Live proven means:
  - an operator archives a real orphaned project and inspects it from the dashboard with saved evidence.
- Still blocked if:
  - archived detail crashes on missing runtime config.
  - status filters remain client-only.

## 7. Recommended Delivery Order

1. Fix the Projects filter/API mismatch.
2. Add archived row treatment and tests.
3. Add archived read-only project detail behavior.
4. Improve Admin archive result trace links.

Parallel-safe items:

- Admin archive notice copy/link design can proceed alongside API query work.
- frontend row styling can proceed once expected API shape is agreed.

Must stay serial:

- archived detail behavior should wait until lifecycle query and detail API behavior are clear.

Do not start until:

- maintainers confirm whether `All statuses` should include archived or whether archived must be explicitly selected.

Protocol / backlog updates required after each completed phase:

- update issue status and proof level after tests pass.

## 8. Ticketization

- Initiative: Dashboard operator UX hardening.
  - Epic: Align project list filters with API behavior.
    - Bug: Projects filter offers paused and archived states that the API never returns.
    - Story: Admin and PM can intentionally include non-active projects in Projects.
    - Enabler: Typed project list lifecycle query.
  - Epic: Archived project read-only inspection.
    - Story: Archived project detail opens in read-only mode.
    - Story: Archived project rows communicate read-only state from the list.
  - Epic: Admin maintenance archival traceability.
    - Story: Admin archive result has actionable trace links.

Suggested labels:

- `area:dashboard`
- `area:gateway`
- `area:projects`
- `type:bug`
- `type:feature`
- `priority:high`

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - PM/admin project scope must remain enforced by backend queries.
- Secret handling:
  - none.
- Workspace / filesystem boundaries:
  - archived orphaned projects may not have runtime config. UI must not assume filesystem availability.
- Provider or network assumptions:
  - none.
- Places people may overclaim completion:
  - removing the frontend archived filter without solving Admin archive traceability.
  - showing archived rows while project detail still crashes.
- Docs that must change if behavior changes:
  - `docs/dashboard-api-contracts.md` if project list query semantics are documented.
  - `web/DASHBOARD_UI_HARNESS.md` if archived read-only state becomes a reusable dashboard pattern.
