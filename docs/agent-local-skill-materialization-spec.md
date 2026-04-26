# Structural Spec: Grant-First Agent-Local Skill Materialization

Status note:

- The grant-first baseline, target-agent-first install flow, agent-local
  materialization, runtime local-copy execution, dashboard conflict surface,
  PM-editable installed local-copy flow, and governed local-copy proposal/apply
  path, and lazy backfill for legacy installed assignments are now implemented
  and validated on the current development branch as of April 21, 2026.
- Keep this document as the architecture/spec source for the remaining
  rollout proof and longer-lived local-copy lifecycle work, not as a claim
  that the baseline is still missing.

## 1. Summary

- Problem:
  - OpenHive now has the grant-first materialization baseline, PM-editable
    installed local copies, a governed local-copy proposal/apply path, and
    lazy backfill for older installs, but broader rollout proof is still
    incomplete.
  - Admin can still directly install skills through the same project skill API
    that PM uses.
  - Project-local draft -> evaluate -> promote remains template-oriented by
    design and still exists alongside the installed local-copy lane.
  - Longer-lived lifecycle and release-proof coverage still need more runtime
    evidence.
- Desired outcome:
  - Admin manages project extension authorization for PMs.
  - PM uses extensions as the project-facing abstraction, while installed skills remain the runtime activation lane.
  - PM assigns extension-managed runtime skills to a target agent, not to a role-specific config slot.
  - Installation materializes a working copy into the target agent runtime
    workspace.
  - Builtin and promoted project-local skills remain templates, not mutable
    execution sources.
  - PM edits and later agent self-evolution operate on the installed
    agent-local copy, with explicit provenance and conflict handling.
- Primary users/roles affected:
  - admin
  - PM
  - Keeper
  - Scout
  - maintainers shipping skill templates
- Assumptions:
  - OpenHive must remain scenario-agnostic.
  - Gateway stays LLM-free.
  - Runtime state must live under the configured runtime workspace rather than
    the public source tree.
  - Existing Keeper and Scout installed-skill execution must keep working until
    migration is complete.
- Non-goals:
  - full semantic three-way merge for upgraded local skill copies
  - live marketplace/network dependency during install
  - changing the governed draft -> evaluate -> promote flow for
    project-local templates
  - introducing a hidden parallel activation path outside installed-skill
    governance

## 2. Classification

- Goal:
  - Make installed skills a real agent-owned runtime asset rather than a
    config-only reference to a shared template.
- Initiative:
  - Unified agent skill governance, materialization, and evolution.
- Epic(s):
  - grant-first policy and agent-target API model
  - agent-local skill materialization and execution
  - operator conflict handling, migration, and release proof
- Existing backlog / issue / protocol references:
  - `docs/issue-drafts/agent-skill-governance-unification.md`
  - `docs/current-status.md`
  - `docs/release-acceptance-test-plan.md`
  - `docs/e2e-test-checklist.md`

Major item classification:

- story:
  - Admin grants PM install authority per target-agent role.
  - PM installs, upgrades, and removes skills on a concrete agent target.
  - PM resolves install conflicts when a target agent already owns a local
    skill copy.
- enabler:
  - materialize template skills into agent-local runtime directories
  - add provenance-rich installed-skill records
  - migrate execution lookup from template-first to agent-local-first
  - add deterministic migration for existing installed assignments
- bug:
  - current local-edit story still overclaims installed-skill ownership because
    post-install mutation flows remain centered on template lanes
- spike:
  - decide the minimum viable conflict-resolution model for local-copy upgrades

Implementation note:

- The PM-primary dashboard flow now lives under project extension operations
  and uses project-scoped extension authorization plus extension-managed local
  copy provenance.
