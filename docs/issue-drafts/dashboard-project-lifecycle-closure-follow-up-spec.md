# Structural Spec: Dashboard Project Lifecycle Closure Follow-Up

## 1. Summary

- Problem:
  - the lifecycle hardening workstream has already removed misleading Projects filters and added archived read-only workspace views, but the archive flow still does not close the operator loop cleanly.
  - Admin maintenance still returns raw archived IDs with no direct inspect or audit affordance.
  - archived project discoverability after archival is still an explicit product decision rather than a resolved contract-backed surface.
- Desired outcome:
  - after archiving orphaned projects, admins get an actionable trace path into archived inspection or audit, and any future archived-project discoverability work is shaped as a deliberate follow-up instead of accidental scope drift.
- Status note:
  - misleading paused and archived Projects filters were already removed by commit `72aaa7d`, so truthful active-only Projects is the current baseline rather than an open gap.
  - archived project detail/settings read-only rendering already landed in commit `35ec764`.
  - this follow-up spec only covers the remaining operator loop and product-decision gaps that stay open after those completed slices.
- Primary users/roles affected:
  - admins performing orphaned-project cleanup
  - maintainers shaping the remaining lifecycle backlog
  - PMs only insofar as archived projects must stay truthfully non-active
- Assumptions:
  - active-only Projects is currently the truthful production behavior after commit `72aaa7d`.
  - archived project read-only routes are already implemented in the dashboard after commit `35ec764`.
  - archive traceability should work even if archived projects no longer have runtime config files.
- Non-goals:
  - reopening the removed Projects archived/paused filters without a new approved backend contract.
  - implementing project restore.
  - redesigning Admin information architecture broadly.

## 2. Classification

- Goal:
  - close the lifecycle operator loop after archival without reopening already-completed slices.
- Initiative:
  - dashboard operator UX hardening.
- Epic(s):
  - Epic A: admin archive-result trace links.
  - Epic B: archived project discoverability decision follow-up.
- Existing backlog / issue / protocol references:
  - source working-tree draft: `docs/issue-drafts/dashboard-project-lifecycle-visibility-spec.md`.
  - source working-tree companion: `docs/issue-drafts/dashboard-admin-access-lifecycle-spec.md`.
  - completed ledger entries for `72aaa7d` and `35ec764` in `.artifacts/dashboard-admin-ux-hardening-ledger.md`.
  - companion enforcement draft: `docs/issue-drafts/dashboard-archived-project-read-only-enforcement-spec.md`.

For each major item, classify as one of:

