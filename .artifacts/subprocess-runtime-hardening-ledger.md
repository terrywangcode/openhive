# Subprocess Runtime Hardening Gap-Closure Ledger

## Reconcile Current Gap State

- status: `done`
- proof level: `source_only`
- files changed: `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run: none
- validation caveats: requested primary gap-closure spec/file-plan/checklist files were not present in this branch; the checklist was reconstructed from the execution prompt and the supporting implementation docs. Pre-existing untracked supporting docs remain unmodified.
- remaining follow-up: continue with source-tested phases using the reconstructed checklist and supporting implementation docs.

## Phase B - Skill Output Summary Integration

- status: `done`
- proof level: `tested`
- files changed: `server/hive/runtime/command_output.py`, `server/hive/skills/pipeline.py`, `server/tests/test_runtime/test_command_output.py`, `server/tests/test_skills/test_pipeline_extra.py`, `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run:
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_runtime/test_command_output.py tests/test_skills/test_pipeline.py tests/test_skills/test_pipeline_extra.py -v`
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check hive/runtime/command_output.py hive/skills/pipeline.py tests/test_runtime/test_command_output.py tests/test_skills/test_pipeline_extra.py`
- remaining follow-up: integrate the shared output summary contract into sandbox command status/log surfaces in Phase C.

## Phase C - Sandbox Command Preview And Log Contract

- status: `done`
- proof level: `tested`
- files changed: `server/hive/sandbox/local_command_service.py`, `server/hive/sandbox/api.py`, `server/tests/test_container/test_sandbox_command_api.py`, `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run:
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_container/test_sandbox_command_api.py tests/test_runtime/test_command_output.py -v`
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check hive/sandbox/local_command_service.py hive/sandbox/api.py tests/test_container/test_sandbox_command_api.py hive/runtime/command_output.py`
- remaining follow-up: Phase D should decide whether these existing sandbox command ids are sufficient for the governed process-session contract or need an agent-facing wrapper/list API.

## Phase D - Governed Process-Session Contract

- status: `done`
- proof level: `tested`
- files changed: `server/hive/sandbox/local_command_service.py`, `server/hive/sandbox/api.py`, `server/tests/test_container/test_sandbox_command_api.py`, `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run:
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_container/test_sandbox_command_api.py -v`
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check hive/sandbox/local_command_service.py hive/sandbox/api.py tests/test_container/test_sandbox_command_api.py`
- remaining follow-up: no arbitrary process creation API was added; this slice exposes list/poll/log/cancel over existing governed sandbox command ids only. Dev-task command ids and dashboard shared-contract exposure remain separate future design work if PM UI needs them.

## Phase E - ControlledCommandExecutor Consolidation

- status: `done`
- proof level: `tested`
- migration decision: shared env/output helper reuse for the first pass, not full `CommandRunner.run_foreground()` delegation, to preserve the executor's synchronous argv-only validation, cwd bounds, timeout, `shell=False`, and network/vendor-egress behavior while centralizing scrubbed env construction and output summarization.
- files changed: `server/hive/runtime/subprocess_env.py`, `server/hive/runtime/command_runner.py`, `server/hive/security/command_executor.py`, `server/tests/test_runtime/test_subprocess_env.py`, `server/tests/test_agent/test_tools/test_project_command_executor.py`, `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run:
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_runtime/test_subprocess_env.py tests/test_runtime/test_command_runner.py tests/test_runtime/test_local_command_service.py tests/test_agent/test_tools/test_project_command_executor.py -v`
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check hive/runtime/subprocess_env.py hive/runtime/command_runner.py hive/security/command_executor.py tests/test_runtime/test_subprocess_env.py tests/test_agent/test_tools/test_project_command_executor.py`
- remaining follow-up: direct runtime wrappers with explicit provider env, especially `CodexAdapter`, still need to reuse the central policy without weakening documented direct-env allowlists.

## Phase F - CodexAdapter Env Policy Consolidation

- status: `done`
- proof level: `tested`
- files changed: `server/hive/container/dev_task_backends.py`, `server/tests/test_container/test_dev_task_backends.py`, `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run:
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_container/test_dev_task_backends.py -v`
  - `cd /Users/terrywong/Downloads/vibe_coding/openhive && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python scripts/verify/trust_boundary.py --python-executable /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python`
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check hive/container/dev_task_backends.py tests/test_container/test_dev_task_backends.py hive/runtime/subprocess_env.py`
- remaining follow-up: docs should continue to distinguish scrubbed default CodexAdapter behavior from explicit direct-env allowlist behavior.

