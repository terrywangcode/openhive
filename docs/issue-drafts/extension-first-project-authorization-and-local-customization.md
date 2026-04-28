# Structural Spec: Extension-First PM Authorization And Project-Local Customization

> April 28, 2026 correction: PM-facing authorization is now user-level
> extension entitlement, not admin project-scoped authorization. Admin grants
> extension rights to PM users; PMs assign entitled extensions to their own
> Keeper/Scout targets. Sections below that mention project-scoped admin
> authorization are retained as historical draft context unless explicitly
> superseded by `docs/EXTENSIONS.md` and `docs/MARKETPLACE-API.md`.

Implementation follow-up for the current repo gaps:

- `docs/issue-drafts/extension-governance-boundary-hardening-implementation-spec.md`
- `docs/issue-drafts/extension-governance-boundary-hardening-implementation-checklist.md`
- `docs/issue-drafts/extension-governance-boundary-hardening-file-plan.md`

## 1. Summary

- Problem:
  - OpenHive now has a strong technical baseline for target-agent installs,
    extension assignment, agent-local materialized skill copies, and editable
    installed local copies, but the PM-facing product model is still centered on
    raw skill governance instead of extension authorization.
  - PM operators currently encounter internal implementation concepts such as
    actor-role skill grants, raw skill catalogs, and install-mode semantics in
    the main project settings flow.
  - The current PM experience can fail closed in a technically correct but
    product-confusing way: the dashboard shows an install form while the visible
    catalog is empty because PM install grants default to no allowed skills.
  - Admin workload does not scale if project-local installed copies require
    admin intervention for normal project-specific customization.
- Desired outcome:
  - Admin authorizes extensions for a project and optionally narrows which PMs
    and target kinds may use them.
  - PM sees only authorized extensions, not raw internal skill catalogs, and
    assigns those extensions to concrete project agent targets.
  - When an extension materializes installed skill copies into a project, PM may
    edit that project-local copy by default unless admin revokes that right.
  - Shared templates, global policies, source overrides, and cross-project asset
    promotion remain admin-controlled or explicitly delegated.
  - Existing installed-skill runtime semantics remain intact during migration,
    but PM-primary UI and API semantics become extension-first.
- Primary users/roles affected:
  - `admin`
  - `pm`
  - `system`
  - Keeper
  - Scout
  - future project agent types beyond Keeper and Scout
  - maintainers of builtin extensions and skill templates
- Assumptions:
  - Extension assignment remains the product-facing control point, while
    installed skills stay the runtime-facing activation lane.
  - Agent-local copy materialization and PM-editable local-copy support already
    exist and should be reused rather than reimplemented.
  - No first slice should break current runtime execution, extension assignment,
    or project detail APIs without a compatible migration path.
  - Project-local edits are safe by default when they do not mutate shared
    templates or bypass trust boundaries.
- Non-goals:
  - removing installed-skill internals from the runtime
  - redesigning the external marketplace service
  - adding organization-wide RBAC beyond project/operator scoped controls
  - implementing semantic merge for conflicting local-copy upgrades
  - proving cross-cluster or live marketplace flows beyond existing local and
    test harnesses in this slice

## 2. Classification

- Goal:
  - Make OpenHive extension authorization the PM-facing product model while
    preserving installed skills as the auditable runtime implementation detail.
- Initiative:
  - Extension-first project operations and project-local customization.
- Epic(s):
  - extension authorization and PM permission model
  - PM extension-first dashboard and assignment UX
  - compatibility bridge between extension assignments and installed local copies
  - migration, docs, and validation hardening
- Existing backlog / issue / protocol references:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `docs/curated-starter-extensions-spec.md`
  - `docs/agent-local-skill-materialization-spec.md`
  - `docs/issue-drafts/agent-skill-governance-unification.md`
  - `docs/issue-drafts/skill-governance-and-validation-gaps.md`
  - `docs/release-acceptance-test-plan.md`