- story
- enabler
- bug
- spike

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/gateway/api/admin.py`
  - possibly `server/hive/gateway/api/projects.py` only if archived discoverability contracts expand
- Dashboard:
  - `web/src/app/admin/admin-client-page.tsx`
  - `web/src/app/admin/admin-client-page.test.tsx`
  - `web/src/app/audit/page.tsx` if new archive-targeted linking/filter affordances are needed
  - `web/src/components/project-operations-table.tsx` only if a future archived-row surface is approved
- Shared contracts:
  - `packages/shared/api_types.py` if archive responses become structured
- Kubernetes/deploy:
  - none expected
- Docs/protocol:
  - `docs/dashboard-api-contracts.md`
  - `.artifacts/dashboard-admin-ux-hardening-ledger.md`
- Public surfaces:
  - none expected
- External dependencies / environment:
  - none

## 4. Scope Breakdown By Epic

### Epic A: Admin archive-result trace links

- Type:
  - feature epic.
- Current status: `open`
- Why it exists:
  - archived inspection routes now exist, but the Admin maintenance result notice still strands operators with raw IDs and no structured next action.
- In scope:
  - turn archive result notices into actionable inspection/audit entry points.
  - replace long comma-separated notices with structured, wrap-safe result treatment.
  - show skipped project reasons when the backend can provide them.
- Out of scope:
  - generic Admin page redesign.
  - bulk archive undo.
- Dependencies:
  - archived inspection routes are already available.
  - may require backend archive response expansion.
- Risks:
  - linking to a broad platform audit list without a stable filter may create noisy, low-signal operator flows.
  - long archived ID lists can still overflow if only lightly restyled.
- Proof level required: `tested`
- Current truth / evidence already available:
  - `archive_orphaned_projects` already writes a platform `AgentChange` row with archived/skipped IDs in `diff_content`.
  - Admin maintenance currently shows only flat success text built from joined ID strings.
- Missing proof still required:
  - deterministic UI proof that archive completion leads to a useful next action.

#### Stories

##### Story: Admin archive results point directly to archived inspection and audit

- As an admin:
  - I want archive results to open the archived project or the matching platform audit trail directly.
- So that:
  - I can verify the archival outcome without manually copying IDs into other surfaces.
- Acceptance criteria:
  - archive success notice renders structured results instead of one long comma-separated string.
  - each archived project row in the notice offers an `Inspect archived project` action linking to `/projects/{id}`.
  - the result notice offers a platform audit action scoped as tightly as the current contracts allow.
  - if the backend can identify the exact archive audit row, the UI links directly to it; otherwise the spec must explicitly define the narrower fallback filter.
- Proof level required: `tested`
- Status: `open`

##### Story: Admin archive results explain skipped projects clearly

- As an admin:
  - I want skipped projects to explain why they were skipped.
- So that:
  - I can distinguish “already fixed” from “invalid request” without reading backend logs.
- Acceptance criteria:
  - skipped results render as structured items, not only IDs.
  - each skipped item includes a backend-provided reason when available.
  - if reasons are not yet available, the API contract explicitly says so and the UI copy does not overclaim.
- Proof level required: `tested`
- Status: `open`

#### Enablers

##### Enabler: Structured archive result contract

- Purpose:
  - give Admin maintenance enough data to render inspect links and clearer skipped-state messaging.
- Why needed:
  - the current response only returns `archived_project_ids` and `skipped_project_ids`, which is too thin for a strong closure UX.
- Done when:
  - archive response structure is sufficient for:
    - archived project inspect actions
    - archive audit linkage or audit filter token
    - skipped reasons when known
  - server and web are updated in the same slice.
- Likely files/surfaces:
  - `packages/shared/api_types.py`
  - `server/hive/gateway/api/admin.py`
  - `web/src/lib/api.ts`
  - `web/src/app/admin/admin-client-page.tsx`
- Proof level required: `tested`
- Status: `open`

#### Tasks

##### Task: Audit the minimum viable archive trace payload

- Owner type needed: fullstack
- Files/surfaces likely affected:
  - admin API response types and Admin UI notice rendering
- Depends on:
  - none
- Done when:
  - one explicit payload shape is chosen for archive inspect and audit linking.
- Validation owner / lane:
  - fullstack

### Epic B: Archived project discoverability decision follow-up

- Type:
  - spike epic.
- Current status: `partially_done`
- Why it exists:
  - misleading lifecycle filters were already removed, but the product still needs an explicit decision about whether archived browsing should later return to Projects or remain anchored to Admin trace flows.
- In scope:
  - capture the decision point cleanly.
  - avoid silently reintroducing archived list promises without a backend contract.
  - define the next backlog item only if maintainers actually want archived browsing beyond Admin trace links.
- Out of scope:
  - implementing lifecycle query support by default.
- Dependencies:
  - none.
- Risks:
  - reopening archived list work without a clear owner or proof plan.
  - conflating “truthful active-only Projects” with “final discoverability design approved”.
- Proof level required: `source_only`
- Current truth / evidence already available:
  - commit `72aaa7d` removed unsupported archived/paused filters from Projects.
  - archived inspection routes now exist, so trace-link re-entry is already enough for one truthful operator loop.
- Missing proof still required:
  - maintainer decision on whether broader archived discoverability belongs in Projects, Admin, or nowhere for now.

#### Spikes

##### Spike: Decide the long-term home for archived project discovery

- Unknown:
  - whether archived projects should later be discoverable from Projects, Admin, a dedicated archive view, or only through direct trace links.
- Question to answer:
  - what is the smallest truthful long-term discovery surface that justifies contract-backed lifecycle queries?
- Timebox:
  - 0.5 day.
- Output expected:
  - one decision note or approved follow-up issue direction.
- Follow-up decision:
  - either keep active-only Projects as the long-term rule, or approve a separate lifecycle query / archive index story.
- Exit criteria:
  - future Codex work does not have to guess whether archived list support is wanted.

#### Stories

##### Story: Any future archived row treatment is explicitly gated on the discovery decision

- As a maintainer:
  - I want archived row treatment work to stay blocked until the discovery surface is approved.
- So that:
  - completed truthful fixes are not reopened accidentally.
- Acceptance criteria:
  - backlog notes clearly state that archived row styling/action copy depends on a later discovery-surface decision.
  - no new Projects UI promises archived visibility without matching backend/API support.
- Proof level required: `source_only`
- Status: `open`

## 5. Validation Plan

### Unit / Contract

- Verify:
  - archive response types match Admin UI needs.
  - structured result rendering covers archived, skipped, and audit-link cases.
- Minimum pass condition:
  - targeted server/frontend tests pass if the contract changes.
- Required for done: yes

### Integration

- Verify:
  - archiving orphaned projects produces a result notice with inspect and audit affordances.
- Minimum pass condition:
  - deterministic frontend test coverage for the Admin maintenance success state passes.
- Required for done: yes

### E2E / Operator Workflow

- Verify:
  - admin archives an orphaned project, clicks through to archived inspection or audit, and lands on a useful surface.
- Minimum pass condition:
  - fixture-backed operator flow or equivalent deterministic navigation proof.
- Required for done: no

### Smoke / Deployment / Live Proof

- Verify:
  - real orphaned-project archival in a safe environment closes the loop without manual ID copying.
- Minimum pass condition:
  - live proof captured only if a safe real orphaned project exists.
- Required for done: no
- Environment-gated items:
  - live orphaned-project archival remains `blocked_by_environment` without a safe non-production fixture.

## 6. Definition Of Done

- Source done means:
  - the remaining lifecycle closure backlog is explicitly shaped without reopening completed truthful fixes.
- Tested done means:
  - structured Admin archive-result behavior is covered by targeted tests if implemented.
- Live proven means:
  - a real orphaned-project archival can be followed directly into archived inspection or audit with saved evidence.
- Still blocked if:
  - archive completion still leaves operators with only raw IDs and no clear next action.

## 7. Recommended Delivery Order

1. Expand or confirm the archive result payload needed for inspect/audit links.
2. Implement structured Admin result rendering and tests.
3. Only after that, run the discoverability decision spike for any broader archived browsing surface.

Parallel-safe items:

- audit-link contract design and UI result-layout design review

Must stay serial:

- do not reopen lifecycle list work before the discoverability decision is made

Do not start until:

- archived backend enforcement semantics are understood well enough that inspect links do not route into writable surfaces

Protocol / backlog updates required after each completed phase:

- `.artifacts/dashboard-admin-ux-hardening-ledger.md`

## 8. Ticketization

- Initiative: Dashboard operator UX hardening
  - Epic: Admin archive-result trace links
    - Enabler: Structured archive result contract
      - Task: Audit the minimum viable archive trace payload
    - Story: Admin archive results point directly to archived inspection and audit
    - Story: Admin archive results explain skipped projects clearly
  - Epic: Archived project discoverability decision follow-up
    - Spike: Decide the long-term home for archived project discovery
    - Story: Any future archived row treatment is explicitly gated on the discovery decision

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - archive trace links are UX guidance only; backend archived enforcement remains authoritative.
- Secret handling:
  - archive-result payloads and UI must not expose secrets or runtime config internals while giving operators enough trace context.
- Workspace / filesystem boundaries:
  - archived projects may already be orphaned from runtime config; inspect links must assume read-only degraded state can still happen.
- Provider or network assumptions:
  - none expected.
- Places people may overclaim completion:
  - adding inspect links without fixing backend archived mutation enforcement.
  - treating active-only Projects as a final discoverability decision when it is only the current truthful state.
- Docs that must change if behavior changes:
  - `docs/dashboard-api-contracts.md`
  - lifecycle-related issue drafts
  - `.artifacts/dashboard-admin-ux-hardening-ledger.md` when implementation begins
