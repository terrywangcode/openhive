# OpenHive Sandbox Validation Plan

This document turns the current sandbox review into a concrete validation plan
for the governed workspace-task lane.

Use it together with:

- `docs/container-runtime-contracts.md`
- `docs/deploy-k8s.md`
- `docs/sandbox-bg08-retrospective.md`
- `docs/release-acceptance-test-plan.md`
- `server/tests/test_container/test_sandbox_api.py`
- `server/tests/test_runtime/test_local_sandbox_backend.py`

## Status Summary

OpenHive already has meaningful sandbox coverage at the contract and backend
layer, but the highest-risk gaps are still end-to-end:

- local operator startup and configuration drift
- the real coding-backend execution path
- gateway relay enforcement versus direct vendor access
- preview-facing product and dashboard behavior
- Kubernetes task execution beyond `/healthz` and NetworkPolicy smoke checks

Important scope note:

- this plan validates the sandbox lane, its governed command surface, and any
  explicitly relay-backed model path
- the default `codex_cli` backend is a governed CLI subprocess today, not yet the
  relay-backed sandbox path; inherited provider/platform secret env is now
  scrubbed before launch, but the backend still does not use the gateway relay
- OpenHive now also has an explicit opt-in helper mode,
  `HIVE_SANDBOX_CODING_BACKEND=relay_helper`, which routes the sandbox coding
  task through a local relay helper process backed by gateway-issued task
  tokens; this mode is the current proof path for sandbox relay integration
- it does not by itself prove that the default Keeper/Scout runtime path keeps
  vendor secrets out of agent memory; that broader gap is tracked separately in
  `docs/credential-isolation-validation-plan.md`

## Test Layers

### 1. Unit / Contract

Purpose:

- verify typed request and response contracts
- verify path-bounding and mutation validation
- verify relay token and budget logic
- verify execution-profile and network-mode translation

Current anchors:

- `server/tests/test_container/test_sandbox_api.py`
- `server/tests/test_gateway/test_dev_task_relay.py`
- `server/tests/test_runtime/test_sandbox_policy_adapter.py`
- `server/tests/test_agent/test_tools/test_dev_task_tools.py`

### 2. Integration

Purpose:

- boot the sandbox app with real local runtime primitives
- run a real task against a temp git repo
- confirm artifact collection, status transitions, and patch approval

Current anchors:

- `server/tests/test_container/test_sandbox_command_api.py`
- `server/tests/test_runtime/test_local_sandbox_backend.py`
- `server/tests/test_runtime/test_subprocess_env.py`
- `server/tests/test_runtime/test_command_output.py`
- `server/tests/test_container/test_sandbox_api.py::test_real_dev_task_lifecycle_reaches_awaiting_approval_and_applies_patch`
- `server/tests/test_container/test_sandbox_api.py::test_post_dev_task_uses_relay_helper_mode_when_explicitly_configured`

### 3. End-To-End

Purpose:

- exercise Keeper -> sandbox -> artifact review -> patch apply
- verify gateway relay and sandbox process behavior together
- cover the operator-visible workflow rather than isolated modules

Current state:

- real Keeper-tool coverage now exists against the sandbox app with deterministic temp-repo execution
- real `agent.run()` acceptance coverage now exists against the same
  sandbox-backed Scenario 4 lifecycle
- the authenticated project-scoped Gateway review path now has integration
  coverage against that sandbox app for PM-facing create, inspect, and approve
  actions
- the dashboard review route now has Playwright coverage for inspect and
  approve flows against the typed Gateway-backed mock API surface
- the experimental relay-helper path now has acceptance coverage through the
  real sandbox API/runtime composition, but it is still an explicit opt-in mode
  rather than the default `codex_cli` execution path
- the combined relay proof in
  `server/tests/test_acceptance/test_relay_secret_boundary.py` now pairs that
  sandbox relay-helper path with the isolated agent runtime path, which helps
  prove shared gateway-only vendor/app credential residency across both lanes
- passing SV-09 would prove one explicitly relay-backed sandbox path, not the
  current `codex` CLI backend or the whole platform-wide Keeper/Scout secret
  boundary

Current anchors:

- `server/tests/test_acceptance/test_scenario_dev_task.py::test_keeper_tools_drive_real_sandbox_app`
- `server/tests/test_acceptance/test_scenario_dev_task.py::TestDevTaskScenarioAcceptance::test_dev_task_lifecycle_against_real_sandbox`
- `server/tests/test_acceptance/test_scenario_dev_task.py::test_keeper_tools_drive_relay_helper_sandbox_path`
- `server/tests/test_gateway/test_api_projects.py::test_project_dev_task_gateway_flow_reaches_awaiting_approval_and_applies_patch`
- `web/e2e/project-workspace.spec.ts::lets an operator approve an awaiting sandbox patch from the dashboard`
- `server/tests/test_acceptance/test_relay_secret_boundary.py::test_sandbox_relay_helper_uses_short_lived_relay_bootstrap_without_parent_secrets`

### 4. Smoke / Deployment

Purpose:

- confirm sandbox startup, health, and connectivity assumptions in local and K8s environments
- verify the deployable baseline beyond API unit tests

Current anchors:

