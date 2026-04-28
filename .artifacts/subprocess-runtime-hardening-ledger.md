# Subprocess Runtime Hardening Ledger

Worktree: `codex/subprocess-runtime-hardening`
Started: 2026-04-28

## Slice 0 - Launcher Audit

- status: `done`
- proof level: `source_only`
- files changed:
  - `.artifacts/subprocess-runtime-hardening-ledger.md`
  - `docs/issue-drafts/subprocess-runtime-hardening-implementation-spec.md`
  - `docs/issue-drafts/subprocess-runtime-hardening-file-plan.md`
  - `docs/issue-drafts/subprocess-runtime-hardening-implementation-checklist.md`
- tests run: source inspection only
- remaining follow-up: implement the preferred first source-tested slice: central subprocess env policy plus skill subprocess env hardening.

### Launcher Audit

| Path | Call site | Classification | First-slice action | Deferred rationale |
| --- | --- | --- | --- | --- |
| `server/hive/runtime/command_runner.py` | `CommandRunner.start()` uses `subprocess.Popen` with argv, process groups, persisted stdout/stderr/result files | governed command execution | wire through central env policy | canonical primitive; keep argv-first lifecycle behavior |
| `server/hive/skills/pipeline.py` | `SkillPipeline._run_command()` executes skill scripts through `CommandRunner` | governed command execution | set `inherit_parent_env=False`, add env-policy metadata, test secret omission | skills are user/agent-invoked subprocesses and must not inherit gateway/provider env by default |
| `server/hive/sandbox/local_command_service.py` | `SandboxLocalCommandService.create_command()` starts validated sandbox commands through `CommandRunner` | governed command execution | later apply same env policy and keep secret env out of metadata | already has argv validation path; not required before skill leak fix |
| `server/hive/security/command_executor.py` | `ControlledCommandExecutor.execute()` runs allowlisted Keeper project commands with `subprocess.run(shell=False)` | governed command execution | defer CommandRunner migration; currently has local safe env builder and argv allowlist | migration should preserve foreground return semantics and no-shell policy |
| `server/hive/container/dev_task_backends.py` | `CodexAdapter.start()` launches `codex exec`; `_git_output()` collects diffs with git | runtime/container lifecycle bootstrap | defer; replace ad hoc scrubber with shared env policy after first skill slice | sandbox codex direct-env exception needs documented allowlist semantics and careful compatibility |
| `server/hive/container/local_agent_runtime.py` | `LocalSubprocessAgentRuntime.ensure_agent()` starts agent HTTP runtime process | runtime/container lifecycle bootstrap | defer; candidate for shared scrub helper | agent lifecycle goes through AgentPool/runtime abstraction, not ordinary governed commands |
| `server/hive/browser/playwright_backend.py` | `asyncio.create_subprocess_exec()` starts long-lived browser helper; helper `git worktree list` discovers roots | long-lived protocol helper | defer; classify only | protocol adapter needs stdio JSON lifecycle, not one-shot CommandRunner semantics |
| `server/hive/security/policy_engine.py` | `OpaPolicyEngine._ensure_server()` starts persistent OPA server | long-lived protocol helper | defer; classify only | local policy sidecar with health polling, stdout/stderr suppressed |
| `server/hive/sandbox/backends/local.py` | delegates command execution to `SandboxLocalCommandService`; injected `subprocess_runner` for helper calls | governed command execution | covered when command service is hardened | adapter already centralizes task execution through command service |
| `server/hive/container/sandbox_api.py` | `_apply_patch_to_workspace()` runs `git apply --check` and `git apply` | runtime/container lifecycle bootstrap | defer | patch application is bounded workspace lifecycle, not agent command creation |
| `server/hive/sandbox/workspace_files.py` | `_search_with_rg()` runs `rg` for workspace search | test/development helper | defer | read-only bounded workspace search; add timeout/env policy in a later cleanup if promoted |
| `server/hive/runtime_workspace.py` | `_git_worktree_roots()` runs `git worktree list --porcelain` | runtime/container lifecycle bootstrap | defer | repo root discovery helper, no user-controlled shell |
| `server/hive/governance/change_control.py` | git add/commit for governed change persistence | runtime/container lifecycle bootstrap | defer | bounded audit/change-control git helper, not arbitrary command execution |
| `server/hive/agent/tools/keeper_tools.py` | `_git_commit()` git add/commit; `RunProjectCommandTool` delegates to `ControlledCommandExecutor` | governed command execution + runtime lifecycle bootstrap | defer project-command migration until env/output helpers land | direct git helper is bounded; project command path already no-shell allowlisted |
| `server/hive/installer/service.py` | `run_command()` for local preview setup commands | test/development helper | defer | operator-local installer surface, outside agent governed runtime |
| `server/hive/sandbox/codex_exec_wrapper.py` | retry wrapper invokes a passed codex argv with `subprocess.run` | deferred exception | defer | wrapper is itself the sandbox child command; parent launch policy controls env |

