# OpenHive Frontend Implementation Plan

This document translates `design-prototypes/dashboard-concept-v2_1/DESIGN_SYSTEM.md`
into a concrete implementation plan for the real dashboard under `web/`.

For exact page, route, and component mapping, pair this document with
`design-prototypes/dashboard-concept-v2_1/PROTOTYPE_TO_PRODUCTION_MAPPING.md`.

For an execution-ready phase checklist with concrete file touch points, also use
`design-prototypes/dashboard-concept-v2_1/IMPLEMENTATION_TASK_CHECKLIST.md`.

It is intentionally engineering-oriented. The goal is to help the team move from
prototype alignment to production UI with a stable rollout order, shared
primitives, and clear ownership boundaries.

## 1. Goal

Refactor the real dashboard so it uses one consistent design system across:

- `Projects`
- `Project detail`
- `Usage`
- `Audit`
- `Settings`
- `Admin`
- auth-related supporting pages where appropriate

The rollout should prioritize:

- shared tokens first
- shared shell and layout primitives second
- shared components third
- page migration fourth

## 2. Current State Summary

### 2.1 Prototype source of truth

The approved visual and interaction direction now lives in:

- `design-prototypes/dashboard-concept-v2_1/DESIGN_SYSTEM.md`
- `design-prototypes/dashboard-concept-v2_1/styles.css`
- `design-prototypes/dashboard-concept-v2_1/app.js`

### 2.2 Real app structure

Current key app entry points:

- `web/src/app/layout.tsx`
- `web/src/app/globals.css`
- `web/src/components/navbar.tsx`
- `web/src/app/projects/projects-client-page.tsx`
- `web/src/app/projects/[id]/project-detail-client-page.tsx`
- `web/src/app/usage/page.tsx`
- `web/src/app/audit/page.tsx`
- `web/src/app/settings/page.tsx`
- `web/src/app/admin/admin-client-page.tsx`

Current reusable components already present:

- `web/src/components/navbar.tsx`
- `web/src/components/project-card.tsx`
- `web/src/components/pagination.tsx`
- `web/src/components/agent-status.tsx`
- `web/src/components/change-diff.tsx`
- `web/src/components/prompt-review-panel.tsx`
- `web/src/components/run-detail.tsx`
- `web/src/components/trace-detail.tsx`
- `web/src/components/trend-chart.tsx`

### 2.3 Main design gaps

Compared with the prototype direction, the real app currently has these gaps:

- global shell is a simple top nav, not the final sidebar plus app bar system
- shared theme tokens are minimal and not aligned to the approved visual language
- pages use direct Tailwind utility styling without a stable semantic design layer
- Projects is still card-oriented rather than operations-list oriented
- page headers and action hierarchies are inconsistent
- dense data modules do not yet share one table rhythm and interaction model

## 3. Implementation Strategy

### 3.1 Preferred rollout order

Implement in this order:

1. Foundation tokens
2. App shell and layout primitives
3. Base components
4. Table and list primitives
5. Projects migration
6. Project detail migration
7. Usage and Audit migration
8. Settings and Admin polish
9. QA pass and interaction normalization

### 3.2 Delivery principle

Do not redesign each page independently.

Instead:

- create shared primitives once
- migrate pages onto those primitives
- remove page-level style divergence as part of each migration

## 4. Workstream A - Theme And Tokens

### Objective

Create a stable theme layer in the real app that mirrors the approved prototype.

### Target files

- `web/src/app/globals.css`
- optionally a new shared token file if the team wants one

### Tasks

- replace the current minimal `:root` theme with production tokens aligned to the prototype
- define semantic background, surface, border, text, accent, warning, and danger tokens
- define spacing, radius, shadow, and motion constants in a reusable way
- remove the current dark-mode override unless the product explicitly intends to support dark mode
- align the base font stack with the approved design spec

### Deliverables

- one token layer in `globals.css`
- one documented token naming convention
- no page invents its own base colors or spacing scale

### Definition of done

- new pages can be built using semantic tokens only
- no major page relies on ad hoc hardcoded blues and grays for core product chrome

## 5. Workstream B - App Shell And Layout Primitives

### Objective

Replace the current global nav pattern with the approved platform shell.

### Target files

