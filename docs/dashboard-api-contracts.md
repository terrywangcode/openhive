# Dashboard API Contracts

OpenHive treats FastAPI OpenAPI as the canonical source of truth for
dashboard-facing API contracts.

## Generated artifacts

- OpenAPI snapshot: `packages/shared/dashboard_openapi.json`
- Generated TypeScript types: `packages/shared/api_types.ts`
- Stable web import shim: `web/src/types/api.ts`

## Regeneration workflow

From the repo root:

```bash
make sync-types
```

This runs:

```bash
cd server && .venv/bin/python scripts/generate_dashboard_api_types.py
```

## Ownership boundary

- Backend route models and response models live in Python.
- FastAPI OpenAPI is the contract export consumed by the generator.
- The dashboard must not hand-maintain a second copy of server-owned response
  shapes.

## Update path

- Change the backend request or response model.
- Regenerate the OpenAPI snapshot and TypeScript types with `make sync-types`.
- Update frontend code only for behavior or rendering changes, not for manual
  contract mirroring.