- Direct skill install, upgrade, and remove APIs remain compatibility lanes for
  admin or internal use; PM must go through extension authorization.

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/gateway/api/projects.py`
  - `server/hive/agent/tools/keeper_tools.py`
  - `server/hive/skills/assignment_policy.py`
  - `server/hive/skills/registry.py`
  - `server/hive/agent/config.py`
  - `server/hive/runtime_workspace.py`
  - `server/hive/governance/change_control.py`
  - project and agent runtime workspace layout under `.runtime/`
- Dashboard:
  - project skill policy settings
  - project agent detail and skill-install flows
  - install conflict dialogs and agent-target selectors
- Shared contracts:
  - `packages/shared/api_types.py`
  - `packages/shared/api_types.ts`
  - dashboard OpenAPI sync
- Kubernetes/deploy:
  - no primary manifest change expected, but runtime workspace assumptions and
    persistence claims must stay accurate
- Docs/protocol:
  - `docs/current-status.md`
  - `docs/issue-drafts/agent-skill-governance-unification.md`
  - `docs/release-acceptance-test-plan.md`
  - `docs/e2e-test-checklist.md`
- Public surfaces:
  - none immediately, unless dashboard/operator docs later describe the new
    flow
- External dependencies / environment:
  - none required for implementation proof beyond existing backend/frontend
    validation harnesses

## 4. Scope Breakdown By Epic

### Epic: Grant-First Policy And Target-Agent Model

- Type: story + enabler
- Current status: `partially_done`
- Why it exists:
  - the current platform allows PM installs by default and still lets admin use
    the same install path, which weakens the intended governance model
- In scope:
  - change default grants so PM cannot install anything until explicitly
    authorized by admin
  - keep admin as policy owner
  - preserve explicit admin/system override lanes for exceptional installs
  - move API and UI semantics from `keeper|scout` target shape toward
    `target_agent_id`
  - keep role compatibility checks so Keeper/Scout differences remain enforced
- Out of scope:
  - removing role-aware compatibility metadata
  - changing extension-managed installed-skill activation in this slice
- Dependencies:
  - existing actor-aware policy baseline
  - project detail APIs that expose concrete agent identities
- Risks:
  - migration churn for existing role-based callers
  - accidental regression where admin loses emergency remediation powers
- Proof level required: `tested`
- Current truth / evidence already available:
  - actor-aware install grant policy exists
  - admin-only policy edit endpoint exists
  - install APIs still accept role-oriented targets and allow direct admin
    install execution
- Missing proof still required:
  - admin/project docs make the override-only admin install semantics explicit
  - PM install authority can optionally narrow beyond role-wide policy if the
    product later introduces per-PM grant granularity

#### Stories

##### Story: Admin grants PM install authority per target-agent role

- As a admin:
  - I want:
    - to define which skills a PM may install for compatible target agents
  - So that:
    - PM install rights are explicit and least-privilege by default
- Acceptance criteria:
  - new project defaults resolve PM install grants to `allow_any=false` and an
    empty allowlist for both Keeper and Scout-compatible targets
  - dashboard and API policy reads show those restrictive defaults
  - PM install attempts fail closed until admin updates the project skill
    policy
  - admin policy updates remain audited
- Proof level required:
  - `tested`
- Status:
  - `done`

##### Story: PM installs skills against a concrete target agent

- As a PM:
  - I want:
    - to choose one target agent and install a compatible skill there
  - So that:
    - Keeper and Scout share one operator mental model
- Acceptance criteria:
  - install, upgrade, and remove APIs accept or derive a concrete
    `target_agent_id`
  - UI lets PM select a concrete agent target rather than manually mapping role
    plus group fields
  - role compatibility is still enforced using the target agent's role
- Proof level required:
  - `tested`
- Status:
  - `done`

#### Enablers

##### Enabler: Narrow admin install behavior to explicit override semantics

- Purpose:
  - keep emergency admin powers without preserving a parallel day-to-day
    install path
- Why needed:
  - current behavior blurs "grant manager" and "installer"
- Done when:
  - product semantics and API docs clearly distinguish grant management from
    override install
  - audit entries show when an install occurred via override
- Likely files/surfaces:
  - `server/hive/gateway/api/projects.py`
  - `server/hive/skills/assignment_policy.py`
  - dashboard project settings docs
- Proof level required:
  - `tested`
- Status:
  - `partially_done`

#### Tasks

##### Task: Change new-project default PM grants to fail closed

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/gateway/project_service.py`
  - related policy tests
