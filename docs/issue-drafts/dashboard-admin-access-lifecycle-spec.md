# Structural Spec: Dashboard Admin Access And Account Lifecycle

## 1. Summary

- Problem:
  - the dashboard can create PM accounts, reset passwords, bind Feishu IDs, and reissue activation links, but it still lacks a complete and clearly discoverable platform access lifecycle.
  - those controls currently sit inside a generic `Admin` page instead of a dedicated `Users & Access` destination, which weakens operator discoverability even before missing lifecycle actions are addressed.
  - non-admin access to Admin is still handled as hidden navigation plus client redirect, so users do not get a truthful permission-denied state.
  - `Account` is correctly current-user-only today, but the product does not yet reinforce the distinction between self-service account settings and admin-managed platform access.
- Desired outcome:
  - platform operators manage the full account lifecycle from a dedicated admin-only `Users & Access` module, while `/settings` remains a self-service `Account` page for the signed-in user.
  - non-admin users receive explicit denied-state UX for admin routes instead of silent redirect behavior.
- Primary users/roles affected:
  - admins managing platform users and onboarding.
  - PM users who lose or request access.
  - maintainers validating auth, role boundaries, and dashboard route behavior.
- Assumptions:
  - `PlatformAuthorizedUser.status` already supports `pending_activation`, `active`, and `disabled`.
  - the first slice can preserve the current role model: `admin` and `pm`.
  - backend user-management endpoints can remain under `/api/admin/*` even if the dashboard route becomes `/admin/access`.
  - project ownership remains stored on `Project.pm_user_id` until a broader membership model exists.
- Non-goals:
  - multi-tenant organization/team membership.
  - self-service role elevation.
  - OAuth or SSO redesign.
  - replacing cookie-based dashboard auth.

## 2. Classification

- Goal:
  - make dashboard access administration complete, auditable, discoverable, and clearly separated from self-service account settings.
- Initiative:
  - dashboard operator UX hardening.
- Epics:
  - Epic A: dedicated `Users & Access` surface and lifecycle controls.
  - Epic B: explicit authorization and denied-state UX for admin routes.
  - Epic C: project access reassignment visibility.