- `web/src/app/layout.tsx`
- `web/src/components/navbar.tsx`

### Recommended new shared primitives

- `AppShell`
- `SidebarNav`
- `PlatformAppbar`
- `PageCanvas`

### Tasks

- convert the current `Navbar` into a full platform shell or replace it with a sidebar-based shell
- support grouped nav sections: Projects, Usage, Audit, Settings, Admin
- support admin-only nav items cleanly
- introduce sidebar collapse and persisted state
- create one consistent page canvas width and padding system
- keep login and activation pages outside the main app shell when needed

### Deliverables

- one shell used by all authenticated pages
- one consistent app bar and content canvas
- no per-page custom top navigation

### Definition of done

- switching between modules feels like staying inside one product
- shell behavior and spacing are identical across authenticated pages

## 6. Workstream C - Core Shared Components

### Objective

Create a reusable component layer that maps directly to the design spec.

### Recommended component set

- `PageHeader`
- `Surface`
- `Button`
- `ActionLink`
- `Chip`
- `StatusBadge`
- `Tabs`
- `SearchField`
- `SelectField`
- `MetricCard`
- `Tooltip`

### Target directories

- new shared UI directory under `web/src/components/`
- existing components should be adapted rather than duplicated where possible

### Tasks

- replace page-specific button utilities with shared button variants
- standardize chip and badge usage
- create a compact page header component with kicker, title, subtitle, and actions
- create a reusable tooltip primitive for truncation and small help affordances
- normalize summary strips and KPI cards

### Existing files likely to adapt

- `web/src/components/agent-status.tsx`
- `web/src/components/pagination.tsx`
- `web/src/components/project-card.tsx`

### Definition of done

- page authors can compose most screens from shared primitives instead of raw utility clusters

## 7. Workstream D - Data Table And List System

### Objective

Make dense operational lists consistent across Projects, Usage, Audit, Admin, and project detail modules.

### Recommended new primitives

- `DataTable`
- `DataRow`
- `TableCellPrimary`
- `TableMetaText`
- `TableToolbar`
- `TablePagination`
- `EmptyState`

### Tasks

- standardize row padding, header spacing, selected state, and hover state
- support primary-line plus secondary-line cell structure
- support truncation with tooltip reveal
- support interactive rows only when the full row is truly clickable
- centralize pagination styling and placement

### Target usage areas

- `web/src/app/audit/page.tsx`
- `web/src/app/usage/page.tsx`
- `web/src/app/admin/admin-client-page.tsx`
- `web/src/app/projects/[id]/project-detail-client-page.tsx`

### Definition of done

- tables across the app feel like one system rather than different page-specific widgets

## 8. Workstream E - Projects Page Migration

### Objective

Move Projects from card grid to operations list, aligned with the approved prototype.

### Current implementation

- `web/src/app/projects/projects-client-page.tsx`
- `web/src/components/project-card.tsx`

### Recommended changes

- replace card grid with a denser list or table view
- keep project name, status, keeper status, signals, setup, activity, and explicit actions visible
- keep create-project flow, but restyle it to match the new component system
- redesign the empty state to use the same checklist/surface language as the prototype

### Suggested refactor

- deprecate `ProjectCard`
- introduce `ProjectList` or `ProjectOperationsTable`
- keep project creation modal but migrate it to shared modal and form primitives

### Definition of done

- Projects reads as an operational index, not a gallery of cards

## 9. Workstream F - Project Detail Migration

### Objective

Turn project detail into a proper focused workspace built from shared patterns.

### Current implementation

- `web/src/app/projects/[id]/project-detail-client-page.tsx`

### Recommended changes

- add a structured page header with a summary strip
- introduce compact local tabs for `Overview`, `Sessions`, `Runs`, `Prompt Review`, `Project Settings`, and `Usage`
- use shared surfaces and table patterns for all sections
- keep prompt review and run detail panels visually aligned with the same surface system

### Key supporting components to audit

- `web/src/components/prompt-review-panel.tsx`
- `web/src/components/run-detail.tsx`
- `web/src/components/trace-detail.tsx`
- `web/src/components/conversation-transcript.tsx`
- `web/src/components/trend-chart.tsx`

### Definition of done

- project detail feels like one coherent workspace, not several different subpages stitched together