- `server/tests/test_k8s/test_sandbox_entrypoint.py`
- `server/tests/test_k8s/test_k8s_smoke.py`
- `server/tests/test_k8s/test_manifests.py`
- `server/tests/test_k8s/test_sandbox_entrypoint.py::test_sandbox_executes_one_real_command_with_tmp_storage`
- `server/tests/test_k8s/test_k8s_smoke.py::test_sandbox_executes_one_real_command`

Latest proof:

- 2026-04-28: Docker Desktop Kubernetes context `docker-desktop` ran
  `HIVE_K8S_SMOKE=1 ... test_k8s_smoke.py -v --tb=short` successfully
  (`8 passed`). This proved base manifest apply, Gateway/Agent/Sandbox
  readiness, Gateway and Agent `/healthz`, one real in-cluster sandbox command,
  and Sandbox-to-Agent NetworkPolicy denial. It did not exercise the live
  dashboard flow or provider-backed `codex_cli` execution.

## Proposed Test Matrix

| ID | Layer | Scenario | Setup | Pass Criteria |
| --- | --- | --- | --- | --- |
| SV-01 | unit | Keeper defaults to the documented sandbox URL | no env override | tool uses `http://127.0.0.1:8091` |
| SV-02 | unit | Unsupported backend is rejected consistently | API + runtime | `claude_code` is either fully wired or rejected at request validation |
| SV-03 | unit | Workspace path escapes are rejected | temp workspace | read/list/write/patch all reject `..` escapes |
| SV-04 | integration | Sandbox app creates a real task and reaches `awaiting_approval` | sandbox app + temp git repo | status goes `queued -> running -> awaiting_approval`, patch artifact exists |
| SV-05 | integration | Approval applies patch to the intended workspace only | temp git repo | `git apply` succeeds and only approved files change |
| SV-06 | integration | Rejection preserves workspace contents | temp git repo | task ends `rejected`, repo tree remains unchanged |
| SV-07 | integration | Restart recovery preserves active task state | sandbox app restarted mid-task | polling resumes and task reaches a terminal state |
| SV-08 | e2e | Keeper tool flow drives the real sandbox app | backend + sandbox + temp project | Keeper can create, poll, review, and apply one task end to end |
| SV-09 | e2e | Relay-backed model usage leaves vendor secrets in gateway only | gateway + sandbox + mocked provider | the relay-backed sandbox adapter uses token flow, not direct vendor key access |
| SV-10 | e2e | Dashboard can display task status, events, artifacts, and approval actions | backend + sandbox + web | one operator can inspect and approve a task from UI |
| SV-11 | smoke | Local startup doc flow works as written | `.env.example` + `make run` + `make run-sandbox` | backend and sandbox both answer `/healthz` and Keeper points at the running sandbox |
| SV-12 | smoke | K8s baseline can execute one real sandbox task | K3s or Kubernetes | sandbox pod handles one task, emits events, and produces artifacts |
| SV-13 | security | Local command API cannot be used as unrestricted shell | sandbox API | rejected commands and network modes fail closed |
| SV-14 | security | Allowlisted network mode blocks non-allowlisted and vendor destinations | env allowlist | package installs require explicit approved registries and vendor APIs remain blocked |
| SV-15 | security | Governed `codex` subprocess launch does not inherit gateway/platform secrets | `CodexAdapter` + fake subprocess that echoes env | child env plus collected logs/artifacts omit provider keys, DB creds, and internal secrets |
| SV-16 | security | Governed command status exposes bounded output previews only | sandbox command API with noisy stdout/stderr | status includes sizes, omitted counts, state, exit code, command id, and retrieval hints; full logs require `/logs` |
| SV-17 | security | Subprocess env policy scrubs inherited secrets consistently | runtime env helper, CommandRunner, ControlledCommandExecutor, CodexAdapter | inherited provider keys, DB creds, and relay/internal secrets are absent unless explicitly allowlisted |
| SV-18 | integration | Governed process-session lifecycle is scoped | sandbox command API | project-scoped list/poll/log/cancel works for existing command ids and cross-project access returns not found |

## Recommended Priority

### P0

- SV-02 unsupported-backend consistency
- SV-04 real task lifecycle through `awaiting_approval`
- SV-05 patch apply safety
- SV-09 relay enforcement versus direct vendor access
- SV-15 codex subprocess secret-env scrubbing
- SV-11 local startup doc flow

### P1

- SV-08 real Keeper -> sandbox end to end
- SV-10 dashboard operator flow
- SV-12 K8s real task smoke
- SV-13 local command API hardening checks
- SV-14 network allowlist enforcement
- SV-16 output preview/log contract
- SV-17 central env-scrubbing checks
- SV-18 governed process-session list/poll/log/cancel scoping

### P2

- broader restart, stale-heartbeat, and cancellation chaos cases
- richer artifact lineage and observability assertions

## Exit Criteria For “Preview-Usable” Sandbox

Treat the sandbox lane as preview-usable only when all of the following are true:

- local startup docs match real ports, env vars, and commands
- one real coding task can run end to end in local development
- gateway relay is proven for any model-backed sandbox path that should not hold vendor secrets
- docs distinguish the default `codex_cli` path from the opt-in `relay_helper`
  proof path without implying they have the same trust boundary
- the experimental `relay_helper` mode is documented as opt-in and not
  conflated with the default `codex_cli` path
- unsupported backends are not advertised as working options
- dashboard and K8s smoke coverage include at least one real sandbox task, not only `/healthz`
