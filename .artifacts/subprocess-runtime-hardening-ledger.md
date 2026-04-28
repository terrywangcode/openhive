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
