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
- Sidebar stays fixed while the right-side app bar and page body scroll together.
- Avoid detached inner nav bars that remain fixed while adjacent content scrolls.
- Main content should use the available viewport width on large screens unless a
  narrower max-width is required by the content type itself.

## 4. Navigation Rules

- Use grouped navigation sections.
- Each primary nav item gets one icon.
- Badge counts are optional and should appear only when meaningful.
- Navigation labels, icons, and hover behavior must align across pages.
- At tablet widths, prefer a compact icon rail instead of prematurely stacking
  the entire shell vertically.
- First-class dashboard modules such as Projects, Usage, Audit, Settings,
- First-class dashboard modules such as Projects, Monitoring, Audit, Account,
  Extensions, and Admin should have an explicit sidebar entry.
- Deep detail routes may use contextual entry points, but they should still
  offer a clear way back to their parent surface.
- Project child routes should be discoverable either through workspace tabs or
  through a clearly intentional contextual action; avoid orphaned subpages.
- Authenticated users who lack permission for a dashboard route should see a
  truthful denied state with safe recovery links instead of a silent redirect
  to another module.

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
- Prefer one compact card rhythm: rounded corners, subtle borders, restrained
  shadows, and neutral fills.
- Mixed two-column layouts must degrade cleanly; do not let secondary inspector
  panes squeeze primary content into unreadable widths.
- When an inspector or detail panel contains long system text, the body should
  own the full available width and badges should not steal reading width on
  tablet-sized layouts.

### Tables and lists

Use one operational table/list grammar across dashboard modules.

Rules:

- Shared row density
- Shared primary/secondary text hierarchy
- Shared selected-row and hover treatment
- Shared pagination placement
- Shared empty-state treatment
- Long IDs, trace values, project IDs, and monospace fields must wrap instead
  of forcing horizontal overflow.
- Do not rely on truncation for operationally important identifiers if a wrapped
  layout is feasible.
- Dense desktop tables should use explicit action buttons or links, not passive
  placeholder text such as "Select row".
- If a table cannot remain readable on smaller screens, provide a shared mobile
  card/list fallback instead of shipping a horizontal scrollbar as the primary
  experience.

Do not create a custom table pattern for a single page unless it becomes a new
shared primitive.

## 6. Typography Rules

- Keep hierarchy compact.
- Prefer semibold for titles and key actions.
- Keep metadata and helper text understated but readable.
- Avoid oversized hero typography in authenticated pages.
- Use monospaced text only for IDs, codes, and system strings.
- Long event payloads or audit/change descriptions should use compact headings
  plus subordinate detail text, not oversized headline treatment.
- Business copy must stay scenario-agnostic; do not ship business-specific demo
  modules, sample sectors, or vertical-specific terminology in the core
  dashboard.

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
- Risky actions must follow one shared taxonomy:
  - low-risk: immediate actions with undo-safe or clearly reversible impact do
    not need a confirmation dialog
  - destructive: deletes, unassignments, secret clears, and other durable
    removals must use the shared `RiskyActionDialog`
  - governed-approval: approvals, rejections, retries, and other review
    decisions with cross-surface impact should also use `RiskyActionDialog`,
    with role-aware copy and any required reason or confirmation phrase
- Primary dark buttons must keep sufficient contrast, including white text when
  using dark fills.
- Button size, corner radius, icon size, and spacing should come from shared
  primitives; avoid page-local button dialects.
- Sidebar toggles and other chrome controls need the same hover/background
  affordance as primary in-page controls.
- Save and submit actions should reflect form state; pristine forms should not
  use the same visual emphasis as dirty forms.
- When a form becomes dirty, the explicit save action may promote from
  secondary to primary to signal pending unsaved work.
- For preference flows that support live preview plus explicit persistence, the
  UI must distinguish “previewed” from “saved”.

## 9. Localization Rules

- Authenticated dashboard language preference belongs in `Account`.
- Global account-level preferences should use `Account` language in the shell;
  reserve project-level `Configuration` for project-specific controls.
- Use `Monitoring` for usage-plus-observability surfaces rather than treating
  token reporting as an isolated billing page.
- Do not add a persistent global language switch to the app bar.
- On first visit, dashboard language may follow browser locale if supported.
- Once the user explicitly chooses a language, persist that preference.
- New copy should be added in a way that can scale beyond two languages.
- Dashboard language may preview immediately on selection, but persistent
  preference still requires an explicit saved state.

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
- Audit inspectors, project summaries, admin actions, and other text-heavy
  panels should prefer wrapping and stacking over clipping or overflow.
- If a page introduces a mobile card fallback for one operational list, reuse
  the same structural grammar on related dashboard pages when the content shape
  is similar.

## 10.5 Project Console Structure

Project-level navigation should read like a console, not a loose set of tabs.

- Treat `Local Chat` as a first-class project module.
- Group project navigation into clear console domains such as workflows,
  observation, governance, and configuration.
- Keep `Configuration` as the clear home for channels, agent routing, and
  policy settings.
- Keep `Monitoring` as the clear home for runs, sessions, traces, and usage
  rollups when those surfaces are project-scoped.
- Archived project workspaces should switch to one shared read-only treatment: keep
  overview, runs, sessions, monitoring, and settings reachable, but hide or gate
  modules that would mutate live runtime state such as Local Chat, prompt review,
  and dev-task approval.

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
- `SearchField`
- `SelectField`
- shared field-size tokens in `field-styles`

When a repeated rule emerges from bug-fixing, fold it back into a shared
primitive instead of patching multiple pages independently. Examples include:

- button size and icon rhythm
- long-text wrapping for data cells and inspector fields
- mobile card fallbacks for wide tables
- shell scroll behavior and sticky workspace navigation

## 12. Review Checklist

Before considering a dashboard UI task done, verify:

- Does it use the existing shell correctly?
- Does it reuse shared primitives instead of adding page-local patterns?
- Does spacing match the established dashboard rhythm?
- Does typography match the compact management-console hierarchy?
- Does table/list density match Projects, Usage, Audit, and Admin?
- Does hover and click behavior clearly communicate interactivity?
- Do save and submit controls correctly reflect pristine versus dirty form
  state?
- Does localization behavior follow the `Settings`-owned preference model?
- Does responsive behavior preserve the approved shell logic?
- Do long identifiers and audit-style payloads wrap without creating horizontal
  scrollbars?
- If the page is first-class, does it have a real navigation entry and an
  obvious return path?
- Has scenario-specific or demo-specific wording been removed from the core
  product surface?
- If a new responsive pattern was introduced, was it tested or codified as a
  shared primitive?
- Has the design regression gate passed when the change affects authenticated
  dashboard layout, density, mobile interaction targets, or page copy?

Design regression gate:

- Run `npm run test:design` from `web/`.
- The gate captures mobile dashboard metrics and screenshots under
  `.artifacts/design-regression/`.
- It fails if captured mobile dashboard routes introduce horizontal overflow,
  sub-44px tap targets, or default-state copy above the route threshold.
- Desktop admin density intentionally remains compact; this gate protects the
  mobile accessibility and scannability baseline.

## 13. Escalation Rule

If a requested dashboard feature appears to require a new visual pattern,
component type, or shell exception:

- first check whether an existing shared primitive can cover it
- if not, update the harness docs and shared component layer before shipping the
  page-specific implementation

That rule is what keeps the dashboard from drifting into multiple inconsistent
mini-systems.
