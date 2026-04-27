# Structural Spec: Dashboard Risky Action Guardrails

## 1. Summary

- Problem:
  - the dashboard has several high-impact actions that can be triggered with a single click: channel/scout deletion, extension unassignment, provider secret clearing, model/provider disabling, prompt approval, governed change approval, and dev-task patch approval.
- Desired outcome:
  - risky actions use consistent confirmation, consequence preview, reason capture where appropriate, and regression-tested disabled/pending states.
- Primary users/roles affected:
  - PMs approving changes or managing project configuration.
  - admins managing provider/model availability and platform settings.
  - maintainers validating audit and approval boundaries.
- Assumptions:
  - not every action needs the same friction. Read-only navigation and reversible local UI state should stay lightweight.
  - destructive and approval actions should be protected by shared primitives, not page-local one-off modals.
- Non-goals:
  - blocking all operator actions behind approvals.
  - introducing a generic workflow engine.
  - replacing existing backend authorization and audit services.

## 2. Classification

- Goal:
  - reduce accidental mutation risk and make approval boundaries explicit.
- Initiative:
  - dashboard operator UX hardening.
- Epics:
  - Epic A: shared risky-action confirmation primitive.
  - Epic B: project configuration destructive action guardrails.
  - Epic C: governed approval decision guardrails.
  - Epic D: platform AI/provider high-blast-radius guardrails.
- Existing backlog / issue / protocol references:
  - related proof concepts appear in `docs/release-acceptance-test-plan.md`.
  - no existing issue draft found for a shared dashboard risky-action guardrail layer.
  - companion spec: `docs/issue-drafts/dashboard-project-operations-navigation-spec.md`.
  - companion spec: `docs/issue-drafts/dashboard-admin-information-architecture-spec.md`.

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - optional request fields for decision reasons if not already available.
  - `server/hive/gateway/api/projects.py`
  - `server/hive/gateway/api/admin.py`
  - `server/hive/gateway/api/extensions.py`
- Dashboard:
  - shared UI primitives under `web/src/components/ui/`
  - `web/src/app/projects/[id]/settings/page.tsx`
  - `web/src/app/projects/[id]/settings/project-extension-operations-section.tsx`
  - `web/src/components/dev-task-review-panel.tsx`
  - `web/src/components/prompt-review-panel.tsx`
  - `web/src/components/governed-change-review-panel.tsx`
  - `web/src/app/admin/admin-client-page.tsx`
  - dashboard i18n catalogs.
- Shared contracts:
  - `packages/shared/api_types.py` if review reasons, force flags, or preview payloads become typed API fields.
- Kubernetes/deploy:
  - none expected.
- Docs/protocol:
  - `web/DASHBOARD_UI_HARNESS.md` should document the shared risky-action pattern.
  - `docs/release-acceptance-test-plan.md` if approval proof steps change.
- Public surfaces:
  - none expected.
- External dependencies / environment:
  - no external dependencies required for source and fixture-backed proof.

## 4. Scope Breakdown By Epic

### Epic A: Shared risky-action confirmation primitive

- Type:
  - enabler epic.
- Current status: `open`
- Why it exists:
  - risky actions are currently handled inconsistently or not confirmed at all.
- In scope:
  - reusable confirmation modal/component with title, target, consequence list, optional typed confirmation phrase, optional reason textarea, pending/error state, and primary danger/approval variants.
  - shared tests for keyboard, cancel, disabled, pending, and reason validation.
- Out of scope:
  - full workflow state machine.
  - backend authorization.
- Dependencies:
  - dashboard UI harness conventions.
- Risks:
  - over-friction for low-risk actions.
  - modal copy duplication across pages.
- Proof level required: `tested`
- Current truth / evidence already available:
  - shared `Modal` and `Button` primitives exist.
  - dashboard harness already says danger is for destructive or critical states.
- Missing proof still required:
  - risky actions adopt the primitive instead of page-local ad hoc patterns.

#### Enablers

##### Enabler: Create a shared `RiskyActionDialog` primitive

- Purpose:
  - provide one dashboard-standard interaction for destructive and high-impact approvals.
- Why needed:
  - repeated local modals are easy to skip and hard to test consistently.
