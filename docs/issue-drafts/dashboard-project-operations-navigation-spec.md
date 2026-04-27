# Structural Spec: Dashboard Project Operations And Navigation Clarity

## 1. Summary

- Problem:
  - admins can access project settings, but the settings page swaps PM extension operations out for admin-only skill governance. This makes admin project inspection incomplete because admins cannot see or perform the PM-facing extension assignment, version, and local-copy workflows in the same project context.
  - the Projects page action labelled `Templates` opens the sample workspace directly instead of showing project templates or a template picker.
- Desired outcome:
  - project operations are role-aware without hiding legitimate admin inspection paths, and navigation labels describe the destination or action truthfully.
- Primary users/roles affected:
  - admins auditing or assisting project configuration.
  - PMs managing project extensions and setup.
  - maintainers validating role boundaries and dashboard wording.
- Assumptions:
  - backend project APIs already allow admins to inspect projects outside their own `pm_user_id` scope.
  - admins may need read-only or elevated visibility into PM operations, but destructive actions still need explicit permissions and guardrails.
  - sample workspace entry points are useful, but should not be labelled as templates unless they open a template workflow.
- Non-goals:
  - introducing a full impersonation mode.
  - granting admins unrestricted mutation through client-only checks.
  - redesigning the marketplace or template catalog.
  - changing project lifecycle filtering, which is covered by `docs/issue-drafts/dashboard-project-lifecycle-visibility-spec.md`.

## 2. Classification

- Goal:
  - make project-level operation surfaces discoverable, role-truthful, and navigationally honest.
- Initiative:
  - dashboard operator UX hardening.
- Epics:
  - Epic A: unified project operations visibility for admin and PM roles.
  - Epic B: role-aware permission copy and mutation availability.
  - Epic C: Projects navigation label and template/sample entry clarity.
