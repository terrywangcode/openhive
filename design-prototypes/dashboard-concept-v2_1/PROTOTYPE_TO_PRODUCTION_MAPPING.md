# OpenHive Prototype To Production Mapping

This document is the implementation bridge between the approved static prototype
in `design-prototypes/dashboard-concept-v2_1/` and the real dashboard in
`web/`.

Use it together with:

- `design-prototypes/dashboard-concept-v2_1/DESIGN_SYSTEM.md`
- `design-prototypes/dashboard-concept-v2_1/FRONTEND_IMPLEMENTATION_PLAN.md`
- `design-prototypes/dashboard-concept-v2_1/IMPLEMENTATION_TASK_CHECKLIST.md`

The design spec defines the rules. The implementation plan defines rollout
order. This document defines the actual page, component, and behavior mapping
that frontend work should follow.

## 1. Mapping Principles

- Treat the prototype as the visual and interaction reference, not as production
  architecture.
- Rebuild the UI with reusable React components instead of copying prototype
  HTML structure literally.
- Preserve shared behaviors across pages even when data shape or page content
  differs in the real app.
- Keep product code changes scoped to shared primitives first, page migration
  second.
- Do not restyle one page in isolation if the same pattern exists elsewhere.

## 2. Source Of Truth By Layer

| Layer | Prototype source | Production target |
| --- | --- | --- |
| Visual tokens | `styles.css` | `web/src/app/globals.css` plus shared semantic classes or tokens |
| Mock page structure | `*.html` files | route files under `web/src/app/` |
| Static interactions | `app.js` | React state, app hooks, shared UI behavior components |
| Product rules | `DESIGN_SYSTEM.md` | enforced through shared components and code review |

## 3. Global Shell Mapping

| Prototype pattern | Prototype source | Production target | Notes |
| --- | --- | --- | --- |
| Left sidebar with grouped nav | shared shell in all prototype HTML pages | `web/src/app/layout.tsx`, `web/src/components/navbar.tsx` or a replacement shell component | Replace the current top-nav-first layout with one authenticated app shell |
| Top app bar with workspace context | shared shell in all prototype HTML pages | new `PlatformAppbar` component under `web/src/components/ui/` | Keep page title out of the app bar |
| Stable content canvas | `.platform-canvas` in `styles.css` | shell-level content wrapper | Every authenticated page should inherit one canvas width and padding model |
| Sidebar collapse and persistence | `app.js` localStorage behavior | client shell state in React | Persist collapsed state and avoid expand-collapse flash while interacting |

### Recommended production primitives

- `AppShell`
- `SidebarNav`
- `PlatformAppbar`
- `PageCanvas`

## 4. Page Mapping

### 4.1 Projects

| Prototype reference | Production route | Current real files | Production direction |
| --- | --- | --- | --- |
| `projects.html` | `/projects` | `web/src/app/projects/page.tsx`, `web/src/app/projects/projects-client-page.tsx`, `web/src/components/project-card.tsx` | Replace the current card-oriented layout with an operations list built from shared table and toolbar primitives |

Keep from prototype:

- compact page header with sparse actions
- healthy platform status banner
- list-first project index
- explicit row actions instead of whole-row navigation
- create-project modal using shared modal and form primitives

Do not port literally:

- hardcoded mock metrics
- static right-rail copy blocks unless the real page still needs them

### 4.2 Project Workspace

| Prototype reference | Production route | Current real files | Production direction |
| --- | --- | --- | --- |
| `project-detail.html` | `/projects/[id]` and child routes | `web/src/app/projects/[id]/page.tsx`, `web/src/app/projects/[id]/project-detail-client-page.tsx` | Consolidate the current project experience into one shared workspace grammar with a stable header, summary strip, local tabs, and compact operational modules |

Related production routes already present:

- `/projects/[id]/sessions`
- `/projects/[id]/runs`
- `/projects/[id]/prompts`
- `/projects/[id]/settings`
- `/projects/[id]/usage`

