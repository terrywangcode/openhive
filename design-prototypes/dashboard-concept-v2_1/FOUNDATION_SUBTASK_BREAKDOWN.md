# Dashboard Foundation Subtask Breakdown

This document turns the first four dashboard UI/UX refactor issues into
engineering-claimable work units.

Focus issues:

- `#220` Tokens And Base Theme
- `#221` Authenticated Shell And Navigation
- `#222` Shared Dashboard UI Primitives
- `#223` Shared Data Table And List System

Use this together with:

- `design-prototypes/dashboard-concept-v2_1/ISSUE_TRACKER.md`
- `design-prototypes/dashboard-concept-v2_1/IMPLEMENTATION_TASK_CHECKLIST.md`
- `web/DASHBOARD_UI_HARNESS.md`

## 1. How To Use This Breakdown

- Treat each subtask as a claimable PR slice.
- Prefer one subtask per PR when possible.
- If a subtask is too small alone, combine only adjacent subtasks from the same
  issue.
- Do not start page migrations before the required foundation subtasks are done.

Suggested size guide:

- `XS`: half day or less
- `S`: about one day
- `M`: one to two days

## 2. Issue #220 - Tokens And Base Theme

### `220-A` Audit and replace dashboard token drift

- Size: `S`
- Primary files:
  - `web/src/app/globals.css`
- Tasks:
  - audit current root theme tokens and dashboard-specific ad hoc values
  - define semantic token names for background, surface, border, text, accent,
    warning, and danger
  - map prototype tokens to production tokens
- Acceptance:
  - token names exist and can support all authenticated dashboard pages
  - no new dashboard work needs hardcoded core colors to get started

### `220-B` Normalize spacing, radius, shadow, and motion foundations

- Size: `S`
- Primary files:
  - `web/src/app/globals.css`
- Tasks:
  - add shared spacing, radius, shadow, and motion variables
  - align these values with the approved prototype rhythm
  - remove conflicting one-off dashboard chrome defaults
- Acceptance:
  - shell, surfaces, and shared primitives can consume one common foundation

### `220-C` Normalize base typography and control foundations

- Size: `S`
- Primary files:
  - `web/src/app/globals.css`
- Tasks:
  - align font stacks with the approved dashboard direction
  - normalize base text, heading, input, button, and link foundations
  - make authenticated dashboard typography compact by default
- Acceptance:
  - default dashboard text hierarchy looks management-console oriented

### `220-D` Validate theme compatibility against key dashboard pages

- Size: `XS`
- Primary files:
  - `web/src/app/projects/projects-client-page.tsx`
  - `web/src/app/usage/page.tsx`
  - `web/src/app/audit/page.tsx`
- Tasks:
  - sanity-check that the new token layer does not break the current pages
  - record any page-specific debt that should wait for later migration issues
- Acceptance:
  - theme changes do not force emergency local overrides across the dashboard

## 3. Issue #221 - Authenticated Shell And Navigation

### `221-A` Create shell component skeleton

- Size: `S`
- Primary files:
  - `web/src/app/layout.tsx`
  - new `web/src/components/ui/app-shell.tsx`
  - new `web/src/components/ui/page-canvas.tsx`
- Tasks:
  - create the authenticated shell composition skeleton
  - separate shell-only layout from unauthenticated pages
- Acceptance:
  - shell structure exists without fully migrating every page

### `221-B` Build sidebar navigation primitive

- Size: `M`
- Primary files:
  - `web/src/components/navbar.tsx`
  - new `web/src/components/ui/sidebar-nav.tsx`
- Tasks:
  - define grouped sidebar navigation
  - support icons, labels, and optional counts
  - preserve room for Admin and Extensions rules
- Acceptance:
  - one sidebar component can serve all authenticated dashboard modules

### `221-C` Build platform app bar primitive

- Size: `S`
- Primary files:
  - new `web/src/components/ui/platform-appbar.tsx`
  - `web/src/app/layout.tsx`
- Tasks:
  - add workspace/account context area
  - keep app bar responsibilities separate from page-header responsibilities
- Acceptance:
  - page title is not duplicated in the app bar

### `221-D` Add sidebar collapse state and persistence

- Size: `M`
- Primary files:
  - `web/src/components/ui/app-shell.tsx`
  - `web/src/components/ui/sidebar-nav.tsx`
  - optionally `web/src/lib/`
- Tasks:
  - implement persisted collapse preference
  - preserve collapsed alignment
  - prevent interaction flicker while collapsed
- Acceptance:
  - collapse state persists and behaves stably across page navigation

### `221-E` Route authenticated vs unauthenticated layouts cleanly

- Size: `S`
- Primary files:
  - `web/src/app/layout.tsx`
  - `web/src/app/login/page.tsx`
  - `web/src/app/activate/page.tsx`
- Tasks:
  - make sure login and activation do not inherit the authenticated shell
  - keep token alignment without forcing shell chrome
- Acceptance:
  - auth pages remain cleanly outside the dashboard shell

### `221-F` Validate responsive shell states

- Size: `S`
- Primary files:
  - `web/src/components/ui/app-shell.tsx`
  - `web/src/components/ui/sidebar-nav.tsx`
  - `web/src/app/globals.css`
- Tasks:
  - preserve desktop shell
  - preserve tablet compact-sidebar rail
  - preserve smaller stacked shell