- Depends on:
  - none
- Done when:
  - new project config seeds PM grants with empty effective install rights
- Validation owner / lane:
  - backend unit/integration
- Current status:
  - `done`

##### Task: Add target-agent-first install API contract

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - `packages/shared/`
  - `server/hive/gateway/api/projects.py`
  - `web/src/lib/api.ts`
  - dashboard install pages
- Depends on:
  - agent identity data in project detail responses
- Done when:
  - frontend and backend share one typed target-agent contract
- Validation owner / lane:
  - shared contract + backend + frontend
- Current status:
  - `done`

### Epic: Agent-Local Skill Materialization And Execution

- Type: feature + enabler
- Current status: `partially_done`
- Why it exists:
  - current install mutates config only and still executes shared templates
    rather than agent-owned runtime copies
- In scope:
  - define agent-local runtime skill directories
  - copy builtin or promoted project-local templates into agent runtime space
  - record provenance for installed copies
  - update runtime resolution to prefer agent-local copy for installed skills
  - let PM edits and agent evolution target the local copy
- Out of scope:
  - multi-agent shared mutable skill directories
  - direct editing of builtin templates
  - live marketplace pull/install
- Dependencies:
  - runtime workspace conventions
  - skill registry layering
  - governed change/audit flows
- Risks:
  - path/layout churn across backend, sandbox, and tests
  - accidental execution fallback to templates after local copies drift
  - upgrade semantics may overwrite operator-edited files unless conflict rules
    are explicit
- Proof level required: `tested`
- Current truth / evidence already available:
  - runtime workspace support exists
  - project-local promoted skill templates already exist
  - installed-skill execution is already gated by explicit assignments
- Missing proof still required:
  - PM edit and governed evolution paths can safely target the local copy
  - rollout/backfill behavior is explicit for older installed assignments

#### Stories

##### Story: Install creates an agent-owned working copy

- As a PM:
  - I want:
    - installation to create a real runtime copy under the target agent
  - So that:
    - later edits and self-evolution change the agent's own version, not a
      shared template
- Acceptance criteria:
  - install of a builtin skill copies the selected template into the target
    agent runtime directory
  - install of a promoted project-local skill copies the promoted template into
    the target agent runtime directory
  - installed-skill metadata records origin template name, source, version, and
    local runtime path or runtime name
  - remove deletes or deactivates the local working copy according to the
    chosen retention policy, and execution is revoked
- Proof level required:
  - `tested`
- Status:
  - `done`

##### Story: Runtime executes installed local copies first

- As a target agent:
  - I want:
    - installed skills to resolve to my local working copy
  - So that:
    - my behavior is stable and isolated from later template changes
- Acceptance criteria:
  - a target agent with an installed local copy executes that copy even if the
    source template later changes
  - if a local copy is missing or corrupt, runtime fails loudly with a typed
    error instead of silently falling back to the template
  - builtin and project-local provenance remains visible in runtime events and
    audit payloads
- Proof level required:
  - `tested`
- Status:
  - `done`

##### Story: PM and governed evolution modify the local copy

- As a PM or governance workflow:
  - I want:
    - to edit the installed agent-local copy
  - So that:
    - the agent can evolve without mutating shared templates
- Acceptance criteria:
  - edit/update flows identify the local runtime skill copy as the mutation
    target
  - change control and audit payloads record that an agent-local skill copy was
    changed
  - builtin template updates do not overwrite locally evolved copies without an
    explicit reinstall or conflict flow
- Proof level required:
  - `tested`
- Status:
  - `done`

#### Enablers

##### Enabler: Define agent runtime skill directory layout

- Purpose:
  - give install, execution, and evolution one stable storage contract
- Why needed:
  - current runtime workspace conventions stop at project/group config and
    template roots
- Done when:
  - docs and code agree on the agent-local skill path layout under `.runtime/`
  - path helpers exist for Keeper and Scout targets
- Likely files/surfaces:
  - `server/hive/runtime_workspace.py`
  - `server/hive/agent/config.py`
  - runtime docs
- Proof level required:
  - `tested`
- Status:
  - `done`

