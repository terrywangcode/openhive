<!-- BEGIN:nextjs-agent-rules -->
# This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` before writing any code. Heed deprecation notices.
<!-- END:nextjs-agent-rules -->

## Read Before Editing

- Read the repo root `AGENTS.md`
- Read `LESSONS.md` for frontend and E2E pitfalls
- Follow this file for web-specific rules
- If the task touches authenticated dashboard UI, also read:
  - `web/DASHBOARD_UI_HARNESS.md`
  - `design-prototypes/dashboard-concept-v2_1/DESIGN_SYSTEM.md`
  - `design-prototypes/dashboard-concept-v2_1/PROTOTYPE_TO_PRODUCTION_MAPPING.md`
  - `design-prototypes/dashboard-concept-v2_1/IMPLEMENTATION_TASK_CHECKLIST.md`

## Web Stack

- Next.js 16 App Router
- React 19
- TypeScript in strict mode
- Tailwind CSS v4
- TanStack Query v5 for server state
- ECharts 6 for charts

## Working Rules

- Import shared API types from `packages/shared/`; do not redefine backend contracts locally.
- Route API access through the project API layer instead of ad hoc component fetch calls.
- Use TanStack Query for server state. Do not mirror fetched server data in local component state unless there is a clear UI-only reason.
- Avoid `any`. Use `unknown` and narrow.
- Avoid unchecked `as` assertions. If one is unavoidable against generated/shared API types, keep it local and explain why.
- Preserve the existing dashboard visual language unless the task is explicitly a design overhaul.

## Dashboard UI Harness

Apply these rules for authenticated dashboard surfaces such as:

- `web/src/app/projects/**`
- `web/src/app/usage/**`
- `web/src/app/audit/**`
- `web/src/app/settings/**`
- `web/src/app/admin/**`
- `web/src/app/extensions/**`
- shared dashboard components under `web/src/components/**`

Core rule: dashboard UI work must extend one management-console system, not add
page-specific visual dialects.

- Prefer shared primitives over page-local utility clusters.
- Reuse one shell, one page-header pattern, one surface system, and one
  table/list rhythm across dashboard pages.
- Keep typography compact and restrained; do not introduce marketing-style hero
  treatments into authenticated pages.
- Keep shell behavior consistent: the sidebar stays fixed while the right-side
  app bar and page body scroll together.
- Keep color mostly neutral; use semantic warning and danger states sparingly.
- Put language preference in `Settings`; do not add a persistent app-bar
  language toggle for authenticated dashboard pages.
- Preserve the approved browser-language-first behavior: first visit can follow
  browser locale, but an explicit user choice must persist.
- Do not make a full table row clickable unless that is the real primary
  interaction; prefer explicit links or buttons.
- Do not ship dense operational tables that depend on horizontal scrolling for
  primary usability; long IDs and system strings should wrap, and smaller
  screens should use a mobile card/list fallback when needed.
- Prefer explicit action buttons over passive placeholder text in action
  columns.
- Let save/submit buttons reflect form state: pristine forms should stay
  low-emphasis or disabled, and dirty forms may promote the explicit save
  action to primary.
- Keep dashboard copy scenario-agnostic; remove business-specific demo modules,
  sector labels, and vertical-specific language from core surfaces.
- First-class dashboard modules should have a real navigation entry; contextual
  detail pages should still expose a clear return path.
- Tooltip behavior should appear for truncated content, not as decoration.
- Responsive behavior should preserve the approved shell logic:
  - compact sidebar rail at tablet widths
  - stacked shell only at smaller widths
- If repeated UI fixes emerge from parity work, fold them back into shared
  primitives and the harness instead of patching multiple pages independently.
- For live-preview preference flows such as language, distinguish immediate UI
  preview from explicit persistence.

## Preferred Implementation Path For Dashboard UI

When adding or revising dashboard UI, prefer this order:

1. shared tokens in `web/src/app/globals.css`
2. shared shell/layout primitives
3. shared UI primitives under `web/src/components/ui/`
4. shared data-table/list primitives
5. page migration or feature work

Do not skip directly to page-local styling if the same pattern is expected to
repeat elsewhere.

## Dev Commands

Run from `web/`:

- `npm run dev`
- `npm run build`
- `npm run lint`
- `npm run test`
- `npm run test:e2e`

## Red Lines

- Do not bypass the Next.js proxy/rewrite setup with hardcoded cross-origin API URLs in development.
- Do not store auth tokens in `localStorage`; auth is cookie-based.
- Do not introduce raw fetch logic in many components when the shared API helper can own error handling and typing.
- Do not manually duplicate server-owned enums or response shapes in frontend code.
- Do not introduce a second dashboard shell for a new module when the main shell
  can be extended.
- Do not add page-specific button, table, or badge styles if a shared primitive
  should own that pattern.
- Do not ship a new dashboard page with spacing, density, or interaction rules
  that visibly diverge from `web/DASHBOARD_UI_HARNESS.md` without updating the
  harness docs first.