- Done when:
  - primitive supports destructive, approval, and retry tones.
  - callers can pass target identity, consequences, required reason, optional confirmation phrase, and async action state.
  - tests cover cancel, submit, disabled conditions, and accessibility labels.
- Likely files/surfaces:
  - `web/src/components/ui/risky-action-dialog.tsx`
  - `web/src/components/ui/risky-action-dialog.test.tsx`
  - `web/src/lib/i18n/`
- Proof level required: `tested`
- Status: `open`

##### Enabler: Risk taxonomy for dashboard actions

- Purpose:
  - classify which actions require confirmation, reason, typed phrase, or simple undo-safe toast.
- Why needed:
  - without a taxonomy, the dashboard either over-confirms everything or misses dangerous actions.
- Done when:
  - `web/DASHBOARD_UI_HARNESS.md` names at least three levels: low-risk, destructive, governed-approval.
  - each affected action maps to a risk level.
- Likely files/surfaces:
  - `web/DASHBOARD_UI_HARNESS.md`
  - this issue/spec or implementation PR description.
- Proof level required: `source_only`
- Status: `open`

### Epic B: Project configuration destructive action guardrails

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - deleting channels or scouts changes routing and agent availability but currently executes from a small row button.
- In scope:
  - confirm delete channel.
  - confirm delete scout.
  - confirm extension unassignment.
  - show dependent scouts/skills and routing consequences.
- Out of scope:
  - restore deleted channels/scouts.
  - backend soft-delete conversion unless required by current persistence semantics.
- Dependencies:
  - shared confirmation primitive.
- Risks:
  - deleting a keeper channel can break project setup.
  - deleting a scout may leave conversation/audit history that must remain inspectable.
- Proof level required: `tested`
- Current truth / evidence already available:
  - channel and scout delete buttons call mutations directly.
  - extension unassign calls mutation directly.
- Missing proof still required:
  - UI prevents accidental one-click destructive actions.

#### Stories

##### Story: PM confirms channel deletion with dependent Scout preview

- As a PM:
  - I want to see what a channel deletion affects before confirming.
- So that:
  - I do not accidentally break Keeper or Scout routing.
- Acceptance criteria:
  - delete channel opens a confirmation dialog.
  - dialog shows channel label/app ID and whether it is the Keeper channel.
  - dialog lists Scout groups currently using the channel.
  - deleting the only Keeper channel uses danger copy and requires typed confirmation or equivalent high-friction step.
  - mutation does not fire until explicit confirm.
- Proof level required: `tested`
- Status: `open`

##### Story: PM confirms Scout deletion with routing and history warning

- As a PM:
  - I want to understand what deleting a Scout binding means.
- So that:
  - I do not confuse removing routing with deleting audit/history.
- Acceptance criteria:
  - delete Scout opens a confirmation dialog.
  - dialog shows group name, group ID, channel, and agent ID.
  - copy clarifies whether conversation/audit history remains.
  - mutation does not fire until explicit confirm.
- Proof level required: `tested`
- Status: `open`

##### Story: PM confirms extension unassignment with managed skill impact

- As a PM:
  - I want to see which target and extension-managed local copies are affected before unassigning.
- So that:
  - I do not accidentally remove skills from the wrong Keeper or Scout.
- Acceptance criteria:
  - unassign opens a confirmation dialog.
  - dialog shows selected target, extension ID, assigned version, and derived managed skills when available.
  - if local copies are dirty, the dialog includes a stronger warning.
  - mutation does not fire until explicit confirm.
- Proof level required: `tested`
- Status: `open`

### Epic C: Governed approval decision guardrails

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - approvals can apply patches, promote prompts, or apply governed changes. A single click is too easy for high-impact decisions.
- In scope:
  - confirm approve/reject for dev tasks.
  - confirm approve/reject for prompt tests.
  - confirm approve/reject/retry for governed changes.
  - require optional or mandatory reason depending on action.
  - preserve audit trail if backend supports reason fields.
- Out of scope:
  - redesigning post-run governance services.
  - adding LLM-based review summaries.
- Dependencies:
  - shared confirmation primitive.
  - possible shared API contract changes for reason fields.
- Risks:
  - adding frontend-only reasons without persisting them creates false audit confidence.
  - slowing down low-risk review loops too much.
