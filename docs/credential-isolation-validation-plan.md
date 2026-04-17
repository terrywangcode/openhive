# OpenHive Credential Isolation Validation Plan

This document turns the current secret-boundary review into a concrete
validation plan for provider credentials, relay usage, and runtime isolation.

Use it together with:

- `docs/current-status.md`
- `docs/container-runtime-contracts.md`
- `docs/release-acceptance-test-plan.md`
- `docs/sandbox-validation-plan.md`
- `docs/issue-drafts/credential-isolation-and-relay-hardening.md`

## Status Summary

OpenHive already has several important secret-safety primitives:

- `CredentialProxy` centralizes provider secret resolution and permission state
- project channel credentials are encrypted at rest before DB storage
- the sandbox dev-task relay keeps vendor API secrets inside the gateway for
  relay-backed model calls
- admin-managed provider secrets can now be stored encrypted at rest with
  masked admin reads and gateway-owned relay resolution

The main remaining gaps are now about topology and proof, not the earlier
implementation primitives:

- Keeper and Scout still default to the in-process `LocalAgentPool` in
  `preview_local`, so that mode does not yet provide a hard process boundary
- the separated runtime path now uses relay-backed model calls and scrubs
  inherited secret env before launch, but it still needs release-grade
  validation for leak scans and relay-bypass behavior
- the new combined acceptance proof in
  `server/tests/test_acceptance/test_relay_secret_boundary.py` now covers both
  the experimental sandbox `relay_helper` path and the isolated agent runtime
  path, but it is intentionally scoped to vendor/app integration credentials
  rather than every operational secret
- the current `codex` dev-task backend still runs the local CLI directly rather
  than through the gateway relay, even though the sandbox adapter now scrubs
  inherited provider/platform secret env before launch
- the sandbox container now has an explicit experimental
  `HIVE_SANDBOX_CODING_BACKEND=relay_helper` mode that uses gateway-issued
  task tokens through a local relay helper process; this is the current
  sandbox-side proof path, but it is not yet the default coding backend

That means OpenHive is materially closer to the intended trust boundary on the
isolated agent runtime path and the sandbox relay path than on the default
in-process preview topology.

Important boundary note:

- current "gateway-only secret residency" claims should be read as applying to
  reusable vendor and app-integration credentials such as `*_API_KEY`,
  `*_SECRET`, and bot tokens
- the local separated-process runtime may still receive `DATABASE_URL` for
  DB-backed runtime features, so the platform does not yet claim a zero-secret
  agent process environment across every local topology

## Target Completion Criteria

Treat credential isolation as complete only when all of the following are true:

1. long-lived vendor API secrets remain in the gateway or another explicitly
   trusted secret-holder role
2. Keeper and Scout do not receive reusable vendor API keys in env vars,
   constructor args, or persisted runtime payloads
3. Keeper and Scout credential permissions are derived from installed skill metadata
4. direct agent-side helper paths do not read provider secrets from settings
5. integration, e2e, and smoke coverage prove the secret boundary rather than
   only describing it

## Test Layers

### 1. Unit / Contract

Purpose:

- verify permission derivation and token semantics
- verify no helper path silently falls back to direct secret reads
- verify relay budgets and allowlists

Suggested anchors:

- `server/tests/test_gateway/test_credential_proxy.py`
- `server/tests/test_gateway/test_dev_task_relay.py`
- `server/tests/test_pool/test_local_pool.py`
- `server/tests/test_agent/test_memory_search.py`
- `server/tests/test_container/test_agent_runtime_bootstrap.py`

### 2. Integration

Purpose:

- boot gateway/runtime primitives together
- prove the chosen runtime path uses relay-backed model access where expected
- prove no long-lived vendor key is injected into agent-facing runtime inputs

Suggested anchors:

- `server/tests/test_gateway/test_main_lifespan.py`
- `server/tests/test_pool/test_local_pool.py`
- `server/tests/test_container/test_local_agent_runtime.py`
- `server/tests/test_acceptance/test_relay_secret_boundary.py`
- new runtime relay integration coverage under `server/tests/test_runtime/`

### 3. End-To-End

Purpose:

- exercise a real Keeper or Scout flow through the supported runtime topology
- inspect env/process boundaries under the real execution mode
- prove vendor-secret residency in the gateway only for the isolated path

Current state:

- sandbox relay now has a combined acceptance proof with the isolated agent
  runtime path in `server/tests/test_acceptance/test_relay_secret_boundary.py`
