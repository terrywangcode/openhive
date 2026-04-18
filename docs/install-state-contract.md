# OpenHive `install-state.json` v1 Contract

This document defines the implementation-ready v1 contract for
`.openhive/install-state.json`.

It turns the earlier draft into a narrower schema aligned with the current
preview install-mode decision:

- `preview_local` is the supported v1 path
- broader installer modes remain represented explicitly, but they are not part
  of the supported preview flow yet

Related docs:

- [`docs/installation-modes.md`](installation-modes.md)
- [`docs/env-ownership.md`](env-ownership.md)

## File role

`.openhive/install-state.json` is the lifecycle metadata source of truth for
future commands such as:

- `openhive status`
- `openhive config`
- `openhive reconfigure`
- `openhive doctor`
- `openhive update`
- `openhive uninstall`
- `openhive purge`

It describes what OpenHive believes is installed, which resources it manages,
and which install/database ownership model applies.

It must not duplicate raw runtime secrets from `.env`.

## Top-level fields

| Field | Required | Type | Meaning |
| --- | --- | --- | --- |
| `version` | yes | integer | schema version; v1 is `1` |
| `installed` | yes | boolean | whether this directory is considered initialized |
| `ui_language` | yes | enum | persisted CLI language: `zh`, `en`, or `ja` |
| `install_mode` | yes | enum | install ownership model |
| `database_mode` | yes | enum | PostgreSQL ownership model |
| `created_at` | yes | UTC timestamp | first successful setup time |
| `updated_at` | yes | UTC timestamp | last successful mutating lifecycle write |
| `app_env_file` | yes | string | managed runtime env file path, normally `.env` |
| `dashboard_url` | yes | string | resolved dashboard URL |
| `api_url` | yes | string | resolved API URL |
| `features` | yes | object | high-level readiness flags such as `llm_configured` and `feishu_configured` |
| `ports` | yes | object | authoritative preview-local ports tracked for support and diagnostics |
| `paths` | yes | object | repo/data/backup paths used by the install |
| `managed_resources` | yes | object | resources destructive commands may manage |
| `external_resources` | yes | object | dependencies OpenHive may use but must not destroy blindly |
| `integrations` | yes | object | current top-level integration choices, without raw secrets |
| `install_fingerprint` | no | object | optional supportability metadata such as platform or CLI generation |

## Final enum values

### `install_mode`

Allowed values:

- `preview_local`
- `docker_quickstart`
- `existing_postgres`
- `remote_postgres`

`source_dev` is intentionally outside the v1 installer contract. It remains a
contributor workflow, not a user-facing install-state mode.

### `database_mode`

Allowed values:

- `docker_postgres`
- `existing_postgres`
- `remote_postgres`

## Compatibility rules

The compatibility matrix is final for v1:

- `preview_local` -> `docker_postgres`
- `docker_quickstart` -> `docker_postgres`
- `existing_postgres` -> `existing_postgres`
- `remote_postgres` -> `remote_postgres`

Any other pairing is invalid.

## Unknown and missing key behavior

### Unknown keys

- tolerate unknown top-level keys for forward compatibility
- tolerate unknown nested keys inside structured sections for additive evolution
- mutating commands may preserve unknown keys but must not invent meaning for
  them silently

### Missing keys

- `status` and `doctor` should downgrade missing required keys to structured
  warnings where possible
- mutating commands such as `config`, `reconfigure`, `update`, `uninstall`, and
  `purge` should treat missing required keys as validation errors unless they
  are explicitly repairing the state file

## Mutation rules

| Command | Allowed state mutation |
| --- | --- |
| `setup` | creates the file from scratch |
| `config` | updates only affected sections and refreshes `updated_at` |
| `reconfigure` | may rewrite most fields, but must back up the previous file first |
| `status` / `doctor` | read only |
| `update` | may refresh `updated_at`, `install_fingerprint`, URLs, ports, or managed-resource metadata, but must not silently change install ownership |
| `uninstall` | may mark `installed=false` before cleanup, or remove the file only as the final step after non-destructive uninstall is complete |
| `purge` | may delete the file entirely after explicit destructive confirmation |

## Managed-resource boundary

`managed_resources` is the destructive-command boundary.

It defines the files, directories, services, and volumes that OpenHive may
touch during uninstall or purge.

`external_resources` documents dependencies that must never be removed
automatically, especially external PostgreSQL deployments.

## v1 implementation note

For the current preview milestone, the expected concrete state is:

- `install_mode = "preview_local"`
- `database_mode = "docker_postgres"`
- `ports.dashboard = 3000`, `ports.api = 8080`, and `ports.postgres = 5432`
- `.env` ownership is limited by [`docs/env-ownership.md`](env-ownership.md)

The broader enum values remain in the schema so later installer phases do not
need a naming reset.