##### Enabler: Add provenance-rich installed-skill record shape

- Purpose:
  - preserve both origin-template and local-copy metadata
- Why needed:
  - the current `{name, version, source}` record is too small for conflict
    handling and evolution safety
- Done when:
  - installed-skill assignment models capture origin, local runtime identity,
    install mode, and local state markers
- Likely files/surfaces:
  - `packages/shared/`
  - backend config normalization
  - project detail API serialization
- Proof level required:
  - `tested`
- Status:
  - `done`

#### Bugs

##### Bug: Install currently overclaims ownership semantics

- Expected:
  - "install" should create a target-agent-owned runtime artifact
- Actual:
  - current install only appends an assignment record to config and keeps
    execution bound to shared templates
- Repro / trigger:
  - install any builtin or promoted skill, then inspect the target agent
    runtime workspace and registry resolution path
- Likely root cause:
  - the initial unified governance slice optimized for assignment tracking,
    not materialization
- Fix direction:
  - add explicit materialization step and make execution fail closed if the
    local copy is absent
- Regression test needed:
  - yes
- Proof level required:
  - `tested`
- Status:
  - `superseded`

#### Spikes

##### Spike: Minimum viable reinstall and upgrade conflict model

- Unknown:
  - how far the first implementation should go beyond overwrite and rename
- Question to answer:
  - what is the smallest safe conflict model that supports operator-edited
    local copies without promising merge behavior the runtime cannot prove
- Timebox:
  - 1-2 engineering days
- Output expected:
  - recommended conflict options, metadata requirements, and UI wording
- Follow-up decision:
  - choose between `cancel`, `overwrite`, `rename`, and optional `fork`
    semantics for v1
- Exit criteria:
  - one approved conflict matrix for install, reinstall, and upgrade

#### Tasks

##### Task: Add agent-local materialize-on-install helper

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/agent/tools/keeper_tools.py`
  - `server/hive/runtime_workspace.py`
  - `server/hive/skills/registry.py`
- Depends on:
  - directory layout decision
- Done when:
  - install copies template files into the agent runtime path before persisting
    the installed assignment
- Validation owner / lane:
  - backend unit/integration
- Current status:
  - `done`

##### Task: Change skill resolution to agent-local-first for installed skills

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/agent/config.py`
  - `server/hive/skills/registry.py`
  - execution tests
- Depends on:
  - provenance-rich assignment metadata
- Done when:
  - installed skill execution resolves through the local copy and fails closed
    on missing local state
- Validation owner / lane:
  - backend acceptance/integration
- Current status:
  - `done`

### Epic: Operator Conflict Handling, Migration, And Release Proof

- Type: story + enabler + spike
- Current status: `partially_done`
- Why it exists:
  - the new model must be operable for existing projects and auditable when a
    skill name already exists on the target agent
- In scope:
  - migration path for current installed assignments
  - explicit conflict flows for same-name installs
  - dashboard visibility into template origin versus local copy state
  - acceptance, E2E, and smoke proof updates
- Out of scope:
  - bulk marketplace import flows
  - automatic semantic merges for local modifications
- Dependencies:
  - the two epics above
- Risks:
  - migration may silently create drift if old assignments are backfilled
    without fingerprinting
  - UI may overclaim "safe overwrite" without checking local modifications
- Proof level required: `tested`
- Current truth / evidence already available:
  - current dashboard can show installed skill assignments
  - acceptance and E2E lanes already prove draft/promote/install/execute and
    extension assignment loops
- Missing proof still required:
  - broader release proof for post-install local editing/evolution behavior

#### Stories

##### Story: PM receives a clear conflict choice when a local skill already exists

- As a PM:
  - I want:
    - the system to tell me whether reinstalling will overwrite, rename, or
      cancel
  - So that:
    - I do not lose local work by accident
- Acceptance criteria:
  - when the target agent already has the same runtime name, install returns a
    typed conflict response
  - dashboard shows the supported conflict actions with clear copy
  - overwrite is blocked or escalated when the local copy is dirty, according
    to the chosen v1 rules
- Proof level required:
  - `tested`