Prototype-to-production guidance:

- Keep the project header summary strip, but make the summary chips reusable
- Use one local tab system for `Overview`, `Sessions`, `Runs`, `Prompt Review`,
  `Project Settings`, and `Usage`
- Reuse existing real components where possible instead of rebuilding them:
  - `conversation-transcript.tsx`
  - `prompt-review-panel.tsx`
  - `run-detail.tsx`
  - `trace-detail.tsx`
  - `trend-chart.tsx`

### 4.3 Usage

| Prototype reference | Production route | Current real files | Production direction |
| --- | --- | --- | --- |
| `usage.html` | `/usage` | `web/src/app/usage/page.tsx`, `web/src/components/trend-chart.tsx` | Move the page onto the shared page-header, KPI-strip, chart-shell, and table system |

Keep from prototype:

- compact date-range controls
- top summary strip plus KPI cards
- chart and breakdown surfaces that share the same spacing rules
- truncation with tooltip for dense table cells

### 4.4 Audit

| Prototype reference | Production route | Current real files | Production direction |
| --- | --- | --- | --- |
| `audit.html` | `/audit` | `web/src/app/audit/page.tsx`, `web/src/components/change-diff.tsx`, `web/src/components/pagination.tsx` | Use one review workflow with scope toggle, compact filters, normalized record table spacing, and a consistent inspector panel |

Keep from prototype:

- project scope / platform scope toggle
- row selection plus inspector pattern
- compact pagination
- denser record rows with clear primary and secondary text hierarchy

### 4.5 Settings

| Prototype reference | Production route | Current real files | Production direction |
| --- | --- | --- | --- |
| `settings.html` | `/settings` | `web/src/app/settings/page.tsx` | Keep settings simple and structured, using the same page header and surface system as other pages |

Keep from prototype:

- account security grouped in one primary surface
- language preference inside settings, not in the global app bar
- browser-language default on first visit, user preference persisted after manual selection

### 4.6 Admin

| Prototype reference | Production route | Current real files | Production direction |
| --- | --- | --- | --- |
| `admin.html` | `/admin` | `web/src/app/admin/page.tsx`, `web/src/app/admin/admin-client-page.tsx` | Keep Admin as a structured management page, not a special visual theme |

Keep from prototype:

- compact overview cards
- Queen monitor section
- invite-code list treatment
- authorized-user table following the same table density as Projects, Usage, and Audit

## 5. Token Mapping

Prototype token migration should happen before major page restyling.

| Prototype token | Production meaning | Implementation note |
| --- | --- | --- |
| `--bg`, `--panel`, `--panel-muted`, `--panel-tint` | app background and surface layers | define as semantic global tokens in `web/src/app/globals.css` |
| `--line`, `--line-strong` | borders and separators | use for inputs, surfaces, hover states, and selected rows |
| `--text`, `--text-soft`, `--text-faint` | primary, secondary, tertiary text | keep one text hierarchy across all pages |
| `--accent`, `--accent-soft` | primary emphasis and selected backgrounds | do not create page-specific highlight colors |
| `--warn`, `--warn-soft`, `--danger`, `--danger-soft` | semantic states | badges, alerts, destructive controls only |
| radius and spacing tokens | chrome consistency | use semantic spacing/radius variables instead of per-page utility drift |

## 6. Component Mapping

### 6.1 Components to introduce

| Prototype pattern | Production component |
| --- | --- |
| page header with kicker, title, subtitle, actions | `PageHeader` |
| bordered white panel | `Surface` |
| compact pills and soft status chips | `Chip`, `StatusBadge` |
| app shell navigation | `SidebarNav`, `PlatformAppbar` |
| KPI blocks | `MetricCard`, `MetricStrip` |
| dense operational table | `DataTable`, `DataRow`, `TableToolbar`, `TablePagination` |
| small truncation tooltip | `Tooltip` |
| create-project modal | `Modal`, `FormField`, `SelectField`, `TextField` |
| local workspace tabs | `Tabs` |