- Proof level required: `tested`
- Current truth / evidence already available:
  - panels show evidence and approve/reject buttons.
  - buttons directly call mutations.
- Missing proof still required:
  - operator must explicitly confirm after seeing target/consequences.

#### Stories

##### Story: PM confirms dev-task patch approval or rejection

- As a PM:
  - I want a final confirmation before approving a sandbox patch.
- So that:
  - I avoid applying code after selecting the wrong task.
- Acceptance criteria:
  - approval dialog names task ID, changed file count, target paths, and backend.
  - approval is blocked when no patch artifact or changed-file evidence is available unless backend marks the task as no-op.
  - rejection dialog allows or requires a short reason.
  - dashboard tests prove mutation is not called before confirm.
- Proof level required: `tested`
- Status: `open`

##### Story: PM confirms prompt promotion decisions

- As a PM:
  - I want approve/reject to summarize diff rate and changed samples.
- So that:
  - I do not approve a prompt candidate from the wrong row.
- Acceptance criteria:
  - approval dialog shows pipeline ID, diff count, total samples, and run time.
  - reject dialog captures a reason if backend can store it; otherwise copy states reason is local/not persisted and should not ship.
  - mutation is not called before confirm.
- Proof level required: `tested`
- Status: `open`

##### Story: PM confirms governed change approve/retry/reject

- As a PM:
  - I want governed change decisions to show the target change and result semantics.
- So that:
  - I do not retry failed apply or approve a pending change accidentally.
- Acceptance criteria:
  - approve/retry dialog shows change type, risk level, project, and diff summary.
  - reject dialog captures a reason if persisted.
  - retry failed change is visually distinct from first-time approval.
- Proof level required: `tested`
- Status: `open`

#### Enablers

##### Enabler: Decide and type review reason persistence

- Purpose:
  - determine whether decision reasons should be stored in `AgentChange` or a review metadata structure.
- Why needed:
  - UX should not ask for reasons that disappear.
- Done when:
  - maintainers choose persisted reason support or explicitly scope reasons out.
  - shared request models are updated if persisted.
- Likely files/surfaces:
  - `packages/shared/api_types.py`
  - `server/hive/gateway/api/projects.py`
  - governance tests.
- Proof level required: `tested` if implemented, `source_only` if documented as out of scope.
- Status: `open`

### Epic D: Platform AI/provider high-blast-radius guardrails

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - provider/model changes can break agent model resolution across projects.
- In scope:
  - confirmation for disabling providers/models referenced by active profiles.
  - confirmation for clearing managed provider secrets.
  - blast-radius preview using existing profile warning logic.
  - save button copy that distinguishes draft edits from persisted catalog state.
- Out of scope:
  - live model connectivity checks unless already exposed by backend.
  - provider pricing or model recommendation UX.
- Dependencies:
  - existing provider usage warning logic.
- Risks:
  - changing provider availability can strand platform AI profiles.
  - clearing secret may silently fall back to env mode in ways the operator does not expect.
- Proof level required: `tested`
- Current truth / evidence already available:
  - UI computes warnings for disabled providers/models referenced by profiles.
  - save and clear secret actions are direct.
- Missing proof still required:
  - high-impact provider changes require explicit confirmation.

#### Stories

##### Story: Admin confirms provider/model disable when active profiles are affected

- As an admin:
  - I want to see which profiles will break before saving provider catalog changes.
- So that:
  - I do not strand Keeper/Scout/Queen defaults accidentally.
- Acceptance criteria:
  - saving a provider draft with active profile warnings opens a confirmation dialog.
  - dialog lists affected providers/models and profile names.
  - if no active profiles are affected, normal dirty-save behavior can remain lightweight.
  - tests cover both warning and no-warning paths.
- Proof level required: `tested`
- Status: `open`

##### Story: Admin confirms clearing a gateway-managed provider secret

- As an admin:
  - I want to confirm secret clearing and understand fallback behavior.
- So that:
  - I do not accidentally switch providers to missing/env credentials.
- Acceptance criteria:
  - clear managed secret opens a danger confirmation dialog.
  - dialog shows provider name, current masked binding, and fallback mode.
  - mutation does not fire until explicit confirm.
- Proof level required: `tested`
- Status: `open`

## 5. Validation Plan

### Unit / Contract

