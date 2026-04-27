# Shared API Contracts

OpenHive treats FastAPI OpenAPI as the canonical source of truth for
dashboard-facing API contracts and the first generated runtime event slices.
`packages/shared/api_types.py` remains the main shared-model source, but the
final frontend contract is the generated OpenAPI export plus its TypeScript
mirror.

## Generated artifacts

- OpenAPI snapshot: `packages/shared/dashboard_openapi.json`
- Generated TypeScript types and `paths` map: `packages/shared/api_types.ts`
- Stable web import shim: `web/src/types/api.ts`
- Typed frontend client helper: `web/src/lib/api-client.ts`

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
- Path params, query params, request bodies, and success-response envelopes are
  also generated into TypeScript through the exported `paths` interface.
- Sandbox runtime event envelopes and payload variants are owned by the backend
  response models and generated into TypeScript through the same workflow.
- Sandbox dev-task artifact metadata and patch/test manifests use backend-owned
  recursive JSON aliases, so the frontend sees generated `JsonValue`/`JsonMap`
  types instead of `Record<string, unknown>`.
- Admin account lifecycle transitions such as disable and re-enable are
  backend-owned request/response contracts. Frontend admin UX should consume
  generated `UpdateUserStatusRequest` / `UpdateUserStatusResponse` types
  instead of inventing local lifecycle payloads.
- Project summary and metrics contracts should remain platform-neutral. Use
  names such as `today_signal_count` / `signal_count` in shared contracts.
  Retired business-specific names like `negative_count` should not be accepted
  or reintroduced at the API edge.
- The dev-task runtime event stream endpoint remains intentionally untyped in
  `paths` because it is a streaming response, not a normal JSON envelope.

## Update path

- Change the backend request or response model.
- Regenerate the OpenAPI snapshot and TypeScript types with `make sync-types`.
- Update frontend behavior by consuming the generated `paths` types through
  `web/src/lib/api-client.ts` or the facade in `web/src/lib/api.ts`, not by
  manually mirroring endpoint signatures.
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

## Archived project mutation rejection

Archived projects remain readable for inspection surfaces such as project
detail, runs, sessions, usage, audit, prompt/dev-task history, and read-only
settings views. Project-scoped mutations must fail at the gateway boundary
instead of relying on dashboard hiding alone.

The explicit rejection contract is:

- HTTP status: `409 Conflict`
- Body shape:

```json
{
  "detail": {
    "code": "project_archived_read_only",
    "message": "Project '<project_id>' is archived and read-only. <operation> is unavailable.",
    "project_id": "<project_id>",
    "project_status": "archived"
  }
}
```

Frontend consumers should treat this as a lifecycle-state conflict, not as an
authentication or authorization failure.

## Admin orphaned-project archive results

The Admin maintenance archive endpoint returns a structured result so operators
can follow through on archived projects without reconstructing state from raw
ID lists alone.

- Endpoint: `POST /api/admin/platform/orphaned-projects/archive`
- Response shape:
  - `archived_projects[]` with `project_id` and `project_name`
  - `skipped_projects[]` with `project_id`, optional `project_name`, a stable
    `reason`, and a human-readable `message`
  - legacy `archived_project_ids[]` and `skipped_project_ids[]` for backward
    compatibility during the transition
  - optional `audit_change_id` and `audit_agent_id` when the archive operation
    wrote a platform audit row

Current stable skipped reasons are:

- `project_not_found`
- `already_archived`
- `not_active`
- `runtime_config_present`
- `not_currently_orphaned`

Frontend consumers should prefer the structured lists for rendering inspect and
audit pivots, and treat the legacy ID arrays as compatibility fallback only.

## Project lifecycle discovery

The Projects index now has an explicit lifecycle discovery contract instead of
implying that only active workspaces exist.

- Endpoint: `GET /api/projects`
- Query parameter: repeated `status`
  - allowed values: `active`, `paused`, `archived`
  - omitted `status` keeps the existing default and returns active projects
    only
  - repeat `status` to opt into broader discovery, for example:
    - `/api/projects?status=archived`
    - `/api/projects?status=active&status=archived`
    - `/api/projects?status=active&status=paused&status=archived`

The list response still uses the existing `ProjectSummary` shape. The lifecycle
scope is controlled entirely by the query contract, so dashboard clients can
adopt archived or paused discoverability explicitly instead of receiving a
silent default expansion.