- Acceptance:
  - shell does not collapse into a tall top block too early

## 4. Issue #222 - Shared Dashboard UI Primitives

### `222-A` Build page header and surface primitives

- Size: `M`
- Primary files:
  - new `web/src/components/ui/page-header.tsx`
  - new `web/src/components/ui/surface.tsx`
- Tasks:
  - build reusable page header with kicker, title, subtitle, and actions
  - build default and compact surface variants
- Acceptance:
  - at least one dashboard page can adopt these two primitives directly

### `222-B` Build button, action-link, chip, and status-badge primitives

- Size: `M`
- Primary files:
  - new `web/src/components/ui/button.tsx`
  - new `web/src/components/ui/action-link.tsx`
  - new `web/src/components/ui/chip.tsx`
  - new `web/src/components/ui/status-badge.tsx`
  - `web/src/components/agent-status.tsx`
- Tasks:
  - unify dashboard actions and state treatments
  - absorb or replace current status styling drift
- Acceptance:
  - dashboard actions and state badges follow one visual language

### `222-C` Build tabs, search, and select primitives

- Size: `M`
- Primary files:
  - new `web/src/components/ui/tabs.tsx`
  - new `web/src/components/ui/search-field.tsx`
  - new `web/src/components/ui/select-field.tsx`
- Tasks:
  - standardize local tab behavior for project workspace
  - standardize table toolbar controls
- Acceptance:
  - dashboard filters and tabs stop using unrelated page-local patterns

### `222-D` Build tooltip and modal foundations

- Size: `M`
- Primary files:
  - new `web/src/components/ui/tooltip.tsx`
  - new `web/src/components/ui/modal.tsx`
  - optionally `web/src/lib/`
- Tasks:
  - support overflow-aware tooltip behavior
  - support modal shell for create-project and similar flows
- Acceptance:
  - tooltip is functional rather than decorative
  - modal behavior and spacing are reusable

### `222-E` Build metric-card primitive and primitive demo surface

- Size: `S`
- Primary files:
  - new `web/src/components/ui/metric-card.tsx`
  - one early adopter dashboard page
- Tasks:
  - unify compact KPI cards
  - verify primitives work together on a real page section
- Acceptance:
  - one page section can be composed mostly from primitives rather than local
    utility styling

## 5. Issue #223 - Shared Data Table And List System

### `223-A` Define shared table/list API and row density model

- Size: `S`
- Primary files:
  - new `web/src/components/ui/data-table.tsx`
  - new `web/src/components/ui/table-toolbar.tsx`
- Tasks:
  - define shared density and row anatomy
  - define primary line plus secondary line cell structure
- Acceptance:
  - one API can represent Projects, Usage, Audit, and Admin style rows

### `223-B` Build row states and cell helpers

- Size: `M`
- Primary files:
  - `web/src/components/ui/data-table.tsx`
- Tasks:
  - support static rows
  - support interactive rows
  - support active/selected rows
  - support explicit row-action cells
- Acceptance:
  - shared row behavior matches the dashboard harness rules

### `223-C` Build shared pagination and empty-state primitives

- Size: `S`
- Primary files:
  - new `web/src/components/ui/table-pagination.tsx`
  - new `web/src/components/ui/empty-state.tsx`
  - `web/src/components/pagination.tsx`
- Tasks:
  - normalize pagination placement and density
  - decide whether existing pagination should adapt or be replaced
  - create one empty-state pattern for operational pages
- Acceptance:
  - dashboard pages do not invent their own pagination/empty-state systems

### `223-D` Integrate overflow tooltip behavior into table cells

- Size: `S`
- Primary files:
  - `web/src/components/ui/data-table.tsx`
  - `web/src/components/ui/tooltip.tsx`
- Tasks:
  - support ellipsis plus overflow-only tooltip reveal
  - avoid decorative tooltips on already-readable content
- Acceptance:
  - truncation recovery works consistently in dense views

### `223-E` Build one adapter example for an early real page

- Size: `M`
- Primary files:
  - one early adopter from:
    - `web/src/app/projects/projects-client-page.tsx`
    - `web/src/app/usage/page.tsx`
    - `web/src/app/audit/page.tsx`
- Tasks:
  - prove the shared table/list system can render a real dashboard surface
  - document any API gaps before page migrations begin in earnest
- Acceptance:
  - the table/list system is validated against a real page, not only against an
    isolated component story

## 6. Recommended Claim Order

Suggested dependency order:

1. `220-A`
2. `220-B`
3. `220-C`
4. `221-A`
5. `221-B`
6. `221-C`
7. `222-A`
8. `222-B`
9. `222-C`
10. `222-D`
11. `223-A`
12. `223-B`
13. `223-C`
14. `223-D`
15. `221-D`
16. `221-E`
17. `221-F`
18. `222-E`
19. `223-E`
20. `220-D`

## 7. Claiming Guidance

- If one engineer is working alone, claim subtasks in the recommended order.
- If multiple engineers work in parallel, prefer splitting by non-overlapping
  write areas:
  - theme foundations
  - shell
  - primitive components
  - table/list system
- Before parallel work starts, agree on:
  - target `web/src/components/ui/` structure
  - shared naming conventions
  - whether old components will be adapted or replaced
