# OpenHive Dashboard UI Harness

This document is the compact operating harness for dashboard UI work under
`web/`.

It exists so future frontend development does not rely on agent memory,
individual taste, or page-by-page reinterpretation of the prototype.

Use this document when editing authenticated dashboard UI in:

- `web/src/app/projects/**`
- `web/src/app/usage/**`
- `web/src/app/audit/**`
- `web/src/app/settings/**`
- `web/src/app/admin/**`
- `web/src/app/extensions/**`
- shared dashboard components in `web/src/components/**`

Read this together with:

- `design-prototypes/dashboard-concept-v2_1/DESIGN_SYSTEM.md`
- `design-prototypes/dashboard-concept-v2_1/PROTOTYPE_TO_PRODUCTION_MAPPING.md`
- `design-prototypes/dashboard-concept-v2_1/IMPLEMENTATION_TASK_CHECKLIST.md`

## 1. Product Positioning

OpenHive dashboard UI is a management console.

It should feel:

- calm
- precise
- operational
- modern but restrained

It should not feel like:

- a marketing page
- a BI showcase
- a card-heavy executive dashboard
- a collection of unrelated internal tools

## 2. Non-Negotiable UI Rules

- One authenticated shell across dashboard modules.
- One visual language across Projects, Project detail, Usage, Audit, Settings,
  Admin, and future dashboard modules.
- Shared primitives first; page-local styling second.
- Compact typography and medium-density spacing.
- Neutral color system with controlled semantic accents.
- Explicit interactions over clever hidden affordances.

If a new page cannot fit these rules, update the harness before or alongside the
implementation.

## 3. Shell Rules

All authenticated dashboard pages should inherit one shell:

- left sidebar
- top app bar
- content canvas

Rules:

- Do not introduce a different shell for a new dashboard module.
- Keep page identity inside the content canvas, not by changing shell style.
- Sidebar behavior must be consistent across modules.
- Collapsed state should persist.
- Collapsed-state interaction must not trigger flicker or temporary expansion.

## 4. Navigation Rules

- Use grouped navigation sections.
- Each primary nav item gets one icon.
- Badge counts are optional and should appear only when meaningful.
- Navigation labels, icons, and hover behavior must align across pages.
- At tablet widths, prefer a compact icon rail instead of prematurely stacking
  the entire shell vertically.

## 5. Layout Rules

### Page header

Each major dashboard page should use one compact page-header pattern:

- kicker
- title
- short subtitle
- sparse action group

Rules:

- Titles stay compact.
- Subtitles stay short and operational.
- Actions are few and high-signal.
- Page headers should orient, not dominate.

### Surfaces

Use one surface system for cards, panels, and sections.

Rules:

- Primary content uses bordered white or near-white surfaces.
- Surface spacing and header spacing should stay consistent.
- Avoid inventing new panel treatments for each page.

### Tables and lists

Use one operational table/list grammar across dashboard modules.

Rules:

- Shared row density
- Shared primary/secondary text hierarchy
- Shared selected-row and hover treatment
- Shared pagination placement
- Shared empty-state treatment

Do not create a custom table pattern for a single page unless it becomes a new
shared primitive.

## 6. Typography Rules

- Keep hierarchy compact.
- Prefer semibold for titles and key actions.
- Keep metadata and helper text understated but readable.
- Avoid oversized hero typography in authenticated pages.
- Use monospaced text only for IDs, codes, and system strings.

Target hierarchy:

- page title: compact
- surface title: compact
- body copy: short and readable
- labels and metadata: subtle but still legible

## 7. Color And State Rules

- Most of the UI should be neutral.
- Accent should be restrained and operational.
- Warning is for review-needed states.
- Danger is for destructive or critical states.
- Do not communicate state through color alone; pair with copy, label, or icon.

## 8. Interaction Rules

- All clickable controls should present clear hover and pointer affordance.
- Buttons, links, tabs, chips, and pagination controls should share one
  interaction language.
- Full-row click is allowed only when the row itself is truly the main target.
- Prefer explicit action links or buttons in dense tables.
- Tooltip should be used for overflow recovery and small clarifications, not as
  a decorative flourish.
- Modals should use the same surface, spacing, and action-row logic as the rest
  of the dashboard.

## 9. Localization Rules

- Authenticated dashboard language preference belongs in `Settings`.
- Do not add a persistent global language switch to the app bar.
- On first visit, dashboard language may follow browser locale if supported.
- Once the user explicitly chooses a language, persist that preference.
- New copy should be added in a way that can scale beyond two languages.

## 10. Responsive Rules

There are three intended responsive states:

- desktop shell
- tablet compact-sidebar shell
- smaller stacked shell

Rules:

- Keep dashboard information density usable at tablet widths.
- Do not waste vertical space with oversized shell chrome on narrower screens.
- Table rows may stack on small screens, but the interaction grammar should stay
  recognizable.
- Responsive exceptions should be shared, not page-specific.

## 11. Implementation Rules

When building dashboard UI, prefer this order:

1. tokens
2. shell/layout primitives
3. shared UI primitives
4. table/list primitives
5. page implementation

Preferred shared primitives include:

- `AppShell`
- `SidebarNav`
- `PlatformAppbar`
- `PageHeader`
- `Surface`
- `Button`
- `Chip`
- `StatusBadge`
- `Tabs`
- `Tooltip`
- `DataTable`
- `TableToolbar`
- `TablePagination`
- `Modal`

## 12. Review Checklist

Before considering a dashboard UI task done, verify:

- Does it use the existing shell correctly?
- Does it reuse shared primitives instead of adding page-local patterns?
- Does spacing match the established dashboard rhythm?
- Does typography match the compact management-console hierarchy?
- Does table/list density match Projects, Usage, Audit, and Admin?
- Does hover and click behavior clearly communicate interactivity?
- Does localization behavior follow the `Settings`-owned preference model?
- Does responsive behavior preserve the approved shell logic?

## 13. Escalation Rule

If a requested dashboard feature appears to require a new visual pattern,
component type, or shell exception:

- first check whether an existing shared primitive can cover it
- if not, update the harness docs and shared component layer before shipping the
  page-specific implementation

That rule is what keeps the dashboard from drifting into multiple inconsistent
mini-systems.
