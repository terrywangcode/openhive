# OpenHive Installation Modes

This document resolves the install-mode matrix for the current OpenHive preview
path and the planned installer lifecycle.

It exists so `setup`, `status`, `doctor`, `update`, `uninstall`, and related
docs do not drift around ambiguous terms such as `docker_quickstart` or
`source_dev`.

## Current v1 decision

For the current preview and the first narrowed installer milestone, OpenHive
supports one user-facing install mode:

- `preview_local`

`preview_local` means:

- the user works from a repo checkout
- PostgreSQL is managed locally with `docker compose`
- the backend runs from source with `uv`
- the dashboard runs from source with `npm`

This is the path described in `README.md` and `docs/getting-started.md`.

It is intentionally not the same thing as a future full `docker_quickstart`
mode.

## Install-mode matrix

| Install mode | Support status | Packaging/runtime ownership | Database mode | Update responsibility | Uninstall responsibility |
| --- | --- | --- | --- | --- | --- |
| `preview_local` | supported now | operator owns the repo checkout, Python/Node toolchains, backend process, and dashboard process; OpenHive owns the documented repo-local config surfaces and the local PostgreSQL compose service definition | `docker_postgres` | operator still updates the repo checkout and dependencies; `openhive update --yes` is limited to conservative preview-local metadata refresh plus pending migrations and must not silently rewrite unrelated user config | `openhive uninstall --yes` stops managed preview-local services and marks the install inactive while preserving data by default; `openhive purge --confirm "PURGE OPENHIVE"` removes only managed local preview-local resources |
| `docker_quickstart` | deferred | OpenHive will eventually own the full packaged app runtime plus the managed Docker database/services | `docker_postgres` | a future `openhive update` may update packaged app services and migrations | a future `openhive uninstall` may remove managed app containers by default, but must preserve data unless the operator explicitly chooses purge |
| `existing_postgres` | deferred | OpenHive may eventually own app packaging/configuration only; the user or platform team owns PostgreSQL lifecycle | `existing_postgres` | update may touch OpenHive app/runtime assets only | uninstall must never drop or mutate the external database automatically |
| `remote_postgres` | deferred | same as `existing_postgres`, but PostgreSQL is remote and fully external to OpenHive | `remote_postgres` | update may touch OpenHive app/runtime assets only | uninstall must never drop or mutate the remote database automatically |
| `source_dev` | contributor workflow only, not part of the v1 installer contract | contributor owns the repo checkout, local toolchains, and any custom runtime topology | contributor-selected | contributor-driven workflow; not a stable user-facing `update` contract | contributor-driven workflow; not a stable user-facing `uninstall` contract |

## Why `preview_local` is explicit

The current preview path is a hybrid setup. It is not accurate to describe it
as either:

- `docker_quickstart`, because the backend and dashboard are not packaged as a
  full Docker-managed app
- `source_dev`, because the public docs use it as the supported evaluation path,
  not only as a contributor convenience

Making `preview_local` explicit keeps the preview docs honest while leaving room
for a future packaged quickstart.

## Database-mode rules

The narrowed v1 install-mode matrix uses these database rules:

- `preview_local` -> `docker_postgres`
- `docker_quickstart` -> `docker_postgres`
- `existing_postgres` -> `existing_postgres`
- `remote_postgres` -> `remote_postgres`
- `source_dev` -> outside the user-facing installer contract

OpenHive must not claim ownership of a PostgreSQL lifecycle it does not
actually manage.

## Unsupported combinations

The following combinations are not part of the supported preview contract and
should be rejected by future installer UX instead of being described loosely:

- `preview_local` with installer-managed external PostgreSQL
- `docker_quickstart` semantics applied to the current source-run dashboard and backend
- `source_dev` presented as the default public onboarding path
- any uninstall flow that implies OpenHive may drop an externally managed PostgreSQL instance

## Mapping to current docs

The current public setup docs map to `preview_local` exactly:

- `README.md` quick start
- `docs/getting-started.md`

Those docs should continue to describe:

- local Docker PostgreSQL
- source-run backend
- source-run dashboard
- optional Feishu setup after the dashboard flow works

They should not describe the preview path as a finished packaged installer.

For now, destructive lifecycle commands are implemented only for
`preview_local`. Deferred modes should fail closed until their runtime
ownership model is explicitly implemented.
