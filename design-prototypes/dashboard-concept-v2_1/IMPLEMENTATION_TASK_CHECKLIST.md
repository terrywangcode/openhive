# OpenHive Frontend Implementation Task Checklist

This document converts the approved prototype direction into an execution-ready
frontend checklist for the real app under `web/`.

Use it with:

- `design-prototypes/dashboard-concept-v2_1/DESIGN_SYSTEM.md`
- `design-prototypes/dashboard-concept-v2_1/FRONTEND_IMPLEMENTATION_PLAN.md`
- `design-prototypes/dashboard-concept-v2_1/PROTOTYPE_TO_PRODUCTION_MAPPING.md`
- `design-prototypes/dashboard-concept-v2_1/ISSUE_TRACKER.md`
- `design-prototypes/dashboard-concept-v2_1/FOUNDATION_SUBTASK_BREAKDOWN.md`
- `web/AGENTS.md`
- `web/DASHBOARD_UI_HARNESS.md`

This file is intentionally task-oriented. It answers:

- what to build first
- which files are likely to change
- what each phase must deliver before the next phase starts

## 1. Execution Rules

- Complete foundation work before page-by-page restyling.
- Prefer shared primitives over page-local utility rewrites.
- Keep login and activation outside the main authenticated shell unless product
  requirements change.
- Do not migrate one page by inventing styles that the next page cannot reuse.
- Mark a phase complete only when its acceptance checks pass.

## 2. Phase 0 - Preflight And Inventory

Goal: confirm current production surfaces and create a safe starting point.

### Tasks

- [ ] Review the current production entry files:
  - `web/src/app/layout.tsx`
  - `web/src/app/globals.css`
  - `web/src/app/page.tsx`
  - `web/src/app/projects/projects-client-page.tsx`
  - `web/src/app/projects/[id]/project-detail-client-page.tsx`
  - `web/src/app/usage/page.tsx`
  - `web/src/app/audit/page.tsx`
  - `web/src/app/settings/page.tsx`
  - `web/src/app/admin/admin-client-page.tsx`
- [ ] Review the current reusable components:
  - `web/src/components/navbar.tsx`
  - `web/src/components/project-card.tsx`
  - `web/src/components/pagination.tsx`
  - `web/src/components/agent-status.tsx`
  - `web/src/components/change-diff.tsx`
  - `web/src/components/prompt-review-panel.tsx`
  - `web/src/components/run-detail.tsx`
  - `web/src/components/trace-detail.tsx`
  - `web/src/components/trend-chart.tsx`
  - `web/src/components/conversation-transcript.tsx`
- [ ] Confirm whether `web/src/app/extensions/page.tsx` and
  `web/src/components/extension-hub.tsx` should stay on the old shell initially
  or join the new shell rollout.
- [ ] Decide the target shared UI directory structure, for example:
  `web/src/components/ui/`
- [ ] Capture before screenshots for `Projects`, `Project detail`, `Usage`,
  `Audit`, `Settings`, `Admin`, `Login`, and `Activate`.

### Acceptance

- [ ] The team agrees which current files will be adapted, replaced, or
  deprecated.
- [ ] There is one agreed target location for new shared UI primitives.

## 3. Phase 1 - Tokens And Base Theme

Goal: create one semantic theme layer aligned with the approved prototype.

### Primary files

- `web/src/app/globals.css`

### Tasks

- [ ] Replace the current base theme with semantic tokens for:
  - background
  - surface
  - border
  - text
  - accent
  - warning
  - danger
- [ ] Add spacing, radius, shadow, and motion tokens based on the prototype
  rules.
- [ ] Align base font stacks with the approved design direction.
- [ ] Normalize default text, heading, link, input, and button foundations.
- [ ] Remove or isolate any dark-mode styling that conflicts with the approved
  management-console direction.

### Follow-up checks

- [ ] `Projects`, `Usage`, and `Audit` can inherit the new tokens without
  immediate page-specific overrides.
- [ ] No new page needs hardcoded ad hoc core colors.

## 4. Phase 2 - Authenticated App Shell

Goal: replace the current top-nav-first experience with one authenticated app
shell.

### Primary files

- `web/src/app/layout.tsx`
- `web/src/components/navbar.tsx`
- new files under `web/src/components/ui/` such as:
  - `app-shell.tsx`
  - `sidebar-nav.tsx`
  - `platform-appbar.tsx`
  - `page-canvas.tsx`

### Tasks

- [ ] Introduce a left sidebar with grouped navigation for:
  - Projects
  - Usage
  - Audit
  - Settings
  - Admin
- [ ] Add top app bar workspace context and account area.
- [ ] Implement authenticated-shell-only usage so `Login` and `Activate` stay
  outside the shell.
