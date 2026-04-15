# Provider Secret Management

This document explains how OpenHive handles admin-managed LLM provider
credentials without exposing raw secret values in the dashboard.

Use it together with:

- `docs/current-status.md`
- `docs/credential-isolation-validation-plan.md`

## Goal

Admins need to know whether a provider is usable, but provider API keys must
stay inside gateway-owned paths.

The provider-management flow now follows these rules:

- normal read APIs return provider status only, never raw secret values
- gateway-managed provider secrets are encrypted at rest before DB storage
- dashboard reads only receive a fixed masked marker such as `********`
- audit rows and logs record the action, provider, and actor, but never the
  submitted secret value
- gateway relay paths resolve a stored provider secret first, then fall back to
  an env binding when no stored secret exists

## Binding Modes

Provider entries can surface one of these binding modes:

- `env` — the provider is expected to use a gateway environment variable such
  as `QWEN_API_KEY`
- `gateway_managed` — the provider has a secret written through the admin API,
  stored encrypted at rest, and exposed back only as a masked placeholder
- `runtime` — the provider does not require an API key in the current runtime
  topology, for example a local Ollama endpoint

Common statuses:

- `bound` — an env-backed secret is present
- `configured` — a gateway-managed secret is stored, or the provider does not
  require a secret in runtime mode
- `missing` — no usable secret binding is currently available
- `error` — the gateway could not validate or decrypt the stored binding

## Operator Workflow

1. Open `Admin` -> `Provider management`
2. Expand the provider card and review `Mode`, `Checked`, `Rotated`, and the
   masked `Stored key` indicator
3. To store or rotate a secret, paste a new API key into the write-only field
   and click `Save secret`
4. To remove the stored secret, click `Clear managed secret`
5. After clearing, the provider falls back to env binding or runtime mode,
   depending on the provider type

## Security Notes

- OpenHive does not return raw provider keys from `GET /api/admin/ai/providers`
- OpenHive does not include provider secret material in admin audit diffs
- Gateway relay-backed model calls use the stored provider secret when present
- Clearing a stored secret does not delete env-based fallback bindings

## Current Scope

This hardening closes the admin provider-secret management gap for the gateway
trust boundary. It improves encrypted storage, masked observability, and relay
resolution, but it does not by itself complete every runtime-isolation goal
described in `docs/credential-isolation-validation-plan.md`.