- Existing backlog / issue / protocol references:
  - companion spec: `docs/issue-drafts/dashboard-risky-action-guardrails-spec.md`.
  - companion spec: `docs/issue-drafts/dashboard-admin-information-architecture-spec.md`.
  - related implemented surface: `web/src/app/projects/[id]/settings/page.tsx`.
  - related implemented surface: `web/src/app/projects/[id]/settings/project-extension-operations-section.tsx`.

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/gateway/api/projects.py`
  - `server/hive/gateway/api/extensions.py`
  - gateway tests for admin versus PM project operation permissions.
- Dashboard:
  - `web/src/app/projects/projects-client-page.tsx`
  - `web/src/app/projects/[id]/settings/page.tsx`
  - `web/src/app/projects/[id]/settings/project-extension-operations-section.tsx`
  - `web/src/app/projects/[id]/settings/project-skill-governance-section.tsx`
  - `web/src/components/project-workspace-shell.tsx`
  - dashboard i18n catalogs under `web/src/lib/i18n/`.
- Shared contracts:
  - `packages/shared/api_types.py` if operation availability, role affordances, or template/sample metadata becomes typed.
- Kubernetes/deploy:
  - none expected.
- Docs/protocol:
  - `web/DASHBOARD_UI_HARNESS.md` if role-aware project operation layout becomes reusable.
  - `docs/dashboard-api-contracts.md` if admin/PM operation availability is documented there.
- Public surfaces:
  - none expected.
- External dependencies / environment:
  - no external service required for source and fixture-backed proof.

## 4. Scope Breakdown By Epic

### Epic A: Unified project operations visibility for admin and PM roles

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - admins can help PMs only if they can see the same operational state. Replacing the extension operations section with skill governance hides PM-facing assignment/version/local-copy context.
- In scope:
  - show both PM extension operations and admin skill governance to admins, or provide a clear tab/subsection switch inside project settings.
  - keep PM users on the PM operation view only.
  - preserve current project workspace shell and section-directory patterns.
  - clearly label which controls are PM-scoped, admin-only, read-only, or elevated.
- Out of scope:
  - admin impersonation.
  - changing extension catalog authorization semantics without backend contract changes.
  - moving all project operations into Admin.
- Dependencies:
  - backend permission audit for each extension and skill-governance API called by the settings page.
  - risky-action confirmation primitive from `docs/issue-drafts/dashboard-risky-action-guardrails-spec.md` for destructive actions.
- Risks:
  - exposing admin-only skill governance to PMs by mistake.
  - giving admins a visible button that the backend rejects without helpful copy.
  - mixing local-copy editing with governed skill workflows in a confusing way.
- Proof level required: `tested`
- Current truth / evidence already available:
  - `ProjectSettingsPage` branches on `isAdmin` and renders `ProjectSkillGovernanceSection` for admins or `ProjectExtensionOperationsSection` for PMs.
  - project APIs commonly allow admins when `current_user["role"] == "admin"`.
- Missing proof still required:
  - admins can inspect the PM-facing extension operation state for a project without losing access to admin skill governance.

#### Stories

##### Story: Admin sees PM-facing extension operations in project settings

- As an admin:
  - I want to see the same extension assignments, version drift, and local-copy state that a PM sees.
- So that:
  - I can diagnose project configuration problems without asking a PM to screen-share or switch roles.
- Acceptance criteria:
  - admin project settings includes the extension operations section or an equivalent tab.
  - admin project settings also keeps the skill governance section reachable.
  - section directory includes distinct entries for extension operations and skill governance when both are visible.
  - PM project settings continues to hide admin-only skill governance.
  - tests cover admin and PM render paths.
- Proof level required: `tested`
- Status: `open`

##### Story: Admin operation context distinguishes inspect, assist, and govern modes

- As an admin:
  - I want controls to say whether I am inspecting PM state, assisting with PM-level configuration, or using admin governance.
- So that:
  - I do not confuse PM extension assignment with platform-level governance approval.
- Acceptance criteria:
  - extension operations copy names the active role context.
  - admin-only governance copy stays visually and semantically separate from PM extension assignment.
  - destructive or approval actions link to the risky-action guardrail requirements.
  - operation notices include actor role when useful for audit review.
- Proof level required: `tested`
- Status: `open`

#### Enablers

##### Enabler: Project operation permission matrix

- Purpose:
  - define which project setting actions are visible and mutable for PM and admin roles.
- Why needed:
  - UI branching must match backend authorization instead of guessing from `user.role`.
- Done when:
  - maintainers have a small matrix for extension assign/unassign, version update, local-copy edit, channel/scout mutation, AI settings save, and skill governance actions.
  - any backend mismatch is either fixed or shown as a disabled control with useful copy.
- Likely files/surfaces:
  - `docs/issue-drafts/dashboard-project-operations-navigation-spec.md`
  - `server/hive/gateway/api/projects.py`
  - `server/hive/gateway/api/extensions.py`
  - `web/src/app/projects/[id]/settings/page.tsx`
- Proof level required: `source_only` for the matrix, `tested` for implemented enforcement.
- Status: `open`

##### Enabler: Shared operation availability contract if frontend inference is insufficient

- Purpose:
  - avoid encoding complex permission rules in the client.
- Why needed:
  - operation availability can depend on role, project lifecycle status, extension rights, and local-copy state.
- Done when:
  - either existing API response rights are sufficient and documented, or a typed availability field is added.
  - frontend uses typed API data rather than ad hoc permission strings.
- Likely files/surfaces:
  - `packages/shared/api_types.py`
  - `server/hive/gateway/api/extensions.py`
  - `web/src/types/api.ts`
- Proof level required: `tested` if contract changes, `source_only` if existing contract is documented as sufficient.
- Status: `open`

### Epic B: Role-aware permission copy and mutation availability

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - mixed admin/PM visibility is only safe if disabled states and backend errors explain the permission boundary.
- In scope:
  - 403 and disabled-control copy for project operation actions.
  - local action errors that name the operation and role context.
  - tests that assert no mutation fires for disabled operations.
- Out of scope:
  - replacing backend RBAC.
  - introducing new roles beyond `admin` and `pm`.
- Dependencies:
  - project operation permission matrix.
  - explicit forbidden-state behavior from `docs/issue-drafts/dashboard-admin-access-lifecycle-spec.md`.
- Risks:
  - treating disabled UI as a security boundary.
  - hiding blocked actions so operators cannot understand what is missing.
- Proof level required: `tested`
- Current truth / evidence already available:
  - some extension rights are already returned per authorized item.
  - generic API errors can be surfaced by `ErrorBanner`.
- Missing proof still required:
  - permission-denied and disabled states are specific enough for role-aware project operations.

#### Stories

##### Story: PM and admin users see action availability before clicking

- As a project operator:
  - I want unavailable actions to explain why they are blocked.
- So that:
  - I do not discover permissions only after a failed API call.
- Acceptance criteria:
  - disabled extension, channel, scout, AI, and governance controls include concise helper text.
  - helper text distinguishes role restriction, project lifecycle restriction, extension right restriction, and missing runtime config.
  - backend 403 responses still render a local actionable error if a stale client state exposes a blocked action.
  - tests cover at least one admin-only and one PM-blocked operation.
- Proof level required: `tested`
- Status: `open`

##### Story: Project settings keeps archived/read-only state consistent with operation visibility

- As an operator:
  - I want project settings to show read-only affordances when the project cannot be mutated.
- So that:
  - archived or missing-runtime projects do not present broken operational buttons.
- Acceptance criteria:
  - archived project read-only rules from `docs/issue-drafts/dashboard-project-lifecycle-visibility-spec.md` apply to extension and skill governance sections.
  - read-only banners are visible before the user reaches disabled buttons.
  - tests prove archived settings do not call mutating APIs.
- Proof level required: `tested`
- Status: `open`

### Epic C: Projects navigation label and template/sample entry clarity

- Type:
  - bug epic.
- Current status: `open`
- Why it exists:
  - a button labelled `Templates` currently routes directly to the sample workspace. The label promises a template selection surface but performs navigation to a concrete sample project.
- In scope:
  - rename the button to match the actual sample workspace behavior, or change it to open a real template picker/create-from-template workflow.
  - align first-run welcome copy with the chosen behavior.
  - keep manual project creation flow unchanged unless the template picker is intentionally integrated there.
- Out of scope:
  - building a marketplace template catalog if not needed for the first fix.
  - changing backend template creation semantics beyond typed metadata if needed.
- Dependencies:
  - product decision: quick copy fix versus real template workflow.
- Risks:
  - hiding the sample workspace entry point if the copy is changed too narrowly.
  - overbuilding templates when the current need is honest navigation.
- Proof level required: `tested`
- Current truth / evidence already available:
  - `openSampleWorkspace()` pushes `/projects/${SAMPLE_PROJECT_ID}`.
  - the header button text uses `projects.templates`.
- Missing proof still required:
  - the button label and action are aligned in all dashboard locales.

#### Bugs

##### Bug: Projects `Templates` action opens the sample workspace

- Expected:
  - a `Templates` action opens template selection or project creation from templates.
- Actual:
  - it routes directly to the sample workspace.
- Repro / trigger:
  - open Projects and click the header `Templates` action.
- Likely root cause:
  - sample workspace entry and template affordance share copy but not behavior.
- Fix direction:
  - either rename to `Sample workspace` / `Open sample`, or implement a template picker that uses `templatesApi.list()`.
- Regression test needed:
  - Projects page test asserts the button text and destination/action match the chosen behavior.
  - i18n catalog parity test covers the renamed copy if text changes.
- Proof level required: `tested`
- Status: `open`

#### Spikes

##### Spike: Decide whether `Templates` should become a picker or a sample shortcut

- Unknown:
  - whether product intent is to advertise reusable templates or to provide a guided sample workspace.
- Question to answer:
  - should the first slice be a copy-only fix, or should `templatesApi.list()` become a visible chooser outside the new-project modal?
- Timebox:
  - 0.25 day.
- Output expected:
  - issue/PR note choosing one path with rationale.
- Follow-up decision:
  - if a picker is required, split picker UX into a separate story and keep the label bug as the first fix.
- Exit criteria:
  - implementers know whether to change copy or behavior.

## 5. Validation Plan

### Unit / Contract

- Verify:
  - admin and PM render paths for project settings.
  - operation availability contract or documented permission matrix.
  - Projects button copy/action behavior.
- Minimum pass condition:
  - targeted React tests and any changed backend/shared contract tests pass.
- Required for done: yes.

### Integration

- Verify:
  - admin can load extension operations and skill governance for the same project without unrelated API failures.
  - PM cannot load admin-only governance controls.
  - disabled actions do not call mutations.
- Minimum pass condition:
  - dashboard integration/component tests cover role-specific settings.
- Required for done: yes.

### E2E / Operator Workflow

- Verify:
  - fixture-backed admin opens a project settings page, switches between extension operations and skill governance, and sees role-aware copy.
  - Projects header action lands on the destination implied by its label.
- Minimum pass condition:
  - Playwright or equivalent fixture-backed coverage for the main navigation path.
- Required for done: yes for dashboard completion.

### Smoke / Deployment / Live Proof

- Verify:
  - optional live admin/PM spot check against local backend.
- Minimum pass condition:
  - source and tests are enough for this spec unless release gating adds a live dashboard path.
- Required for done: no.
- Environment-gated items:
  - live admin and PM role proof is `blocked_by_environment` unless local seeded credentials are available.

## 6. Definition Of Done

- Source done means:
  - project settings exposes role-appropriate extension and governance surfaces, operation copy is truthful, and Projects navigation text matches behavior.
- Tested done means:
  - targeted role, permission, disabled-state, and navigation tests pass.
- Live proven means:
  - real admin and PM sessions demonstrate the expected project settings and Projects navigation behavior with saved evidence.
- Still blocked if:
  - admins still cannot see PM-facing extension state.
  - PMs can access admin-only governance controls.
  - the Projects `Templates` action still opens a non-template destination with template wording.

## 7. Recommended Delivery Order

1. Decide the project operation permission matrix and the `Templates` action product intent.
2. Fix the Projects label/action mismatch.
3. Refactor project settings to expose both admin governance and extension operations to admins.
4. Add role-aware disabled/error copy for project operations.
5. Align archived/read-only project operation behavior after lifecycle visibility lands.

Parallel-safe items:

- Projects label/action fix can proceed independently.
- permission matrix documentation can proceed alongside component tests.

Must stay serial:

- admin extension operation visibility should wait for permission matrix review.
- archived/read-only operation behavior should wait for lifecycle API semantics.

Do not start until:

- maintainers confirm whether admins may mutate PM extension operations or only inspect them in the first slice.

Protocol / backlog updates required after each completed phase:

- update issue status and proof level after tests pass.

## 8. Ticketization

- Initiative: Dashboard operator UX hardening.
  - Epic: Unified project operations visibility for admin and PM roles.
    - Story: Admin sees PM-facing extension operations in project settings.
    - Story: Admin operation context distinguishes inspect, assist, and govern modes.
    - Enabler: Project operation permission matrix.
    - Enabler: Shared operation availability contract if frontend inference is insufficient.
  - Epic: Role-aware permission copy and mutation availability.
    - Story: PM and admin users see action availability before clicking.
    - Story: Project settings keeps archived/read-only state consistent with operation visibility.
  - Epic: Projects navigation label and template/sample entry clarity.
    - Bug: Projects `Templates` action opens the sample workspace.
    - Spike: Decide whether `Templates` should become a picker or a sample shortcut.

Suggested labels:

- `area:dashboard`
- `area:projects`
- `area:extensions`
- `type:ux-hardening`
- `type:bug`
- `priority:medium`

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - project operation visibility is not permission enforcement. Backend authorization must remain the security boundary.
- Secret handling:
  - local-copy and extension operations must not expose provider secrets or runtime credentials.
- Workspace / filesystem boundaries:
  - local-copy editing may touch runtime workspace files; archived/missing workspace states must remain read-only.
- Provider or network assumptions:
  - none.
- Places people may overclaim completion:
  - showing the extension operations section to admins while its actions still fail with generic 403 errors.
  - renaming the `Templates` button in one locale but leaving other locales with misleading copy.
  - treating client-side disabled controls as sufficient permission enforcement.
- Docs that must change if behavior changes:
  - `web/DASHBOARD_UI_HARNESS.md` if role-aware project operation layout becomes a reusable dashboard pattern.
  - `docs/dashboard-api-contracts.md` if operation availability or admin project permissions become documented API contracts.
