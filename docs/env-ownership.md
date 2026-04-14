# OpenHive `.env` Ownership Rules

This document defines which `.env` keys belong to OpenHive's future installer
surface and which keys must remain preserved as operator-owned configuration.

It keeps the current `preview_local` docs aligned with the planned installer
contract so future `setup`, `config`, and `reconfigure` flows do not silently
rewrite unrelated values.

## Current preview rule

Today the supported `preview_local` path is still manual:

- copy `.env.example` to `.env`
- edit the required values yourself

That does not mean a future installer should take ownership of every key in
`.env`.

The installer contract is intentionally narrower: it may manage the key groups
below, but it must preserve unrelated operator-owned keys.

## Managed key groups

| Group | Keys | Ownership rule |
| --- | --- | --- |
| Database | `DATABASE_URL`, `DB_PASSWORD` | managed only when the selected install mode owns the database connection or the Docker PostgreSQL password |
| LLM providers | `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `QWEN_API_KEY` | managed if the operator chooses to configure providers through the installer |
| Feishu | `FEISHU_APP_ID`, `FEISHU_APP_SECRET`, `FEISHU_VERIFICATION_TOKEN`, `FEISHU_ENCRYPT_KEY` | managed only when Feishu is explicitly configured |
| Runtime | `HIVE_WORKSPACE`, `HIVE_MAX_ACTIVE_AGENTS`, `HIVE_AGENT_IDLE_TIMEOUT`, `HIVE_INTERNAL_SECRET` | managed because these are runtime-level OpenHive controls |
| Dashboard | `DASHBOARD_SESSION_SECRET`, `DASHBOARD_BASE_URL` | managed because they affect dashboard auth and externally visible URLs |
| Bootstrap admin | `HIVE_ADMIN_USERNAME`, `HIVE_ADMIN_PASSWORD`, `HIVE_ADMIN_FEISHU_USER_ID` | managed because setup/config owns the initial admin bootstrap path |
| Optional CLI metadata | `OPENHIVE_INSTALL_MANAGED` | optional marker only; prefer `.openhive/install-state.json` as the real lifecycle source of truth |

## Preserved operator-owned keys

Any `.env` key outside the managed groups above must be treated as
operator-owned.

Installer commands must:

- preserve unknown keys during rewrite
- preserve unrelated comments and ordering where practical
- avoid deleting values just because the installer does not recognize them

OpenHive should only mutate keys it explicitly owns.

## Secret display rules

Normal CLI flow must never print raw secret values.

Review and confirmation screens should show secret state only as:

- `configured`
- `updated`
- `unchanged`
- `not configured`

Audit output, support-oriented summaries, and logs must follow the same rule.

## Generated-secret behavior

The installer may generate secrets for these keys when the chosen mode needs
them and the operator did not supply a value:

- `DB_PASSWORD` in Docker-managed PostgreSQL modes
- `DASHBOARD_SESSION_SECRET`
- `HIVE_INTERNAL_SECRET`

Generated secrets become managed values after creation, but they still must not
be printed back in normal CLI output.

## Partial or stale `.env` recovery

If `.env` exists but only contains part of the managed key set:

- `status` and `doctor` should warn that the managed config is incomplete
- mutating commands should preserve unrelated keys first, then repair only the
  managed subset they own
- missing generated secrets may be recreated only when the operator confirms a
  mutating flow that needs them
- obviously stale values should be surfaced as warnings rather than overwritten
  silently

If `.env` is missing entirely, `setup` may create it from the managed key set
without requiring the user to hand-copy `.env.example`.

## Mapping to current docs

The current preview docs should continue to explain manual `.env` editing for
`preview_local`, while making these boundaries clear:

- manual editing today does not imply full-key ownership tomorrow
- the installer contract preserves unrelated operator keys
- externally managed resources stay outside destructive lifecycle ownership