## Phase G - Progress Events And Observability

- status: `done`
- proof level: `tested`
- files changed: `server/hive/agent/tools/orchestration.py`, `server/hive/agent/tools/registry.py`, `server/hive/skills/pipeline.py`, `server/tests/test_agent/test_tools/test_tool_orchestration.py`, `server/tests/test_skills/test_pipeline_extra.py`, `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run:
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_skills/test_pipeline_extra.py tests/test_agent/test_tools/test_tool_orchestration.py -v`
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_skills/test_pipeline.py tests/test_acceptance/test_scenario_scout_skill.py -v`
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check hive/agent/tools/orchestration.py hive/agent/tools/registry.py hive/skills/pipeline.py tests/test_skills/test_pipeline_extra.py tests/test_agent/test_tools/test_tool_orchestration.py`
- remaining follow-up: broader dev-task runtime-event enrichment can be added when PM/dashboard process-session design is expanded; current source-tested slice covers tool progress and skill subprocess runtime events without raw argv/output/env values.

## Phase H - Docs And Proof Alignment

- status: `done`
- proof level: `source_only`
- files changed: `docs/runtime-contracts.md`, `docs/sandbox-validation-plan.md`, `docs/container-runtime-contracts.md`, `docs/release-acceptance-test-plan.md`, `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run: none; docs-only alignment over source-tested behavior from Phases B-G
- remaining follow-up: live/K8s/provider proof remains `blocked_by_environment` until a real sandbox/backend/dashboard/K8s environment is provided and run.

## Phase I - Final Validation And Stop Conditions

- status: `done`
- proof level: `tested`
- files changed: `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`
- tests run:
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_runtime/test_subprocess_env.py tests/test_runtime/test_command_output.py tests/test_runtime/test_command_runner.py tests/test_runtime/test_local_command_service.py tests/test_skills/test_pipeline.py tests/test_skills/test_pipeline_extra.py tests/test_acceptance/test_scenario_scout_skill.py tests/test_container/test_sandbox_command_api.py tests/test_container/test_dev_task_backends.py tests/test_agent/test_tools/test_project_command_executor.py tests/test_agent/test_tools/test_tool_orchestration.py -v` (86 passed)
  - `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m ruff check hive/runtime/subprocess_env.py hive/runtime/command_output.py hive/runtime/command_runner.py hive/skills/pipeline.py hive/sandbox/local_command_service.py hive/sandbox/api.py hive/security/command_executor.py hive/container/dev_task_backends.py hive/agent/tools/orchestration.py hive/agent/tools/registry.py tests/test_runtime/test_subprocess_env.py tests/test_runtime/test_command_output.py tests/test_skills/test_pipeline_extra.py tests/test_container/test_sandbox_command_api.py tests/test_container/test_dev_task_backends.py tests/test_agent/test_tools/test_project_command_executor.py tests/test_agent/test_tools/test_tool_orchestration.py`
  - `cd /Users/terrywong/Downloads/vibe_coding/openhive && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python scripts/verify/trust_boundary.py --python-executable /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python` (9 passed)
- remaining follow-up: live dashboard and live provider-backed `codex_cli` proof remain `blocked_by_environment`; K8s smoke proof was run later and is recorded below as `live_proven`.

## K8s Smoke Proof - Docker Desktop

- status: `done`
- proof level: `live_proven`
- cluster: Docker Desktop Kubernetes context `docker-desktop`, node `desktop-control-plane`, Kubernetes `v1.34.3`
- files changed: `.artifacts/subprocess-runtime-hardening-ledger.md`, `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`, `docs/sandbox-validation-plan.md`
- tests run:
  - `HIVE_K8S_SMOKE=1 /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest server/tests/test_k8s/test_k8s_smoke.py -v --tb=short` (8 passed in 90.22s)
  - `kubectl get ns` after test cleanup showed only default Kubernetes namespaces, confirming the smoke test removed `openhive`, `hive-agents`, and `hive-sandbox`
- proof covered: base manifest apply, gateway/agent/sandbox readiness, gateway and agent `/healthz`, one real in-cluster sandbox command through the command API, and sandbox-to-agent NetworkPolicy denial.
- remaining follow-up: live dashboard/full-stack user-flow and provider-backed `codex_cli` proof remain `blocked_by_environment` because no live dashboard/provider credentials were exercised in this K8s smoke.
