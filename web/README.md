# OpenHive Dashboard

This package contains the Next.js dashboard for OpenHive.

## What it covers in preview

- username/password dashboard login
- project list and project creation
- project detail, sessions, runs, usage, and settings pages
- admin user management and invite-code management
- same-origin API access through Next.js rewrites

## Local development

From `web/`:

```bash
npm install
npm run dev
```

The dashboard expects the backend at `http://localhost:8080`, proxied through local `/api/*` routes.

## Verification commands

```bash
npm test
npm run build
```

The production build is intentionally offline-safe and does not depend on downloading Google Fonts.

## More context

- root setup guide: [`../docs/getting-started.md`](../docs/getting-started.md)
- repo overview: [`../README.md`](../README.md)