- Existing backlog / issue / protocol references:
  - companion spec: `docs/issue-drafts/dashboard-admin-information-architecture-spec.md`.
  - companion spec: `docs/issue-drafts/dashboard-project-operations-navigation-spec.md`.
  - related but separate: `docs/issue-drafts/dashboard-language-localization-gap.md`.
  - relevant current implementation: `web/src/app/admin/admin-client-page.tsx`, `web/src/app/settings/page.tsx`, `server/hive/gateway/api/admin.py`, `server/hive/gateway/api/auth.py`.

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/gateway/api/admin.py`
  - `server/hive/gateway/api/auth.py`
  - `server/hive/db/models.py`
  - `server/tests/test_gateway/`
- Dashboard:
  - `web/src/app/admin/admin-client-page.tsx`
  - new route files under `web/src/app/admin/`, especially `access/`
  - `web/src/app/settings/page.tsx`
  - `web/src/components/navbar.tsx`
  - `web/src/components/ui/app-shell.tsx`
  - dashboard i18n catalogs under `web/src/lib/i18n/`
- Shared contracts:
  - `packages/shared/api_types.py`
  - generated `web/src/types/api.ts`
- Kubernetes/deploy:
  - none expected.
- Docs/protocol:
  - `web/DASHBOARD_UI_HARNESS.md` if a reusable forbidden-state or lifecycle pattern is introduced.
  - `docs/dashboard-api-contracts.md` if the admin lifecycle APIs are documented there.
- Public surfaces:
  - none expected unless product wording elsewhere references admin-managed access.
- External dependencies / environment:
  - no external service required for source and fixture-backed proof.

## 4. Scope Breakdown By Epic

### Epic A: Dedicated `Users & Access` surface and lifecycle controls

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - operators can partially grant access today, but cannot manage the full account lifecycle from a dedicated, discoverable access module.
- In scope:
  - land the first dedicated dashboard route for platform access management at `/admin/access` or an equivalent admin-module path.
  - move or re-home user activation, invite codes, Feishu binding, and password reset into that dedicated route.
  - add disable and re-enable controls.
  - keep `/settings` current-user-only.
  - preserve invite admission, activation-link reissue, and audited lifecycle actions.
  - prevent self-lockout and last-admin removal.
- Out of scope:
  - deleting users from the database.
  - changing the bootstrap admin secret path.
  - project membership beyond owner reassignment visibility in Epic C.
- Dependencies:
  - shared API request/response models.
  - alignment with the route split in `docs/issue-drafts/dashboard-admin-information-architecture-spec.md`.
  - backend tests proving disabled users cannot authenticate.
- Risks:
  - accidentally allowing an admin to disable the last active admin.
  - leaving old session cookies valid after disabling an account.
  - mixing platform access administration back into self-service account copy.
- Proof level required: `tested`
- Current truth / evidence already available:
  - `AuthorizedUser.status` includes `disabled`.
  - login rejects non-active users.
  - the current Admin page already combines users and invite codes as one conceptual onboarding area.
  - `/settings` is already current-user-only.
- Missing proof still required:
  - the dedicated `Users & Access` route exists and owns the full lifecycle workflow.
  - disabled users cannot create new sessions and existing disabled sessions are rejected by protected APIs.

#### Stories

##### Story: Admin reaches platform access controls from a dedicated `Users & Access` route

- As an admin:
  - I want user onboarding and lifecycle controls to live in a dedicated admin access route.
- So that:
  - platform access work is easy to find and does not compete with personal account settings.
- Acceptance criteria:
  - the dashboard exposes a dedicated admin-only route for `Users & Access`.
  - authorized users, invite codes, activation-link reissue, Feishu binding, and password reset are reachable from that route.
  - `/settings` remains self-service and does not expose platform user-management controls.
  - route copy clearly distinguishes platform access administration from personal account settings.
- Proof level required: `tested`
- Status: `open`

##### Story: Admin disables a platform user without deleting audit history

- As an admin:
  - I want to disable a user from the `Users & Access` table.
- So that:
  - I can revoke access without losing audit provenance.
- Acceptance criteria:
  - active and pending users expose a `Disable` action.
  - disabled users cannot log in.
  - disabled users with an existing cookie cannot access protected dashboard APIs.
  - the UI warns if disabling an account leaves owned projects without an active owner.
  - the action records who disabled the user and when.
  - an admin cannot disable themself if doing so would leave no active admin session capable of recovery.
- Proof level required: `tested`
- Status: `open`

##### Story: Admin re-enables a disabled platform user through an explicit recovery path

- As an admin:
  - I want to restore a disabled account through a clear workflow.
- So that:
  - temporary access revocations can be reversed without recreating users or losing identity bindings.
- Acceptance criteria:
  - disabled users expose `Reactivate` or `Re-enable` action.
  - re-enabled accounts return to either `active` or `pending_activation` through an explicit operator choice.
  - the UI explains whether password reset or activation link reissue is required.
  - reactivation is audited.
- Proof level required: `tested`
- Status: `open`

##### Story: Admin sees safe password reset semantics

- As an admin:
  - I want reset-password actions to show consequence and delivery guidance.
- So that:
  - I do not accidentally rotate credentials without a secure handoff plan.
- Acceptance criteria:
  - reset password opens a confirmation modal before commit.
  - the modal names the target user and clarifies that no password is sent automatically.
  - reset is unavailable or clearly blocked for disabled users unless re-enabled first.
  - reset success does not render any raw password beyond the operator-entered value already on screen.
- Proof level required: `tested`
- Status: `open`

#### Enablers

##### Enabler: Shared account lifecycle API models

- Purpose:
  - add typed request/response contracts for disable, re-enable, and status transition actions.
- Why needed:
  - frontend must not invent server-owned account states or rely on ad hoc string responses.
- Done when:
  - shared API types include account lifecycle request/response models.
  - generated dashboard types are in sync.
  - server and web compile against the same contract.
- Likely files/surfaces:
  - `packages/shared/api_types.py`
  - `server/hive/gateway/api/admin.py`
  - generated `web/src/types/api.ts`
- Proof level required: `tested`
- Status: `open`

##### Enabler: Auth dependency rejects disabled users after cookie issuance

- Purpose:
  - ensure disable takes effect even when a user already has a session cookie.
- Why needed:
  - login-only enforcement is not enough for access revocation.
- Done when:
  - the current-user dependency verifies the backing user row is still active before returning access.
  - tests prove disabled-session API calls fail with 401 or 403.
- Likely files/surfaces:
  - `server/hive/main.py`
  - `server/hive/gateway/api/auth.py`
  - auth middleware/dependency tests.
- Proof level required: `tested`
- Status: `open`

### Epic B: Explicit authorization and denied-state UX for admin routes

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - users should understand when an admin route is forbidden, not silently bounce to Projects.
- In scope:
  - admin route denied-state UI for `/admin` and its child modules.
  - consistent 403 handling from the API client.
  - route copy that distinguishes self-service `Account` from admin-only `Users & Access`, `Platform Ops`, and `AI Governance`.
- Out of scope:
  - server-rendered RBAC for every dashboard route.
  - replacing backend permission checks.
- Dependencies:
  - current-user query and shared shell state.
  - admin route split from the information architecture spec.
- Risks:
  - duplicating backend authorization in client code and treating it as security.
  - confusing unauthenticated and unauthorized states.
- Proof level required: `tested`
- Current truth / evidence already available:
  - Admin nav is hidden for non-admin users.
  - direct `/admin` navigation redirects client-side to `/projects`.
- Missing proof still required:
  - non-admin direct navigation to admin routes produces an explanatory forbidden state without firing protected admin queries.

#### Stories

##### Story: Non-admin users get a clear admin access denied page on any admin route

- As a PM:
  - I want direct admin navigation to explain that I do not have the required role.
- So that:
  - I can distinguish missing permission from a broken dashboard.
- Acceptance criteria:
  - `/admin`, `/admin/access`, `/admin/platform`, and `/admin/ai` render a 403-style state for authenticated non-admin users.
  - the page includes current role, required role, and a safe link back to Projects or Account.
  - admin nav entries remain hidden for non-admin users.
  - no protected admin data query fires for non-admin users after the role is known.
- Proof level required: `tested`
- Status: `open`

##### Story: API 403 errors render actionable dashboard copy

- As an operator:
  - I want permission failures to show the blocked action and suggested next step.
- So that:
  - I do not retry actions that my role cannot perform.
- Acceptance criteria:
  - shared API errors expose status and parsed detail where possible.
  - route surfaces distinguish 401 session-expired from 403 permission-denied.
  - project/admin pages use consistent forbidden-state copy.
  - account-setting pages do not mislabel self-service failures as platform access failures.
- Proof level required: `tested`
- Status: `open`

#### Enablers

##### Enabler: Shared admin-route authorization guard

- Purpose:
  - avoid one-off redirect or denied-state logic per admin module.
- Why needed:
  - the route split creates multiple admin-only pages that need one truthful UX path.
- Done when:
  - admin route pages share a single guard or shell pattern for authenticated non-admin users.
  - that guard prevents protected admin queries from starting once role truth is known.
  - route tests cover at least one direct child admin route.
- Likely files/surfaces:
  - `web/src/app/admin/`
  - `web/src/components/ui/app-shell.tsx`
  - route tests under `web/src/app/admin/`
- Proof level required: `tested`
- Status: `open`

### Epic C: Project access reassignment visibility

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - disabling a PM may orphan active projects unless admins can see and resolve ownership.
- In scope:
  - show projects owned by a user in the admin user detail or action flow.
  - block or warn before disabling a user who owns active projects.
  - first-slice reassignment action if the backend model already supports owner change safely.
- Out of scope:
  - multi-owner project access.
  - fine-grained per-project permissions.
- Dependencies:
  - project list and ownership update endpoint, if implemented.
- Risks:
  - changing project owner without updating runtime config or audit context.
  - introducing unscoped project queries outside backend API layers.
- Proof level required: `tested`
- Current truth / evidence already available:
  - projects are scoped by `pm_user_id`.
  - admins can list all active projects.
- Missing proof still required:
  - source and tests for safe reassignment or a deliberate blocker warning.

#### Spikes

##### Spike: Decide whether first slice reassigns project ownership or only blocks disable

- Unknown:
  - whether owner reassignment must update runtime workspace config in addition to DB rows.
- Question to answer:
  - can project ownership be changed safely through current gateway services without private-doc context?
- Timebox:
  - 0.5 day.
- Output expected:
  - a decision note in the issue or PR: implement reassignment now, or block disable with explicit orphan warning.
- Follow-up decision:
  - if config changes are needed, split reassignment into a separate backend-safe epic.
- Exit criteria:
  - maintainers know whether Epic C is story-sized or requires a deeper migration.

## 5. Validation Plan

### Unit / Contract

- Verify:
  - shared account lifecycle models and generated frontend types.
  - backend status transitions and last-admin guard.
  - frontend route guard and forbidden-state rendering.
- Minimum pass condition:
  - targeted backend, frontend, and contract tests pass.
- Required for done: yes.

### Integration

- Verify:
  - disabled users cannot call protected APIs using an existing cookie.
  - admin user list reflects lifecycle changes after mutation.
  - admin-route guards suppress protected queries for non-admin users.
- Minimum pass condition:
  - gateway API tests cover login, `me`, disable, re-enable, and self/last-admin guards; frontend route tests cover denied states for at least one child admin route.
- Required for done: yes.

### E2E / Operator Workflow

- Verify:
  - an admin can open `Users & Access`, disable and re-enable a PM in the fixture-backed dashboard flow.
  - a PM direct navigation to an admin route renders a permission-denied state.
  - the self-service `Account` route remains distinct from admin-managed user lifecycle routes.
- Minimum pass condition:
  - Playwright or equivalent dashboard test covers the main flows.
- Required for done: yes.

### Smoke / Deployment / Live Proof

- Verify:
  - optional live user-flow acceptance can exercise PM auth denial and account disable if local credentials are available.
- Minimum pass condition:
  - source and tests are enough for this spec; live proof is not required for merge unless release gating asks for it.
- Required for done: no.
- Environment-gated items:
  - live operator proof with real admin credentials is `blocked_by_environment` unless the local live acceptance environment is available.

## 6. Definition Of Done

- Source done means:
  - backend API, shared types, dedicated `Users & Access` route, denied-state UX, localized copy, and docs/harness updates are complete.
- Tested done means:
  - targeted backend, frontend, and contract tests pass.
- Live proven means:
  - a real dashboard session demonstrates disable, denied access, and re-enable with saved evidence.
- Still blocked if:
  - disabling users does not invalidate existing API access.
  - platform access lifecycle is still discoverable only by scanning a generic Admin page.
  - last-admin or self-lockout rules remain ambiguous.

## 7. Recommended Delivery Order

1. Define the dedicated `Users & Access` route and move current user/invite controls there without changing backend contracts.
2. Add backend account lifecycle endpoints and tests.
3. Add shared contracts and regenerate dashboard API types.
4. Add disable/re-enable and safe password-reset UI with confirmation modals.
5. Replace client redirect with explicit admin-route forbidden state across `/admin/*`.
6. Add project ownership warning or reassignment slice.

Parallel-safe items:

- copy and i18n updates can proceed alongside backend lifecycle tests.
- denied-state UI can proceed after the admin route model is fixed.

Must stay serial:

- lifecycle buttons must wait for typed backend endpoints.
- project reassignment must wait for the ownership spike decision.

Do not start until:

- maintainers confirm whether first slice permits project owner reassignment or only blocks risky disable.

Protocol / backlog updates required after each completed phase:

- update the issue or PR validation notes with current status and proof level: `source_only`, `tested`, or `live_proven`.

## 8. Ticketization

- Initiative: Dashboard operator UX hardening.
  - Epic: Dedicated `Users & Access` surface and lifecycle controls.
    - Story: Admin reaches platform access controls from a dedicated `Users & Access` route.
    - Story: Admin disables a platform user without deleting audit history.
    - Story: Admin re-enables a disabled platform user through an explicit recovery path.
    - Story: Admin sees safe password reset semantics.
    - Enabler: Shared account lifecycle API models.
    - Enabler: Auth dependency rejects disabled users after cookie issuance.
  - Epic: Explicit authorization and denied-state UX for admin routes.
    - Story: Non-admin users get a clear admin access denied page on any admin route.
    - Story: API 403 errors render actionable dashboard copy.
    - Enabler: Shared admin-route authorization guard.
  - Epic: Project access reassignment visibility.
    - Spike: Decide whether first slice reassigns project ownership or only blocks disable.

Suggested labels:

- `area:dashboard`
- `area:auth`
- `area:gateway`
- `type:feature`
- `type:security-hardening`
- `priority:high`

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - client-side role checks are UX only; backend authorization remains the security boundary.
- Secret handling:
  - password reset flows must not log or re-render secrets, and user-management surfaces must not weaken provider secret handling elsewhere in Admin.
- Workspace / filesystem boundaries:
  - project ownership reassignment may require runtime workspace/config review before implementation.
- Provider or network assumptions:
  - none for the core lifecycle work.
- Places people may overclaim completion:
  - claiming access revocation is done after login rejects disabled users while existing sessions still work.
  - claiming access discoverability is done after adding lifecycle endpoints but leaving them buried in a generic Admin page.
  - claiming denied-state UX is done while child admin routes still silently redirect.
- Docs that must change if behavior changes:
  - `web/DASHBOARD_UI_HARNESS.md` if a reusable forbidden-state or lifecycle-action pattern is introduced.
  - `docs/dashboard-api-contracts.md` if lifecycle endpoints are documented there.
