<!-- BEGIN:nextjs-agent-rules -->
# This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` before writing any code. Heed deprecation notices.
<!-- END:nextjs-agent-rules -->

## Read Before Editing

- Read the repo root `AGENTS.md`
- Read `LESSONS.md` for frontend and E2E pitfalls
- Follow this file for web-specific rules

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