- [ ] Add sidebar collapse and persisted local preference.
- [ ] Ensure collapsed mode does not flicker open during interaction.
- [ ] Establish the shared canvas width and padding model.
- [ ] Confirm how `Extensions` should appear in navigation without breaking the
  approved information architecture.

### Follow-up checks

- [ ] Module-to-module switching feels like one product.
- [ ] Desktop, tablet, and narrower widths preserve the shell intent.

## 5. Phase 3 - Shared UI Primitives

Goal: build the reusable primitives that page migrations will use.

### New component targets

- `web/src/components/ui/page-header.tsx`
- `web/src/components/ui/surface.tsx`
- `web/src/components/ui/button.tsx`
- `web/src/components/ui/action-link.tsx`
- `web/src/components/ui/chip.tsx`
- `web/src/components/ui/status-badge.tsx`
- `web/src/components/ui/tabs.tsx`
- `web/src/components/ui/search-field.tsx`
- `web/src/components/ui/select-field.tsx`
- `web/src/components/ui/metric-card.tsx`
- `web/src/components/ui/tooltip.tsx`
- `web/src/components/ui/modal.tsx`

### Tasks

- [ ] Build `PageHeader` with kicker, title, subtitle, and actions.
- [ ] Build `Surface` with default and compact variants.
- [ ] Standardize primary and secondary button variants.
- [ ] Standardize chips and status badges.
- [ ] Add reusable search and select field primitives.
- [ ] Add tooltip behavior for truncated text and small help affordances.
- [ ] Add a reusable modal foundation for the create-project flow.
- [ ] Add local tabs for project workspace sections.

### Existing files likely to adapt

- `web/src/components/agent-status.tsx`
- `web/src/components/pagination.tsx`
- `web/src/components/project-card.tsx`

### Follow-up checks

- [ ] At least one demo page can be composed from shared primitives with minimal
  page-local styling.

## 6. Phase 4 - Data Table And List System

Goal: create one dense operational list and table grammar for the product.

### New component targets

- `web/src/components/ui/data-table.tsx`
- `web/src/components/ui/table-toolbar.tsx`
- `web/src/components/ui/table-pagination.tsx`
- `web/src/components/ui/empty-state.tsx`

### Existing files likely to adapt

- `web/src/components/pagination.tsx`
- `web/src/components/project-card.tsx`

### Tasks

- [ ] Define one shared row density scale.
- [ ] Support primary line plus secondary line cell layout.
- [ ] Support static, interactive, and active row states.
- [ ] Standardize header-to-table spacing.
- [ ] Standardize pagination placement and styling.
- [ ] Implement truncation with tooltip reveal on overflow.
- [ ] Define one shared empty-state treatment.

### Follow-up checks

- [ ] `Projects`, `Usage`, `Audit`, and `Admin` can all use the same table/list
  primitives.

## 7. Phase 5 - Projects Migration

Goal: migrate `/projects` onto the new shell and shared operational primitives.

### Primary files

- `web/src/app/projects/page.tsx`
- `web/src/app/projects/projects-client-page.tsx`
- `web/src/components/project-card.tsx`

### Tasks

- [ ] Replace the current card-heavy project index with an operations list.
- [ ] Add the compact page header and platform status banner treatment.
- [ ] Rebuild filters and toolbar using shared controls.
- [ ] Rebuild list rows using the shared table/list system.
- [ ] Keep explicit row actions; do not restore whole-row navigation.
- [ ] Rebuild the create-project flow on the shared modal and field primitives.
- [ ] Define the production empty state using the shared empty-state treatment.
- [ ] Decide whether `project-card.tsx` should be deleted, replaced, or kept for
  non-index contexts.

### Follow-up checks

- [ ] `Projects` reads as an operations console, not a gallery.

## 8. Phase 6 - Project Workspace Migration

Goal: turn project detail into one coherent workspace instead of a patchwork of
independent sections.

### Primary files

- `web/src/app/projects/[id]/page.tsx`
- `web/src/app/projects/[id]/project-detail-client-page.tsx`

### Supporting routes

- `web/src/app/projects/[id]/sessions/page.tsx`
- `web/src/app/projects/[id]/runs/page.tsx`
- `web/src/app/projects/[id]/prompts/page.tsx`
- `web/src/app/projects/[id]/settings/page.tsx`
- `web/src/app/projects/[id]/usage/page.tsx`

### Supporting components

- `web/src/components/conversation-transcript.tsx`
- `web/src/components/prompt-review-panel.tsx`
- `web/src/components/run-detail.tsx`
- `web/src/components/trace-detail.tsx`
- `web/src/components/trend-chart.tsx`

### Tasks

- [ ] Add the shared project header and summary strip.
- [ ] Replace current local navigation with one shared tabs system.
- [ ] Normalize all workspace sections onto shared `Surface` patterns.
- [ ] Move session, run, prompt-review, settings, and usage views onto the same
  table and panel grammar.