Major item classification:

- story:
  - admin authorizes extensions for PM use within a project
  - PM assigns authorized extensions to concrete project agent targets
  - PM customizes installed project-local copies by default
- enabler:
  - new authorization contract and policy evaluation path
  - compatibility bridge between extension assignment and installed-skill state
  - dashboard refactor that moves PM-primary actions away from raw skill governance
- bug:
  - PM-facing install surfaces currently present internal skill catalogs and
    misleading empty-state behavior rather than the intended extension model
- spike:
  - decide the narrowest reusable target-kind contract for future non-Keeper /
    non-Scout project agents without overbuilding today

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/gateway/api/extensions.py`
  - `server/hive/gateway/api/projects.py`
  - `server/hive/extensions/activation.py`
  - `server/hive/extensions/hub.py`
  - `server/hive/extensions/policy.py`
  - `server/hive/skills/assignment_policy.py`
  - `server/hive/skills/materialization.py`
  - `server/hive/gateway/project_service.py`
  - project runtime workspace data under `.runtime/projects/`
- Dashboard:
  - `web/src/app/extensions/**`
  - `web/src/app/projects/[id]/settings/**`
  - shared dashboard components for assignment and local-copy editing
  - PM/operator copy in `web/src/lib/i18n/dashboard-module-catalogs.ts`
- Shared contracts:
  - `packages/shared/api_types.py`
  - `packages/shared/api_types.ts`
  - generated dashboard OpenAPI sync
- Kubernetes/deploy:
  - no primary manifest change expected
- Docs/protocol:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `docs/agent-local-skill-materialization-spec.md`
  - `docs/release-acceptance-test-plan.md`
  - `docs/DEVELOPMENT.md` if validation steps change
- Public surfaces:
  - extension hub and project settings operator wording
  - any public docs that describe PM install/customization rights
- External dependencies / environment:
  - none required for core implementation beyond current backend/frontend test
    harnesses

## 4. Scope Breakdown By Epic

### Epic: Extension Authorization And PM Permission Model

- Type: story + enabler
- Current status: `open`
- Why it exists:
  - current PM install authority is modeled as raw skill allowlists, not as
    extension authorization and project-local operation rights
- In scope:
  - define one extension-authorization model scoped to project and optionally
    PM identity
  - make authorization the PM-facing source of truth for what may be installed
  - define revocable PM rights for project-local copy editing, version pinning,
    and upgrade actions
  - preserve admin-only authority for shared-template mutation, source override,
    and cross-project promotion
  - keep extension assignment and installed-skill activation auditable
- Out of scope:
  - cross-org marketplace publisher permissions
  - fine-grained per-file ACLs within one local skill copy
  - replacing session/auth identity models
- Dependencies:
  - current extension install/enable/assign baseline
  - current agent-local materialization baseline
  - project/user identity available through dashboard auth
- Risks:
  - overloading extension authorization with low-level runtime policy concerns
  - breaking current skill-grant consumers before the replacement UI is ready
  - accidental privilege escalation if PM edit rights are not cleanly separated
    from shared-template rights
- Proof level required: `tested`
- Current truth / evidence already available:
  - extension install/enable/assign flows exist
  - installed local copies can be edited through the project API
  - PM and admin are already distinguished in dashboard auth and policy reads
- Missing proof still required:
  - PM-facing extension authorization contract exists and is enforced
  - revocable PM local-copy edit rights are represented in API, UI, and audit
    payloads

#### Stories

##### Story: Admin authorizes an extension for project PM use

- As a admin:
  - I want:
    - to authorize one extension for a project and optionally narrow who may
      assign or customize it
  - So that:
    - PM-facing install behavior is explicit, least-surprise, and revocable
- Acceptance criteria:
  - the backend stores or derives an extension authorization record that is
    distinct from the installed-extension record and the concrete assignment row
  - authorization can express at least these booleans per project extension:
    `can_assign`, `can_edit_local_copy`, `can_pin_version`,
    `can_upgrade_version`, `can_override_source`, `can_promote_shared`
  - authorization can be scoped to the project and designed to optionally
    narrow later to one PM identity without breaking the initial contract
  - admin updates are audited with project, extension, actor, and changed-rights
    metadata
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: PM sees only authorized extensions for the current project

- As a PM:
  - I want:
    - to browse only extensions I can actually use in the project
  - So that:
    - I do not have to reason about hidden skill-grant filters or internal
      governance vocabulary
- Acceptance criteria:
  - one project-scoped authorized-extension API returns only extensions visible
    to the current operator under the current project
  - PM-facing UI no longer depends on the raw project skill catalog as the main
    install source
  - empty-state behavior explains missing authorization rather than implying no
    compatible skill exists globally
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: Admin can revoke PM project-local customization rights

- As a admin:
  - I want:
    - PM to edit project-local copies by default, but I can revoke that right
      per project extension when needed
  - So that:
    - scale-friendly PM autonomy and least-privilege governance coexist
- Acceptance criteria:
  - default authorization behavior for project-local operations grants PM
    `can_edit_local_copy=true`, `can_pin_version=true`, and
    `can_upgrade_version=true`
  - admin can revoke any of those rights without disabling assignment entirely
  - PM UI disables or hides corresponding actions when the right is revoked
  - audit payloads distinguish denied local-copy customization from denied
    extension assignment
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Add extension-authorization contract and persistence shape

- Purpose:
  - provide one durable contract for PM-visible extension rights
- Why needed:
  - current installed-extension and assignment rows do not represent project-
    scoped PM rights
- Done when:
  - shared contracts define authorization payloads and responses
  - backend can list, create/update, and revoke authorizations
  - migration path from implicit defaults is explicit
- Likely files/surfaces:
  - `packages/shared/api_types.*`
  - `server/hive/gateway/api/extensions.py`
  - extension state or DB-backed governance storage
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Separate product-facing authorization from runtime-facing skill policy

- Purpose:
  - keep extension authorization as the PM abstraction while preserving
    installed-skill governance internally
- Why needed:
  - current project skill policy combines PM product semantics with low-level
    runtime activation concerns
- Done when:
  - PM-primary surfaces consume extension authorization
  - raw skill-grant policy remains available only where still needed for admin
    or compatibility flows
- Likely files/surfaces:
  - `server/hive/gateway/api/projects.py`
  - `server/hive/skills/assignment_policy.py`
  - PM/admin dashboard settings surfaces
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Bugs

##### Bug: PM-facing install flow uses a misleading skill-catalog empty state

- Expected:
  - PM should understand whether an extension is unavailable because it is not
    authorized, not assigned to the project, or not compatible with the target
- Actual:
  - PM sees a raw skill install panel that can show
    "No compatible skills are currently visible for this target" even when
    compatible runtime skills exist but policy filtered them away
- Repro / trigger:
  - log in as PM on a project whose PM grants fail closed by default and open
    the project skill governance install section
- Likely root cause:
  - the PM surface is built from `skills/catalog` and actor-role grant filters
    rather than project-scoped extension authorization
- Fix direction:
  - replace PM-primary install source with authorized extensions and add an
    explicit authorization-aware empty state
- Regression test needed:
  - yes
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Define shared API types for extension authorization

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - `packages/shared/api_types.py`
  - `packages/shared/api_types.ts`
  - generated OpenAPI sync
- Depends on:
  - authorization field decisions
- Done when:
  - backend and frontend share typed authorization requests and responses
- Validation owner / lane:
  - shared contract + backend + frontend

##### Task: Add backend project-scoped authorization endpoints

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/gateway/api/extensions.py`
  - extension governance storage/service layer
- Depends on:
  - shared contract task
- Done when:
  - admin can read/update authorization state and PM can read authorized items
- Validation owner / lane:
  - backend unit/integration

##### Task: Seed sensible default PM local-copy rights

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/gateway/project_service.py`
  - any default authorization bootstrap path
- Depends on:
  - authorization storage/model
- Done when:
  - new and migrated projects have explicit PM local-copy rights defaults
- Validation owner / lane:
  - backend unit/integration

### Epic: PM Extension-First Dashboard And Assignment UX

- Type: story + enabler + bug
- Current status: `open`
- Why it exists:
  - PM-primary UI is currently skill-first and mixes install, policy, and local
    edit concerns on one advanced settings page
- In scope:
  - add a PM-friendly project extension surface driven by authorized extensions
  - let PM assign an authorized extension to Keeper, Scout, or another concrete
    project agent target
  - move project-local copy editing behind extension assignment details or a
    similarly product-facing workflow
  - keep a narrower advanced/admin skill governance surface for debugging,
    back-compat, or emergency operations
- Out of scope:
  - a full design-system rewrite of all dashboard surfaces
  - removing the global extension hub in the first slice
- Dependencies:
  - authorization API
  - current target-agent identity data in project detail responses
  - extension assignment baseline
- Risks:
  - duplicate PM entry points if the old skill-governance surface stays equally
    prominent
  - regression where local-copy editing becomes harder to discover than today
- Proof level required: `tested`
- Current truth / evidence already available:
  - extension detail pages already support install, enable, and assign
  - project settings already support target-agent selection and local-copy edit
    APIs
- Missing proof still required:
  - PM can complete the normal install/customize workflow without using the raw
    skill-governance page
  - admin-only affordances stay available without confusing PM users

#### Stories

##### Story: PM assigns an authorized extension to a concrete target agent

- As a PM:
  - I want:
    - to pick Keeper, one Scout, or another project agent and install an
      authorized extension there
  - So that:
    - extension rollout matches project needs without understanding skill
      internals
- Acceptance criteria:
  - PM UI exposes a project-scoped extension list or detail action with a
    concrete target-agent selector
  - assignment actions use concrete `target_agent_id` semantics, not only
    Keeper/Scout role labels
  - runtime effect remains visible through installed-skill state and target
    assignment summaries
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: PM customizes the project's installed copy from the extension flow

- As a PM:
  - I want:
    - to edit the project-local installed copy created by assignment
  - So that:
    - I can tune project behavior without involving admin for normal local
      changes
- Acceptance criteria:
  - extension assignment detail or equivalent UI links to the local-copy editor
    for the installed runtime copy
  - PM may edit content only when `can_edit_local_copy=true`
  - UI language frames this as project customization rather than admin-style
    override semantics
  - local-copy state remains visible, including dirty / clean / missing markers
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: PM manages project-local version pin and upgrade actions

- As a PM:
  - I want:
    - to pin or upgrade the version of a project-local installed copy when
      authorized
  - So that:
    - the project can stabilize on known-good behavior without admin bottlenecks
- Acceptance criteria:
  - PM may pin or upgrade when the authorization allows it
  - PM may not change source or use high-risk override lanes unless explicitly
    authorized
  - conflict UI remains typed and explicit when a local copy is dirty or a
    reinstall would overwrite local changes
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Refactor PM-primary install UI away from raw skill governance

- Purpose:
  - align PM product flow to extensions while preserving advanced internals
- Why needed:
  - current project settings mix PM product actions with internal skill-policy
    and conflict-management controls
- Done when:
  - PM-primary navigation points to an extension-first workflow
  - advanced skill governance is demoted, hidden for PM, or clearly labeled as
    internal/admin
- Likely files/surfaces:
  - `web/src/app/projects/[id]/settings/project-skill-governance-section.tsx`
  - `web/src/app/extensions/**`
  - project detail / project navigation components
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Reframe dashboard copy around project customization

- Purpose:
  - remove confusing “override install” language from normal PM actions
- Why needed:
  - PM project-local edits are a standard workflow, not an exceptional admin
    override
- Done when:
  - UI copy distinguishes project-local customization from high-privilege
    source/policy overrides
  - empty states explain authorization and target compatibility clearly
- Likely files/surfaces:
  - `web/src/lib/i18n/dashboard-module-catalogs.ts`
  - related tests
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Bugs

##### Bug: PM must use an internal skill-governance page for common project operations

- Expected:
  - PM should use extension-oriented project operations for install and
    customization
- Actual:
  - normal PM work currently routes through `project-skill-governance` settings,
    a page built around internal skill catalogs, grants, and override modes
- Repro / trigger:
  - attempt to install or customize project behavior as PM from project settings
- Likely root cause:
  - extension and skill surfaces evolved separately, and PM product flows never
    fully moved onto the extension-first model
- Fix direction:
  - create or promote a project extension operations surface and demote raw
    skill governance to advanced/admin usage
- Regression test needed:
  - yes
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Add project-scoped authorized-extension dashboard view

- Owner type needed: frontend
- Files/surfaces likely affected:
  - `web/src/app/projects/[id]/...`
  - `web/src/components/extension-hub.tsx`
  - project navigation and settings surfaces
- Depends on:
  - authorization API
- Done when:
  - PM can browse authorized extensions in-project without entering raw skill
    governance
- Validation owner / lane:
  - frontend unit + build + e2e

##### Task: Wire target-agent assignment actions into PM extension flow

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - `web/src/app/extensions/**`
  - `web/src/lib/api.ts`
  - `server/hive/gateway/api/extensions.py`
- Depends on:
  - authorization API
  - target-agent selector reuse
- Done when:
  - PM can assign authorized extensions to concrete project agents
- Validation owner / lane:
  - backend + frontend + e2e

##### Task: Move local-copy edit entry point under assignment details

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - `web/src/app/projects/[id]/settings/**`
  - `web/src/app/extensions/[extensionId]/**`
  - `server/hive/gateway/api/projects.py`
- Depends on:
  - authorization rights in assignment payloads
- Done when:
  - PM can open and save project-local copy edits from the extension assignment
    context
- Validation owner / lane:
  - backend + frontend

### Epic: Compatibility Bridge Between Extension Assignments And Installed Local Copies

- Type: enabler + story + spike
- Current status: `partially_done`
- Why it exists:
  - extension assignment already materializes installed-skill state for starter
    extensions, but PM-primary product semantics and future agent-target support
    need a more general bridge
- In scope:
  - make extension assignment the stable product entry while preserving
    installed-skill runtime execution
  - ensure assignment summaries expose enough local-copy metadata for PM
    customization and version actions
  - support concrete target-agent identities without hardcoding only Keeper and
    Scout product labels into the backend contract
  - define how old direct skill-install APIs remain available during migration
- Out of scope:
  - removing installed-skill records from runtime config
  - introducing arbitrary agent classes beyond current runtime capabilities
- Dependencies:
  - extension assignment baseline
  - project detail agent identity contract
  - materialized local-copy metadata
- Risks:
  - ambiguous provenance if assignment payloads do not identify derived local
    copies cleanly
  - accidental duplication between direct skill installs and extension-derived
    installs
- Proof level required: `tested`
- Current truth / evidence already available:
  - starter extension assignment already materializes installed-skill entries
  - installed assignments already capture local path and local state
- Missing proof still required:
  - one stable PM-facing summary ties extension assignments to local-copy state
  - compatibility bridge rules are explicit for direct skill-install APIs

#### Stories

##### Story: Extension assignment exposes project-local runtime copy metadata

- As a PM or dashboard client:
  - I want:
    - assignment responses to identify the installed local copy created for the
      target
  - So that:
    - customization, pin, upgrade, and audit flows can be driven from extension
      context without guessing through raw skill lists
- Acceptance criteria:
  - assignment detail or related project APIs expose the local-copy metadata
    needed to open the installed-copy editor
  - provenance remains explicit when one extension materializes multiple skills
  - disable or unassign flows preserve auditability of derived local-copy state
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: Direct skill-install compatibility stays available during migration

- As a maintainer:
  - I want:
    - existing internal or advanced direct skill-install APIs to remain usable
      while PM-primary flows migrate to extensions
  - So that:
    - implementation can proceed incrementally without breaking runtime or test
      coverage
- Acceptance criteria:
  - direct skill-install APIs remain functional for advanced/admin/internal use
    during the migration slice
  - docs clearly mark them as advanced or compatibility surfaces, not the PM
    product model
  - no silent conflict exists where PM can bypass extension authorization by
    falling back to the old direct skill path
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Add project-target taxonomy that can extend beyond Keeper and Scout

- Purpose:
  - prevent the new PM-facing model from hardcoding role labels where concrete
    agent targets are the real abstraction
- Why needed:
  - the product direction already points toward future project agent types
- Done when:
  - backend and frontend contracts can express concrete `target_agent_id` and a
    stable displayable target kind / role
  - Keeper and Scout remain first-class but not exclusive assumptions
- Likely files/surfaces:
  - project detail payloads
  - assignment requests/responses
  - extension/project dashboard components
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Spikes

##### Spike: Decide the narrowest reusable target-kind contract for future agent types

- Unknown:
  - whether the next product slice needs only display-oriented target kinds or
    stronger target capability metadata
- Question to answer:
  - what is the smallest contract that supports Keeper, Scout, and one future
    project agent type without reopening API shapes immediately
- Timebox:
  - 0.5 to 1 day
- Output expected:
  - one short decision note with the selected target-kind schema and examples
- Follow-up decision:
  - either freeze a minimal `target_kind` + `agent_role` contract or defer
    broader generalization until a concrete new agent type lands
- Exit criteria:
  - backend and frontend owners can implement target selectors without guesswork

#### Tasks

##### Task: Extend assignment/project detail payloads with extension-to-local-copy links

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - `packages/shared/api_types.*`
  - `server/hive/gateway/api/extensions.py`
  - `server/hive/gateway/api/projects.py`
  - extension/project dashboard consumers
- Depends on:
  - authorization contract
- Done when:
  - PM can navigate from extension assignment to derived local-copy metadata
- Validation owner / lane:
  - shared contract + backend + frontend

##### Task: Lock down PM access to direct skill-install compatibility lanes

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/gateway/api/projects.py`
  - `server/hive/skills/assignment_policy.py`
- Depends on:
  - authorization enforcement decisions
- Done when:
  - PM cannot use old direct skill paths to bypass extension authorization
- Validation owner / lane:
  - backend integration

### Epic: Migration, Documentation, And Validation Hardening

- Type: enabler
- Current status: `open`
- Why it exists:
  - product semantics, docs, and tests still describe or emphasize skill-first
    PM operations
- In scope:
  - update docs to reflect extension-first PM flows and PM-editable project-local
    copies
  - add regression coverage for PM authorization, assignment, and customization
  - keep acceptance plans explicit about what is implemented versus what remains
    advanced/admin-only
- Out of scope:
  - claiming live marketplace proof that does not exist
- Dependencies:
  - implementation of at least one PM path and one admin path
- Risks:
  - overclaiming that skill governance is removed rather than re-scoped
  - stale docs causing future sessions to reopen settled abstractions
- Proof level required: `tested`
- Current truth / evidence already available:
  - release plan already covers starter extension activation and local-copy edit
    paths separately
- Missing proof still required:
  - one acceptance story covers admin authorization -> PM assignment -> PM local
    customization end to end
  - docs and prompts clearly tell future Codex sessions which abstraction to use

#### Enablers

##### Enabler: Update repo docs to make PM extension-first model canonical

- Purpose:
  - prevent future contributors from reinforcing the old PM skill-first model
- Why needed:
  - several docs still describe PM install rights in raw skill-grant terms
- Done when:
  - extension docs, marketplace docs, and issue-shaping docs agree on the new
    PM model
  - advanced/admin skill-governance surfaces are explicitly labeled as such
- Likely files/surfaces:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `docs/agent-local-skill-materialization-spec.md`
- Proof level required:
  - `source_only`
- Status:
  - `open`

##### Enabler: Add end-to-end acceptance coverage for admin authorize -> PM customize

- Purpose:
  - prove the new product model closes the current usability gap
- Why needed:
  - today extension assignment and PM local-copy edit are validated in separate
    conceptual lanes
- Done when:
  - acceptance or E2E tests cover one realistic admin authorization and PM
    customization flow
- Likely files/surfaces:
  - `server/tests/`
  - `web/e2e/`
  - `docs/release-acceptance-test-plan.md`
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Add regression tests for PM authorization empty-state and deny paths

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - backend extension/project API tests
  - frontend unit tests for PM empty states
  - relevant e2e spec
- Depends on:
  - authorization UI/API implementation
- Done when:
  - PM sees clear authorization-aware messaging and denied actions fail closed
- Validation owner / lane:
  - backend + frontend + e2e

##### Task: Add acceptance coverage for project-local customization via extension flow

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - acceptance/backend tests
  - web e2e spec
  - release acceptance plan docs
- Depends on:
  - assignment-to-local-copy metadata bridge
- Done when:
  - one flow proves admin authorization, PM assignment, PM edit, and runtime
    use of the edited local copy
- Validation owner / lane:
  - backend + frontend + acceptance

## 5. Validation Plan

### Unit / Contract

- Verify:
  - extension authorization contract serialization, default-rights seeding,
    permission evaluation, and target-kind parsing
- Minimum pass condition:
  - targeted backend tests prove authorization read/write and deny paths;
    shared contract generation remains aligned across Python and TypeScript
- Required for done: yes

### Integration

- Verify:
  - PM-visible authorized extension listing, assignment to a concrete target,
    revocable local-copy edit rights, and compatibility bridge to derived local
    copies
- Minimum pass condition:
  - backend integration tests cover admin authorize -> PM assign -> PM edit or
    PM deny depending on rights
- Required for done: yes

### E2E / Operator Workflow

- Verify:
  - dashboard PM flow no longer depends on raw skill catalog for the main install
    path and clearly surfaces authorization state
- Minimum pass condition:
  - one Playwright or equivalent dashboard workflow covers admin-side
    authorization and PM-side project operations
- Required for done: yes

### Smoke / Deployment / Live Proof

- Verify:
  - no new live-environment proof is required beyond deterministic local
    backend/frontend validation for this design slice
- Minimum pass condition:
  - local deterministic validation passes and docs do not overclaim external
    marketplace or cluster proof
- Required for done: no
- Environment-gated items:
  - any future proof that PM-specific auth/authorization survives a real
    multi-user deployment remains `blocked_by_environment` unless real evidence
    is saved

## 6. Definition Of Done

- Source done means:
  - PM-facing extension authorization, assignment, and project-local
    customization flows are implemented and documented, with compatibility paths
    explicitly labeled
- Tested done means:
  - targeted backend tests, shared contract validation, frontend tests/build,
    and at least one PM/operator workflow test pass
- Live proven means:
  - not required for this slice; if later attempted, it must use a real auth
    deployment and saved operator evidence
- Still blocked if:
  - PM can still bypass extension authorization through an old direct skill path
  - PM local-copy rights are not revocable by admin
  - docs still present raw skill governance as the normal PM abstraction

## 7. Recommended Delivery Order

1. Define the extension-authorization contract and default PM local-copy rights.
2. Add backend authorization endpoints and enforce them against PM-facing
   assignment/customization actions.
3. Build the PM project-scoped authorized-extension UI and explicit empty/deny
   states.
4. Bridge extension assignments to local-copy metadata and move the PM edit
   entry point into extension context.
5. Lock down or relabel direct skill-install compatibility lanes.
6. Update docs and add end-to-end regression coverage.

Parallel-safe items:

- shared contract authoring and docs planning once the authorization field set
  is decided
- frontend copy updates while backend authorization storage is being built
- target-kind spike alongside backend endpoint scaffolding

Must stay serial:

- authorization contract before frontend PM flow migration
- enforcement before any claim that PM extension-first behavior is complete
- compatibility-lane lockdown before deprecating PM dependence on raw skill
  governance

Do not start until:

- the team agrees that PM project-local edits are default-allowed and admin-
  revocable
- the target-kind contract is narrowed enough to avoid reopening API shapes mid-
  slice

Protocol / backlog updates required after each completed phase:

- `.artifacts/codex-run-state.md`
- `.artifacts/codex-verification-log.md`
- `.artifacts/codex-backlog-reconciliation.md`

## 8. Ticketization

- Initiative: Extension-first project operations and project-local customization
  - Epic: Extension authorization and PM permission model
    - Story: Admin authorizes an extension for project PM use
      - Task: Define shared API types for extension authorization
      - Task: Add backend project-scoped authorization endpoints
      - Task: Seed sensible default PM local-copy rights
    - Story: PM sees only authorized extensions for the current project
      - Task: Add PM-facing authorized-extension listing API and dashboard view
    - Story: Admin can revoke PM project-local customization rights
      - Task: Enforce rights on edit, pin, and upgrade paths
  - Epic: PM extension-first dashboard and assignment UX
    - Story: PM assigns an authorized extension to a concrete target agent
      - Task: Wire target-agent assignment actions into PM extension flow
    - Story: PM customizes the project's installed copy from the extension flow
      - Task: Move local-copy edit entry point under assignment details
    - Bug: PM must use an internal skill-governance page for common project operations
      - Task: Demote or relabel raw skill-governance surface for PM users
  - Epic: Compatibility bridge between extension assignments and installed local copies
    - Story: Extension assignment exposes project-local runtime copy metadata
      - Task: Extend assignment/project detail payloads with extension-to-local-copy links
    - Story: Direct skill-install compatibility stays available during migration
      - Task: Lock down PM access to direct skill-install compatibility lanes
    - Spike: Decide the narrowest reusable target-kind contract for future agent types
  - Epic: Migration, documentation, and validation hardening
    - Enabler: Update repo docs to make PM extension-first model canonical
      - Task: Update extension and marketplace docs
    - Enabler: Add end-to-end acceptance coverage for admin authorize -> PM customize
      - Task: Add regression tests for PM authorization empty states and deny paths
      - Task: Add acceptance coverage for project-local customization via extension flow

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - do not conflate project-local copy editing with permission to mutate shared
    builtin or promoted templates
  - do not let PM-facing extension authorization bypass extension trust-tier,
    enablement, or assignment policy checks
- Secret handling:
  - local-copy editing must not expose real secrets in editable content,
    previews, tests, or audit payloads
- Workspace / filesystem boundaries:
  - project-local edits must stay under the runtime workspace and must not write
    back into versioned builtin template directories
- Provider or network assumptions:
  - none required for this slice; avoid adding network-dependent proof to a
    local product/governance refactor
- Places people may overclaim completion:
  - saying “skills are replaced by extensions” rather than “extensions are the
    PM-facing abstraction and skills remain the runtime lane”
  - saying PM install behavior is done before direct skill-install bypass paths
    are closed or clearly restricted
  - saying future generic agent support is done before the target-kind contract
    is validated against a real new agent type
- Docs that must change if behavior changes:
  - `docs/EXTENSIONS.md`
  - `docs/MARKETPLACE.md`
  - `docs/MARKETPLACE-API.md`
  - `docs/agent-local-skill-materialization-spec.md`
  - `docs/release-acceptance-test-plan.md`