## 10. Workstream G - Usage And Audit Migration

### Objective

Bring reporting and review pages onto the same operational table rhythm.

### Usage page targets

- `web/src/app/usage/page.tsx`

Tasks:

- replace page-specific controls with shared filter chips, buttons, and tables
- use compact metric cards and stable numeric hierarchy
- ensure project breakdown and session breakdown tables follow the shared table system

### Audit page targets

- `web/src/app/audit/page.tsx`
- `web/src/components/change-diff.tsx`
- `web/src/components/pagination.tsx`

Tasks:

- keep project and platform scope toggle, but restyle using shared segmented controls
- align filter bar styling with the shared toolbar pattern
- normalize record table spacing and selected row state
- use a consistent inspector panel surface treatment

### Definition of done

- Usage and Audit feel related, not like separate mini-products

## 11. Workstream H - Settings And Admin Migration

### Objective

Normalize structured management pages after the main shell and table system are in place.

### Target files

- `web/src/app/settings/page.tsx`
- `web/src/app/admin/admin-client-page.tsx`

### Tasks

- move both pages to shared page header, surface, and table primitives
- standardize forms, policy blocks, and settings group spacing
- align admin monitoring panels with the approved visual language
- replace any one-off tooltip styling with the shared tooltip primitive

### Definition of done

- Settings and Admin feel stable and system-like, not improvised

## 12. Proposed Shared File Structure

One possible target structure:

- `web/src/components/ui/app-shell.tsx`
- `web/src/components/ui/sidebar-nav.tsx`
- `web/src/components/ui/platform-appbar.tsx`
- `web/src/components/ui/page-header.tsx`
- `web/src/components/ui/surface.tsx`
- `web/src/components/ui/button.tsx`
- `web/src/components/ui/action-link.tsx`
- `web/src/components/ui/chip.tsx`
- `web/src/components/ui/status-badge.tsx`
- `web/src/components/ui/tabs.tsx`
- `web/src/components/ui/tooltip.tsx`
- `web/src/components/ui/data-table.tsx`
- `web/src/components/ui/table-toolbar.tsx`
- `web/src/components/ui/empty-state.tsx`
- `web/src/components/ui/metric-card.tsx`

The exact structure can vary, but the shared UI layer should be explicit.

## 13. Rollout Phases

### Phase 1 - Foundation

- tokens
- shell
- base typography
- button and surface primitives

### Phase 2 - Operational primitives

- chips
- badges
- tabs
- tables
- tooltips
- metric cards

### Phase 3 - Primary pages

- Projects
- Project detail

### Phase 4 - Secondary management pages

- Usage
- Audit
- Settings
- Admin

### Phase 5 - Cleanup and consistency

- remove deprecated old components
- reduce duplicated utility styling
- unify states and edge cases

## 14. Testing And QA Expectations

### Visual QA

For each migrated page, verify:

- shell consistency
- spacing consistency
- row height consistency
- state colors and badges
- truncation and tooltip behavior
- responsive behavior

### Functional QA

Verify:

- sidebar collapse persistence
- tab switching
- keyboard navigation
- pagination behavior
- empty states
- long text behavior

### Regression coverage

Keep and expand tests around:

- `web/src/components/pagination.test.tsx`
- `web/src/components/project-card.test.tsx` or its replacement
- `web/src/components/prompt-review-panel.test.tsx`
- `web/src/components/run-detail.test.tsx`
- `web/src/components/trace-detail.test.tsx`
- `web/src/components/trend-chart.test.tsx`

New shared primitives should get focused tests where behavior matters.

## 15. Definition Of Success

The migration is successful when:

- authenticated pages share one shell
- visual language is consistent across all main modules
- dense operational pages use one table/list grammar
- actions and states feel predictable
- frontend work no longer needs page-by-page design reinterpretation

## 16. Recommended First Execution Slice

If the team wants a smallest high-value first slice, do this:

1. Update `web/src/app/globals.css` with approved tokens
2. Replace `Navbar` with the new app shell
3. Build shared `PageHeader`, `Surface`, `Button`, `Chip`, `StatusBadge`
4. Migrate `Projects`
5. Migrate `Project detail`

This slice will establish the visual system for the rest of the product.