### 6.2 Existing components to adapt

| Current component | Likely outcome |
| --- | --- |
| `web/src/components/navbar.tsx` | absorb into new shell or replace with shell primitives |
| `web/src/components/project-card.tsx` | deprecate or narrow to non-index contexts |
| `web/src/components/pagination.tsx` | adapt into shared compact pagination |
| `web/src/components/agent-status.tsx` | restyle into shared status badge language |
| `web/src/components/trend-chart.tsx` | keep, but wrap in shared chart shell and header patterns |
| `web/src/components/change-diff.tsx` | align spacing and typography with shared surfaces |
| `web/src/components/prompt-review-panel.tsx` | keep behavior, restyle surface and action hierarchy |
| `web/src/components/run-detail.tsx` | keep behavior, align chrome and density |
| `web/src/components/trace-detail.tsx` | keep behavior, align chrome and density |
| `web/src/components/conversation-transcript.tsx` | keep behavior, align spacing and tabs system |

## 7. Behavior Mapping

### 7.1 Shared behavior rules

| Prototype behavior | Production rule |
| --- | --- |
| collapsed sidebar persists | store user preference locally for authenticated shell |
| no sidebar flicker while collapsed | interactions in collapsed mode must not force temporary expansion |
| tooltips appear only for truncated content | measure overflow before showing tooltip |
| row click behavior is explicit | do not make a whole row clickable when only one primary action exists |
| hover shows clickable affordance | all interactive controls must use pointer cursor and hover feedback |
| language preference is in settings | do not reintroduce a global language switch button in the app bar |
| browser language is default only on first visit | once the user selects a language, that preference wins |

### 7.2 Production implementation candidates

- sidebar state hook in the shell layer
- shared tooltip primitive with overflow detection
- shared table row component that supports:
  - static row
  - interactive row
  - active row
- one localization preference flow shared by settings and app boot logic

## 8. Table And List Mapping

The prototype now establishes one operational rhythm. Production should keep the
same rules across pages.

| Pattern | Production expectation |
| --- | --- |
| header-to-table spacing | one shared spacing rule |
| row padding and radius | one shared table density scale |
| primary line plus secondary line | reuse a shared cell layout primitive |
| text truncation | ellipsis plus tooltip on overflow |
| pagination placement | always below the table in one compact control row |
| empty state | use a shared empty-state component, not page-specific ad hoc copy blocks |

## 9. Responsive Mapping

The prototype has two important responsive shell states:

- compact icon-rail sidebar around tablet widths
- stacked mobile shell at smaller widths

Production should preserve that intent:

- around tablet widths, keep the sidebar compact instead of pushing the whole
  shell into a tall top block too early
- at smaller widths, stack shell regions and reduce non-essential support copy
- table behavior should degrade into stacked rows consistently, not page by
  page

## 10. Recommended Execution Sequence

If the team starts implementation after prototype approval, use this order:

1. global tokens in `web/src/app/globals.css`
2. authenticated shell in `web/src/app/layout.tsx`
3. shared UI primitives under `web/src/components/ui/`
4. table/list system
5. Projects page migration
6. Project workspace migration
7. Usage and Audit migration
8. Settings and Admin normalization
9. cleanup of deprecated page-specific styling

## 11. Definition Of Ready For Engineering

The team is ready to begin real implementation when:

- `DESIGN_SYSTEM.md` is accepted as the visual and UX contract
- this mapping document is accepted as the implementation bridge
- shared primitives are agreed before page migration starts
- page owners know which current production files they will replace or adapt

## 12. Definition Of Done For Migration

A page migration should be considered complete only when:

- it uses the shared shell and page header system
- it uses shared surface, button, badge, and table primitives
- spacing and density match the approved prototype direction
- language and interaction behavior follow the shared rules
- the page no longer depends on one-off styling that duplicates a shared pattern
