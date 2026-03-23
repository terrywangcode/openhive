# Web Dashboard Module

## What This Directory Is
OpenHive Web Dashboard. Lightweight monitoring panel — only does what Feishu can't.
Development starts at Week 5.

## Design Docs
See `internal-docs/ui-ux-design.md` for wireframes and interaction specs.

## Tech Stack
- Next.js 14+ (App Router)
- shadcn/ui (base components — don't reinvent)
- ECharts (charts)
- Feishu OAuth 2.0 (login)

## Pages
1. `/projects` — Project overview (home)
2. `/projects/[id]` — Project detail (trend charts + Scout list + change history)
3. `/admin` — Platform admin (admin only: authorized users + invite codes)
4. `/audit` — Audit log (Prompt change diff viewer)

## Red Lines
- **Read-mostly.** Write operations should go through Feishu chat (talking to Keeper is more natural than forms).
- **No chat functionality.** Dashboard MUST NOT implement Keeper conversations (avoids duplicating Feishu).
- **API types imported from `packages/shared/`.** Never define API interfaces manually.
- **Call Gateway's existing REST API.** No separate backend, no BFF.
- **Admin pages require permission check.** Non-admin roles cannot access `/admin`.

## Backend Interaction
- All data fetched via `lib/api.ts` calling Gateway's `/api/*` endpoints.
- Login: Feishu OAuth → get feishu_user_id → check platform_authorized_users table.
- API response types defined in `packages/shared/api_types.ts`.
