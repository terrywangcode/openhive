# Shared API Contracts

OpenHive treats FastAPI OpenAPI as the canonical source of truth for
dashboard-facing API contracts and the first generated runtime event slices.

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
- Sandbox runtime event envelopes and payload variants are owned by the backend
  response models and generated into TypeScript through the same workflow.

## Update path

- Change the backend request or response model.
- Regenerate the OpenAPI snapshot and TypeScript types with `make sync-types`.
- Update frontend code only for behavior or rendering changes, not for manual
  contract mirroring.
- Verify the generated artifacts are in sync with:

```bash
cd server && .venv/bin/python scripts/check_api_contracts.py
```

## Runtime event evolution

- The current generated runtime-event slice is the sandbox dev-task stream and
  polling envelope exposed by `server/hive/container/sandbox_api.py`.
- `event_kind` is the stable discriminator. Add new payload shapes by adding a
  new event model in Python and regenerating types; do not widen existing
  payload variants into untyped dict access in the frontend.
- Polling and streaming payloads share the same event envelope so TypeScript
  consumers can use one generated union for both delivery modes.