- Status:
  - `done`

##### Story: Existing installed assignments migrate safely

- As a maintainer:
  - I want:
    - current projects to keep working during rollout
  - So that:
    - the new model does not break live project workspaces
- Acceptance criteria:
  - old installed assignment records can be backfilled into agent-local copies
    deterministically
  - migration is idempotent
  - rollback instructions exist if migration proof fails
- Proof level required:
  - `tested`
- Status:
  - `done`

#### Enablers

##### Enabler: Add typed install conflict response model

- Purpose:
  - make overwrite and rename behavior explicit and testable
- Why needed:
  - string-only install errors are too weak for a dashboard conflict flow
- Done when:
  - API returns a typed conflict shape with supported actions and current local
    state
- Likely files/surfaces:
  - `packages/shared/`
  - `server/hive/gateway/api/projects.py`
  - dashboard install modal
- Proof level required:
  - `tested`
- Status:
  - `done`

##### Enabler: Expand release and E2E proof plan

- Purpose:
  - prevent future overclaims once install semantics change materially
- Why needed:
  - the current release plan validates install/execute, but not template
    materialization, local-edit persistence, or conflict behavior
- Done when:
  - docs and test plans explicitly cover agent-local copy creation, execution,
    and revoke behavior
- Likely files/surfaces:
  - `docs/release-acceptance-test-plan.md`
  - `docs/e2e-test-checklist.md`
  - Playwright and acceptance tests
- Proof level required:
  - `tested`
- Status:
  - `done`

#### Tasks

##### Task: Define migration command or lazy backfill strategy

- Owner type needed: backend
- Files/surfaces likely affected:
  - migration helpers
  - runtime bootstrap or install path
  - rollout docs
- Depends on:
  - final assignment metadata shape
- Done when:
  - one deterministic rollout approach is documented and covered by tests
- Validation owner / lane:
  - backend integration/acceptance
- Current status:
  - `done`

##### Task: Add dashboard conflict dialog and agent-local state visibility

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - `web/src/app/projects/**`
  - `web/src/lib/api.ts`
  - shared API types
- Depends on:
  - typed conflict response
- Done when:
  - PM can see origin template, local copy state, and supported conflict actions
- Validation owner / lane:
  - frontend unit + Playwright
- Current status:
  - `done`

## 5. Validation Plan

### Unit / Contract

- Verify:
  - policy defaults fail closed for PM
  - installed-skill metadata normalization supports origin and local-copy
    fields
  - conflict responses are typed and stable
- Minimum pass condition:
  - targeted backend policy tests and shared contract sync pass
- Required for done: yes

### Integration

- Verify:
  - install materializes a local copy into the target agent runtime directory
  - runtime executes local copy and does not silently fall back to templates
  - reinstall conflict paths return deterministic responses
  - migration or lazy backfill produces stable local copies for old installs
- Minimum pass condition:
  - backend integration tests cover Keeper and Scout install/upgrade/remove,
    local-copy resolution, and deny paths
- Required for done: yes

### E2E / Operator Workflow

- Verify:
  - admin grants PM rights
  - PM sees only installable skills allowed for the selected agent
  - PM installs to Keeper and Scout through one target-agent flow
  - conflict dialog appears on reinstall and the chosen resolution path is
    honored
  - remove or disable revokes runtime execution
- Minimum pass condition:
  - dashboard E2E plus backend acceptance cover the closed loop
- Required for done: yes

### Smoke / Deployment / Live Proof

- Verify:
  - release validation shows that installed agent-local copies survive runtime
    restarts and still execute from the local workspace
- Minimum pass condition:
  - release-oriented backend smoke and acceptance evidence is green locally
- Required for done: yes
- Environment-gated items:
  - none strictly require external network proof, but release lanes should still
    use the existing live-backend validation profile when available

Recommended narrow validation commands once implemented:

- `cd server && .venv/bin/python -m pytest tests/test_gateway/test_api_projects.py -q`
- `cd server && .venv/bin/python -m pytest tests/test_agent -q`
- `cd server && .venv/bin/python -m pytest tests/test_acceptance -q`
- `cd web && npm run test`
- `cd web && npm run build`
- `cd web && npm run test:e2e`
- `python3 scripts/validate.py quick`

