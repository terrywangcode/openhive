# Credential Isolation And Relay Hardening Drafts

These issue drafts capture the trust-boundary and secret-isolation gaps found
during the repository review on April 14, 2026.

Use them together with:

- `docs/current-status.md`
- `docs/credential-isolation-validation-plan.md`
- `docs/release-acceptance-test-plan.md`
- `docs/container-runtime-contracts.md`

## OH-SEC-00 - Tracking: close credential-isolation and gateway-relay trust-boundary gaps

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:policy`
  - `area:sandbox`
  - `area:audit`
  - `P0`
  - `type:epic`

Summary:

Close the gap between OpenHive's documented secret boundary and the current
runtime reality so provider secrets remain in trusted gateway-owned paths and
the boundary is proven by tests.

Problem:

- public docs still over-imply that agents never receive provider secrets
- the current `preview_local` path still runs Keeper and Scout through the
  in-process `LocalAgentPool`
- that path resolves provider API keys centrally and passes the resulting
  plaintext key into the local agent runtime
- validation coverage does not yet prove gateway-only vendor-secret residency

Scope:

- align runtime architecture, validation, and release messaging
- close the specific implementation gaps captured in the child issues below
- do not declare this area complete until integration, e2e, and smoke tests
  prove the trust boundary

Acceptance criteria:

- runtime implementation and public docs no longer contradict each other
- child issues land with explicit validation evidence
- release and preview docs describe the current trust boundary accurately

Blocks:

- trusted release messaging around credential isolation
- future claims that gateway-only secret residency is complete for the default
  runtime path

## OH-SEC-01 - Runtime: replace raw provider-key injection with gateway-mediated relay-backed model calls

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:policy`
  - `area:sandbox`
  - `P0`
  - `type:feature`

Summary:

Replace the current raw provider-key injection path used by `LocalAgentPool`
with a gateway-mediated relay-backed model access path or an equivalently
scoped trusted indirection.

Problem:

- `LocalAgentPool.get_or_create()` currently resolves a provider API key in the
  gateway and passes it into the local `HiveAgent` runtime
- this means the default in-process agent model path does not yet satisfy the
  documented gateway-only vendor-secret boundary

Scope:

- remove the direct provider-key handoff from pool creation for the isolated
  runtime path
- reuse or generalize the existing relay concepts already present in the
  sandbox dev-task flow
- ensure agent runs still support retries, fallbacks, and token accounting

Acceptance criteria:

- the supported isolated runtime path no longer passes reusable provider keys
  into Keeper/Scout constructors or env
- model-backed agent runs still succeed via the gateway-mediated path
- integration tests prove relay-backed behavior and fail closed on bypass

Depends on:

- none

Blocks:

- OH-SEC-04
- OH-SEC-05

## OH-SEC-02 - Security: derive Scout credential permissions from installed skill `required_credentials`

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:policy`
  - `area:extensions`
  - `P0`
  - `type:hardening`

Summary:

Derive Scout credential permissions from installed skill metadata instead of
the current hardcoded provider-key allowance.

Problem:

- skill metadata already supports `required_credentials`
- the current pool permission helper still hardcodes a provider key allowance
  for Scout rather than using the installed skill set
- this weakens least-privilege credential isolation

Scope:

- compute the allowed credential set as the union of installed skill-declared
  `required_credentials`
- keep undeclared credential access denied by default
- make the behavior consistent for builtin and project-local installed skills

Acceptance criteria:

- Scout credential allowlists are derived from installed skill metadata
- undeclared credential fetches fail closed
- tests cover builtin, project-local, and mixed installed-skill cases

Depends on:

- none

Blocks:

- OH-SEC-05

## OH-SEC-03 - Security: remove direct agent-side secret reads from embedding and auxiliary runtime paths

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:policy`
  - `P1`
  - `type:hardening`

Summary:

Remove direct reads of provider secrets from agent-side helper paths such as
embedding or auxiliary runtime services.

Problem:

- at least one agent-side helper path still reads an API key directly from
  settings instead of following the intended trust-boundary design
- this creates a side-door even if the primary model-call path is hardened

Scope:

- audit agent/runtime helpers for direct secret reads
- switch cloud-backed helper paths to relay-backed or trusted-call alternatives
- preserve deterministic local fallback behavior where applicable

Acceptance criteria:

- agent-side helper paths no longer require direct `*_API_KEY` reads
- local fallback behavior remains available when cloud embedding is disabled
- regression tests cover the audited helper paths

Depends on:

- none

Blocks:

- OH-SEC-05

## OH-SEC-04 - Runtime: add a separated agent execution mode that preserves the gateway trust boundary

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:k8s`
  - `area:policy`
  - `P1`
  - `type:feature`

Summary:

Add a real separated agent execution mode so the secret boundary is backed by a
process or container boundary instead of only by in-process conventions.

Problem:

- the current `preview_local` path still uses the in-process `LocalAgentPool`
- in-process separation is not enough to support strong claims that agents do
  not hold vendor secrets

Scope:

- support an agent execution mode outside the gateway process
- keep the isolated runtime able to reach the gateway relay while denying
  unnecessary direct vendor egress
- document how this mode maps to the container-runtime contracts

Acceptance criteria:

- one isolated Keeper/Scout runtime can be launched outside the gateway process
- the isolated runtime can complete model-backed work without a long-lived
  vendor secret in its env
- smoke or K8s tests prove the expected network boundary

Depends on:

- OH-SEC-01

Blocks:

- OH-SEC-05

## OH-SEC-05 - Validation: add integration, e2e, and smoke proof for credential isolation and relay enforcement

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:audit`
  - `area:policy`
  - `P0`
  - `type:hardening`

Summary:

Add the missing validation coverage that proves OpenHive's secret boundary
instead of only documenting it.

Problem:

- current tests cover `CredentialProxy`, encryption-at-rest, and sandbox relay
  primitives
- they do not yet prove gateway-only vendor-secret residency for the supported
  isolated runtime path
- release docs currently have no hard gate that checks this boundary

Scope:

- implement the high-priority cases from
  `docs/credential-isolation-validation-plan.md`
- add release-gate references to the new validation path
- scan logs/prompts/artifacts for credential leakage after full-run scenarios

Acceptance criteria:

- integration coverage proves no raw provider-key injection for the isolated
  runtime path
- e2e coverage proves Keeper/Scout and sandbox relay boundaries as applicable
- smoke or deployment coverage verifies docs and network assumptions
- release docs point to the validation path explicitly

Depends on:

- OH-SEC-01
- OH-SEC-02
- OH-SEC-03

Blocks:

- any claim that the runtime secret boundary is complete