### First Implementation Slice Chosen

Source inspection confirms the P0 gap from the spec: skill subprocesses reach `CommandRunner` without setting `inherit_parent_env=False`, while `CommandRunner._build_env()` currently merges the full parent environment when inheritance is enabled. The next slice is therefore Phase 1 + Phase 2 narrowly scoped to `server/hive/runtime/subprocess_env.py`, `server/hive/runtime/command_runner.py`, `server/hive/skills/pipeline.py`, and targeted runtime/skill tests.


## Slice 1 - Secret-Safe Skill Subprocess Env

- status: `done`
- proof level: `tested`
- files changed:
  - `server/hive/runtime/subprocess_env.py`
  - `server/hive/runtime/command_runner.py`
  - `server/hive/sandbox/local_command_service.py`
  - `server/hive/skills/pipeline.py`
  - `server/tests/test_runtime/test_subprocess_env.py`
  - `server/tests/test_skills/test_skill_subprocess_env.py`
  - `docs/issue-drafts/subprocess-runtime-hardening-implementation-checklist.md`
  - `.artifacts/subprocess-runtime-hardening-ledger.md`
- tests run:
  - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_runtime/test_subprocess_env.py -v`
  - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_skills/test_skill_subprocess_env.py -v`
  - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_runtime/test_command_runner.py tests/test_runtime/test_local_command_service.py tests/test_runtime/test_local_sandbox_backend.py -v`
  - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_skills/test_pipeline.py tests/test_skills/test_pipeline_extra.py tests/test_skills/test_network_isolation.py tests/test_acceptance/test_scenario_scout_skill.py -v`
  - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_container/test_sandbox_command_api.py -v`
  - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/ruff check hive/ tests/test_runtime/test_subprocess_env.py tests/test_skills/test_skill_subprocess_env.py tests/test_runtime/test_command_runner.py tests/test_runtime/test_local_command_service.py`
  - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python scripts/verify/trust_boundary.py`
- validation note: `python3 scripts/verify/trust_boundary.py` used the host Python 3.8 and failed during collection before rerunning with the Python 3.12 backend venv; the venv run passed.
- remaining follow-up: output summary/artifact normalization remains open; live/K8s/provider proof remains `blocked_by_environment` until an appropriate live environment is intentionally run.


## Slice 2 - Bounded Command Output Summaries

- status: `done`
- proof level: `tested`
- files changed:
  - `server/hive/runtime/command_output.py`
  - `server/hive/agent/tool_output.py`
  - `server/tests/test_runtime/test_command_output.py`
  - `server/tests/test_agent/test_tool_output.py`
  - `docs/issue-drafts/subprocess-runtime-hardening-implementation-checklist.md`
  - `.artifacts/subprocess-runtime-hardening-ledger.md`
- tests run:
  - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_runtime/test_command_output.py tests/test_agent/test_tool_output.py tests/test_agent/test_runtime.py::test_runtime_microcompacts_large_tool_output_before_next_llm_call tests/test_agent/test_runtime.py::test_runtime_persists_oversized_tool_artifact_and_records_events -v`
  - `/Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/ruff check hive/runtime/command_output.py hive/agent/tool_output.py tests/test_runtime/test_command_output.py tests/test_agent/test_tool_output.py tests/test_agent/test_runtime.py`
- remaining follow-up: Phase 3 still needs direct skill subprocess stdout/stderr and sandbox command log/status integration. Process-session contract, broader CommandRunner consolidation, progress enrichment, and live/K8s proof remain open.

---

## Gap-Closure Follow-Up Workstream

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