- [ ] Normalize chart containers and inspector/detail panels.
- [ ] Ensure summary chips and meta blocks are reusable primitives, not local
  one-offs.

### Follow-up checks

- [ ] The workspace feels like one product area, not several mini pages.

## 9. Phase 7 - Usage And Audit Migration

Goal: align reporting and review pages with one compact operational rhythm.

### Usage files

- `web/src/app/usage/page.tsx`
- `web/src/components/trend-chart.tsx`

### Usage tasks

- [ ] Rebuild page header and date-range controls with shared primitives.
- [ ] Rebuild KPI cards and summary strips on shared metric components.
- [ ] Wrap charts in shared surfaces and chart shells.
- [ ] Rebuild project breakdown tables on the shared table system.

### Audit files

- `web/src/app/audit/page.tsx`
- `web/src/components/change-diff.tsx`
- `web/src/components/pagination.tsx`

### Audit tasks

- [ ] Rebuild the scope toggle with shared segmented or chip controls.
- [ ] Rebuild the filter bar with shared toolbar patterns.
- [ ] Rebuild record rows using the shared table system.
- [ ] Normalize active-row and inspector treatment.
- [ ] Migrate pagination to the shared compact pagination component.

### Follow-up checks

- [ ] `Usage` and `Audit` feel related in structure, spacing, and interaction.

## 10. Phase 8 - Settings And Admin Migration

Goal: finish the shared system rollout across structured management pages.

### Primary files

- `web/src/app/settings/page.tsx`
- `web/src/app/admin/page.tsx`
- `web/src/app/admin/admin-client-page.tsx`

### Tasks

- [ ] Rebuild `Settings` using the shared page header and surface system.
- [ ] Keep language preference in `Settings`, not in the app bar.
- [ ] Ensure browser-language-default behavior is implemented only on first
  visit, then persist user preference.
- [ ] Rebuild `Admin` overview cards, Queen monitor, invite code list, and user
  table on shared primitives.
- [ ] Make `Admin` use the same table density and spacing system as other
  management pages.

### Follow-up checks

- [ ] `Settings` and `Admin` feel system-like rather than page-specific.

## 11. Phase 9 - Auth And Edge Surfaces Review

Goal: make sure supporting pages still fit the product without inheriting the
wrong shell.

### Primary files

- `web/src/app/login/page.tsx`
- `web/src/app/login/login-client-page.tsx`
- `web/src/app/activate/page.tsx`
- `web/src/app/activate/activate-client-page.tsx`
- optionally:
  - `web/src/app/extensions/page.tsx`
  - `web/src/app/extensions/extensions-client-page.tsx`
  - `web/src/components/extension-hub.tsx`

### Tasks

- [ ] Confirm login and activation are visually aligned with the new token layer
  without inheriting the authenticated shell.
- [ ] Confirm extensions either:
  - stay on the authenticated shell cleanly, or
  - are intentionally deferred from the first design-system rollout.

## 12. Phase 10 - Cleanup, Tests, And QA

Goal: remove legacy divergence and lock in the new system.

### Likely files

- shared component tests under `web/src/components/`
- page tests added as needed

### Tasks

- [ ] Remove deprecated or no-longer-used old UI components.
- [ ] Reduce page-local utility clusters that duplicate shared primitives.
- [ ] Add or update tests for shared interactive behavior:
  - sidebar collapse persistence
  - tabs
  - pagination
  - tooltip overflow behavior
  - create-project modal interactions
- [ ] Re-run existing relevant component tests:
  - `web/src/components/pagination.test.tsx`
  - `web/src/components/project-card.test.tsx` or its replacement
  - `web/src/components/prompt-review-panel.test.tsx`
  - `web/src/components/run-detail.test.tsx`
  - `web/src/components/trace-detail.test.tsx`
  - `web/src/components/trend-chart.test.tsx`
  - `web/src/components/conversation-transcript.test.tsx`
  - `web/src/components/change-diff.test.tsx`
- [ ] Run responsive visual QA for:
  - desktop
  - tablet icon-rail sidebar state
  - narrower stacked mobile layout
- [ ] Verify long text, truncation, and tooltip behavior across all main tables.

### Final acceptance

- [ ] Authenticated pages share one shell.
- [ ] The design language is consistent across all main modules.
- [ ] Dense operational data uses one table/list grammar.
- [ ] Language and interaction behavior match the approved prototype rules.

## 13. Suggested Smallest High-Value Slice

If the team wants the first practical delivery slice, do this first:

- [ ] Phase 1 - Tokens And Base Theme
- [ ] Phase 2 - Authenticated App Shell
- [ ] Phase 3 - Shared UI Primitives
- [ ] Phase 4 - Data Table And List System
- [ ] Phase 5 - Projects Migration

That slice establishes the visual system, the shell, and the primary operations
page that the rest of the product can follow.