- the experimental sandbox relay-helper mode now has API/runtime and acceptance
  coverage, but it remains opt-in
- the isolated Keeper/Scout runtime now has constructor/env-level proof points
  plus the combined relay proof above, and the release helper now exercises a
  targeted leak-scan plus vendor-egress fail-closed subset
- the remaining proof gap is broader end-to-end and deployment coverage, not
  the absence of any executable release gate
- default `preview_local` still does not have process-boundary proof because it
  remains an in-process topology

### 4. Smoke / Deployment

Purpose:

- validate operator-facing startup docs and deployment claims
- verify NetworkPolicy and environment wiring match the documented trust model

Suggested anchors:

- `docs/preview-release-checklist.md`
- `server/tests/test_k8s/test_manifests.py`
- `server/tests/test_k8s/test_k8s_smoke.py`
- `server/tests/test_container/test_local_agent_runtime.py`

## Proposed Test Matrix

| ID | Layer | Scenario | Setup | Pass Criteria |
| --- | --- | --- | --- | --- |
| CI-01 | unit | Agent allowed credential set is derived from installed skill metadata | pool config + installed skill assignments | resulting allowlist equals the union of installed skill `required_credentials` for Keeper and Scout |
| CI-02 | unit | `CredentialProxy` token flow remains single-use and TTL-bound | existing proxy fixture | invalid/expired tokens fail closed |
| CI-03 | unit | Relay token budgets and model allowlists are enforced | gateway relay service | disallowed model or over-budget request is rejected before provider call |
| CI-04 | unit | Auxiliary agent helpers do not read provider secrets directly | `memory_search` with patched settings/env | helper uses relay or deterministic fallback; no direct `*_API_KEY` read is required |
| CI-05 | integration | Agent creation under the isolated runtime path does not inject reusable vendor keys | gateway + pool/runtime under test harness | provider key is absent from agent env/constructor inputs, but the model call still succeeds |
| CI-06 | integration | Direct vendor access from the isolated runtime fails closed | network-restricted or stubbed env | direct SDK/vendor egress attempt fails; relay-backed call succeeds |
| CI-07 | integration | Gateway-issued relay credentials are scoped to project/agent/model budgets | gateway + relay + one runtime instance | token cannot be replayed across another agent/project/model set |
| CI-08 | e2e | Keeper run succeeds with gateway-only vendor-secret residency | separated agent runtime + gateway relay | one real or mocked model-backed Keeper flow succeeds without long-lived vendor key in agent runtime |
| CI-09 | e2e | Installed-skill runs succeed with least-privilege credential access | Keeper or Scout with installed skills declaring credentials | only declared credentials are reachable; undeclared credential fetch fails |
| CI-10 | e2e | Sandbox and agent isolated paths both rely on gateway relay | gateway + sandbox + isolated agent runtime | both lanes succeed via relay and neither runtime can bypass to vendor directly |
| CI-11 | smoke | Preview docs match the real trust boundary | docs review + local startup | docs describe sandbox relay truthfully and do not overclaim in-process agent isolation |
| CI-12 | smoke | K8s/isolated runtime network policy blocks direct vendor egress from agent pods | cluster smoke or manifest test | agent may reach gateway, but vendor endpoints are not reachable directly |
| CI-13 | security | Logs, prompts, and artifacts contain no reusable secrets after a full run | regex scan over collected outputs | zero matches for provider keys, passwords, or raw tokens |

## Recommended Priority

### P0

- CI-01 least-privilege Scout permission derivation
- CI-04 remove direct helper secret reads
- CI-05 no raw provider key injection in the isolated runtime path
- CI-06 relay bypass failure
- CI-13 credential leak scan

### P1

- CI-08 Keeper e2e secret-residency proof
- CI-09 Scout e2e least-privilege proof
- CI-10 combined sandbox + agent relay proof
- CI-12 K8s isolated-runtime network policy proof

### P2

- broader chaos and rotation cases
- secret rotation UX and admin status observability checks

## Exit Criteria For "Secret Boundary Complete"

Treat the secret-boundary work as complete only when all of the following are
true:

- docs no longer overstate the current preview implementation
- the default supported isolated runtime path avoids reusable provider-key
  injection into agents and does not inherit gateway secret env by default
- Scout permissioning is driven by installed skill declarations
- direct helper-path secret reads are removed
- release-gate validation proves secret residency and relay enforcement in
  integration, e2e, and smoke layers