- Verify:
  - `RiskyActionDialog` behavior.
  - each migrated action does not call mutation before confirm.
  - optional reason fields are typed and validated if added.
- Minimum pass condition:
  - targeted frontend tests and backend contract tests pass.
- Required for done: yes.

### Integration

- Verify:
  - backend decision APIs still audit approvals/rejections correctly.
  - provider save warnings match active profile references.
- Minimum pass condition:
  - existing project/admin tests plus new reason/confirm-related API tests pass.
- Required for done: yes if backend contracts change.

### E2E / Operator Workflow

- Verify:
  - fixture-backed dashboard test for at least one destructive config action and one approval action.
- Minimum pass condition:
  - Playwright or component-level interaction proves confirm-before-mutate.
- Required for done: yes for dashboard completion.

### Smoke / Deployment / Live Proof

- Verify:
  - optional live dev-task approval still works with confirmation.
- Minimum pass condition:
  - source and fixture-backed proof are enough unless release live-user-flow is updated.
- Required for done: no.
- Environment-gated items:
  - real sandbox approval flow is `blocked_by_environment` unless live backend/dashboard/sandbox are running.

## 6. Definition Of Done

- Source done means:
  - shared primitive exists and all high-risk actions in scope use it.
- Tested done means:
  - mutation-before-confirm regressions are covered for each migrated action class.
- Live proven means:
  - a real operator completes at least one dev-task approval and one project config destructive action through the new dialog.
- Still blocked if:
  - a high-risk action remains single-click without explicit non-goal rationale.
  - reasons are collected but not persisted or clearly scoped out.

## 7. Recommended Delivery Order

1. Add risk taxonomy to the dashboard harness.
2. Build and test `RiskyActionDialog`.
3. Migrate project config destructive actions.
4. Migrate governed approval decisions.
5. Migrate provider/model/secret high-blast-radius actions.

Parallel-safe items:

- project config and governed approval migrations can run in parallel after the primitive lands if write scopes are split.
- provider guardrails can proceed independently after warning semantics are confirmed.

Must stay serial:

- do not migrate pages before the shared primitive API is stable.
- do not add reason fields in the UI before persistence decision is made.

Do not start until:

- maintainers agree on which actions require typed confirmation versus simple confirmation.

Protocol / backlog updates required after each completed phase:

- update each ticket with proof level and touched action inventory.

## 8. Ticketization

- Initiative: Dashboard operator UX hardening.
  - Epic: Shared risky-action confirmation primitive.
    - Enabler: Create a shared `RiskyActionDialog` primitive.
    - Enabler: Risk taxonomy for dashboard actions.
  - Epic: Project configuration destructive action guardrails.
    - Story: PM confirms channel deletion with dependent Scout preview.
    - Story: PM confirms Scout deletion with routing and history warning.
    - Story: PM confirms extension unassignment with managed skill impact.
  - Epic: Governed approval decision guardrails.
    - Story: PM confirms dev-task patch approval or rejection.
    - Story: PM confirms prompt promotion decisions.
    - Story: PM confirms governed change approve/retry/reject.
    - Enabler: Decide and type review reason persistence.
  - Epic: Platform AI/provider high-blast-radius guardrails.
    - Story: Admin confirms provider/model disable when active profiles are affected.
    - Story: Admin confirms clearing a gateway-managed provider secret.

Suggested labels:

- `area:dashboard`
- `area:governance`
- `area:extensions`
- `area:admin`
- `type:ux-hardening`
- `type:security-hardening`
- `priority:high`

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - confirmation dialogs are UX guardrails, not authorization. Backend checks still must enforce permissions.
- Secret handling:
  - provider secret dialogs must never render raw secret values.
- Workspace / filesystem boundaries:
  - dev-task approvals may apply patches to workspaces; confirmation must not imply rollback exists unless implemented.
- Provider or network assumptions:
  - provider availability should not be claimed live-proven unless a real provider check ran.
- Places people may overclaim completion:
  - adding one generic modal but leaving high-risk pages unmigrated.
  - collecting approval reasons without persisting them.
  - treating fixture-backed approval proof as real sandbox/provider proof.
- Docs that must change if behavior changes:
  - `web/DASHBOARD_UI_HARNESS.md`
  - `docs/release-acceptance-test-plan.md` if live approval workflow expectations change.
