# OpenHive Dashboard

This package contains the Next.js dashboard for OpenHive.

## What it covers in preview

- username/password dashboard login
- project list and project creation
- project detail, sessions, runs, usage, and settings pages
- admin user management and invite-code management
- same-origin API access through the Next.js proxy layer

## Local development

From `web/`:

```bash
npm install
npm run dev
```

The dashboard expects the backend at `http://localhost:8080`. The supported
local and Kubernetes paths keep browser requests same-origin and proxy `/api/*`
and `/healthz` through the dashboard server.

## Production packaging

Build the standalone dashboard image from the repo root:

```bash
docker build -f Dockerfile.web -t openhive-dashboard:dev .
```

The production container:

- builds Next.js with `output: "standalone"`
- starts `server.js` on port `3000`
- uses `HIVE_GATEWAY_INTERNAL_URL` to proxy same-origin dashboard API traffic to Gateway
- exposes `GET /dashboard-healthz` for container and Kubernetes probes

## Verification commands

```bash
npm test
npm run build
```

The production build is intentionally offline-safe and does not depend on
downloading Google Fonts.

## More context

- root setup guide: [`../docs/getting-started.md`](../docs/getting-started.md)
- Kubernetes deployment path: [`../docs/deploy-k8s.md`](../docs/deploy-k8s.md)
- repo overview: [`../README.md`](../README.md)