## 6. Definition Of Done

- Source done means:
  - policy defaults, API contracts, runtime materialization, and dashboard flows
    all land with aligned docs
- Tested done means:
  - targeted backend, frontend, acceptance, and E2E coverage proves grant-first
    install authority, agent-local copy creation, conflict handling, and local
    execution
- Live proven means:
  - optional release smoke runs confirm the local-copy runtime model on a real
    backend process, with saved evidence if maintainers choose to collect it
- Still blocked if:
  - PM edit or governed self-evolution still bypass installed local copies
  - longer-lived rollout proof for legacy installs remains ambiguous

## 7. Recommended Delivery Order

1. Fail closed on PM default grants and narrow admin override semantics.
2. Introduce target-agent-first install contracts and dashboard selection flow.
3. Add agent-local runtime path helpers plus materialize-on-install backend
   behavior.
4. Switch execution resolution to installed local copies and fail closed on
   missing local state.
5. Add conflict handling, migration/backfill, and updated release proof docs.

Parallel-safe items:

- shared-contract preparation after backend target model is settled
- dashboard conflict UX once the typed conflict contract is stable
- docs updates that mirror locked implementation decisions

Must stay serial:

- local-copy execution resolution should not switch before materialize-on-install
  exists
- migration design should not finalize before the local metadata shape is fixed

Do not start until:

- maintainers confirm the minimum supported conflict action set for v1
- target-agent ID contract is accepted

Protocol / backlog updates required after each completed phase:

- `.artifacts/codex-run-state.md`
- `.artifacts/codex-verification-log.md`
- `.artifacts/codex-backlog-reconciliation.md`

## 8. Ticketization

- Initiative: Grant-first unified agent skill ownership
  - Epic: Grant-first policy and target-agent model
    - Story: Admin grants PM install authority per target-agent role
      - Task: Change new-project default PM grants to fail closed
      - Task: Narrow admin direct install to explicit override semantics
    - Story: PM installs skills against a concrete target agent
      - Task: Add target-agent-first install API contract
      - Task: Update dashboard install flow to use target agent selection
  - Epic: Agent-local skill materialization and execution
    - Story: Install creates an agent-owned working copy
      - Task: Add agent-local materialize-on-install helper
      - Task: Extend installed-skill metadata with origin and local-copy fields
    - Story: Runtime executes installed local copies first
      - Task: Change skill resolution to agent-local-first for installed skills
      - Task: Add fail-closed errors for missing local runtime copies
    - Story: PM and governed evolution modify the local copy
      - Task: Repoint evolution and change-control paths at agent-local copies
  - Epic: Operator conflict handling, migration, and release proof
    - Spike: Minimum viable reinstall and upgrade conflict model
    - Story: PM receives a clear conflict choice when a local skill already
      exists
      - Task: Add typed conflict response model
      - Task: Add dashboard conflict dialog and local-state visibility
    - Story: Existing installed assignments migrate safely
      - Task: Define migration command or lazy backfill strategy
      - Task: Add migration acceptance coverage

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - do not reintroduce shared mutable templates as the execution source once
    agent-local ownership is claimed
- Secret handling:
  - local-copy materialization must not copy live credentials into skill source
    trees or commit them into runtime-managed metadata
- Workspace / filesystem boundaries:
  - mutable agent-local copies must live under the runtime workspace, not the
    public repo source tree
  - builtin and promoted skill templates remain read-only inputs
- Provider or network assumptions:
  - none; install and execution proof should stay deterministic and local
- Places people may overclaim completion:
  - claiming "admin-managed PM grants" while PM defaults still allow install
  - claiming "skill installed to agent" while only config was updated
  - claiming "local evolution supported" while execution still reads the shared
    template
- Docs that must change if behavior changes:
  - `docs/current-status.md`
  - `docs/issue-drafts/agent-skill-governance-unification.md`
  - `docs/release-acceptance-test-plan.md`
  - `docs/e2e-test-checklist.md`
