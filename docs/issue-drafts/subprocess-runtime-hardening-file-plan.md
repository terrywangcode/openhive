# Subprocess Runtime Hardening File Plan

Use this file-by-file plan with:

- `docs/issue-drafts/subprocess-runtime-hardening-implementation-spec.md`
- `docs/issue-drafts/subprocess-runtime-hardening-implementation-checklist.md`

This plan names the likely implementation surfaces for Codex. It should be
updated after the required subprocess-launcher audit, because some scattered
launchers may be legitimate protocol or bootstrap exceptions rather than
governed command execution.

## Implementation stance

- Preserve OpenHive's argv-first governed execution model.
- Do not introduce a broad `bash` or `terminal` tool.
- Route OpenHive-owned governed subprocess work through `CommandRunner`.
- Make subprocess env policy fail closed by default for skills and governed
  sandbox command APIs.
- Treat full stdout/stderr as logs/artifacts; prompt-facing tool results should
  be bounded summaries with retrieval metadata.

## Required target modules

### 1. Runtime subprocess env policy

- `server/hive/runtime/subprocess_env.py` (new)
  - define blocked env-name patterns for provider keys, DB credentials,
    dashboard/session secrets, relay/internal tokens, and platform credentials
  - define a typed policy object, for example:
    - `inherit_parent_env`
    - `base_env_mode`
    - `allowed_env_names`
    - `explicit_env`
    - `secret_env`
    - `redaction_label`
  - expose helpers to build a safe env and report which keys were blocked
  - include a safe default PATH/HOME strategy that does not leak operator
    secrets

- `server/hive/runtime/command_runner.py`
  - consume the env policy helper inside `_build_env`
  - keep backward-compatible defaults only where explicitly required
  - include env-policy metadata in `CommandRunHandle` or snapshots without
    exposing values
  - keep process-group start and kill behavior intact

Why these files are required:

- env handling is the highest-risk immediate gap and must be centralized before
  broad subprocess migration.

### 2. Skill subprocess hardening

- `server/hive/skills/pipeline.py`
  - pass `inherit_parent_env=False` or a stricter env policy when creating
    `CommandRunSpec`
  - allow only the minimal runtime env needed to locate Python and execute the
    skill script
  - preserve existing `unshare --net` behavior for network-disabled skills
  - include env-policy mode in emitted `skill_subprocess_started` payloads
    without env values

- `server/hive/skills/registry.py`
  - no required first-pass change unless skill metadata needs an explicit
    env/credential declaration extension

- `server/hive/skills/assignments.py`
  - no required first-pass change unless installed-skill env grants are added

Why these files are required:

- Scout/Keeper skill execution is a core acceptance path and currently the
  clearest place to close parent-env inheritance.

### 3. Sandbox command lifecycle and process-session contract

- `server/hive/sandbox/local_command_service.py`
  - apply governed env policy when `validate_governed_surface=True`
  - keep `secret_env` out of metadata and logs
  - add bounded log preview helpers if not placed in a shared runtime module
  - expose command/session list support if needed by the agent/API surface

- `server/hive/sandbox/api.py`
  - add or refine routes for command list/poll/log/cancel if the existing
    command routes are not enough
  - ensure command management is scoped by project id and command id

- `server/hive/container/sandbox_api.py`
  - mirror API/runtime behavior for the container entrypoint surface
  - preserve documented `codex_cli` direct-env allowlist behavior as an explicit
    opt-in exception

- `server/hive/sandbox/backends/local.py`
  - update client-side handling if sandbox API response shapes gain process
    metadata or artifact refs

Why these files are required:

- they form the existing sandbox-local command surface that should become the
  process-session lifecycle foundation.

### 4. Output summary and artifact normalization

- `server/hive/runtime/command_output.py` (new)
  - define output size thresholds
  - produce head/tail summaries for stdout/stderr
  - preserve total char/byte counts
  - sanitize binary/invalid text
  - return artifact-candidate payloads for oversized outputs

- `server/hive/agent/tool_output.py` or existing equivalent if present
  - integrate command output summaries with existing tool artifact logic
  - avoid duplicating summary policy in multiple tools

- `server/hive/agent/tools/registry.py`
  - ensure `ToolExecutionEnvelope` uses normalized content for subprocess-heavy
    tools
  - include artifact ids/classes in metadata when output is externalized
  - keep `raw_size_chars` truthful

- `server/hive/skills/pipeline.py`
  - normalize large skill stdout/stderr and invalid JSON failures before
    returning tool-facing content

Why these files are required:

- they prevent large command output from entering prompts raw while keeping full
  evidence available.

### 5. Keeper and governed command callers

- `server/hive/agent/tools/keeper_tools.py`
  - audit direct `subprocess.run` use
  - migrate governed command execution to `CommandRunner` when it is part of
    runtime behavior
  - leave narrow git/bootstrap helpers only if classified and bounded with
    timeouts/env policy

- `server/hive/security/command_executor.py`
  - decide whether `ControlledCommandExecutor` remains a direct foreground
    runner or delegates to `CommandRunner`
  - preserve no-shell allowlist validation
  - preserve network-mode checks

- `server/hive/runtime_workspace.py`
  - audit direct subprocess calls and classify as governed or bootstrap

- `server/hive/sandbox/workspace_files.py`
  - audit direct subprocess calls and classify as governed or bootstrap

Why these files are required:

- they are likely runtime-adjacent paths where duplicate subprocess policy can
  drift.

### 6. Protocol/helper exceptions to classify, not blindly migrate

- `server/hive/browser/playwright_backend.py`
  - classify as long-lived protocol helper; do not force into `CommandRunner`
    unless the adapter contract remains intact
  - still verify env scrubbing, timeout, and shutdown semantics

- `server/hive/container/local_agent_runtime.py`
  - classify as runtime lifecycle bootstrap; keep behind `AgentPool`
  - apply env scrubbing if missing, but do not conflate with governed command
    sessions

- `server/hive/container/dev_task_backends.py`
  - classify each subprocess path separately:
    - coding backend child process
    - workspace patch/apply helpers
    - bootstrap helpers
  - preserve explicit direct-env `codex_cli` exception semantics

Why these files are special:

- Hermes-like process lifecycle ideas are useful here, but these are not all
  ordinary one-shot governed commands.

### 7. Shared contracts and dashboard surfaces

- `packages/shared/api_types.py`
  - add typed process/session/log/artifact fields if Gateway API response
    shapes change

- `packages/shared/api_types.ts`
  - regenerate from Python contracts in the same change

- `web/src/lib/api.ts`
  - consume shared types for any new/changed process-session routes

- dev-task dashboard components under `web/src/`
  - show bounded logs, state, duration, timeout/cancel status, and artifact
    references if PM-visible UI changes are included

Why these files are required:

- process-session metadata becomes an API contract if exposed to PM/operator UI.

### 8. Docs and proof plans

- `docs/runtime-contracts.md`
  - document subprocess env, output, and artifact contracts

- `docs/container-runtime-contracts.md`
  - update only if sandbox/container behavior or direct-env exceptions change

- `docs/sandbox-validation-plan.md`
  - add/adjust validation rows for command-session lifecycle, env scrubbing,
    output artifacts, and K8s proof caveats

- `docs/release-acceptance-test-plan.md`
  - update acceptance expectations for skill subprocess env and tool artifacts

- `docs/DEVELOPMENT.md`
  - update local validation commands only if operator workflow changes

Why these files are required:

- secret-boundary and sandbox claims are easy to overstate; docs must preserve
  proof-level distinctions.

## Required test files

### New tests

- `server/tests/test_runtime/test_subprocess_env.py`
  - blocked env names are stripped
  - explicit allowlists pass only named vars
  - safe PATH/HOME behavior works
  - redaction metadata does not include secret values

- `server/tests/test_runtime/test_command_output.py`
  - head/tail summary shape
  - oversized stdout/stderr artifact-candidate behavior
  - binary/invalid UTF-8 sanitization

- `server/tests/test_runtime/test_command_runner_lifecycle.py`
  - process-group kill on timeout
  - cancel marker behavior
  - result files and snapshots
  - no zombie handle for completed commands

- `server/tests/test_skills/test_skill_subprocess_env.py`
  - skill subprocess does not inherit fake provider/gateway secrets
  - installed skill still executes successfully with minimal env
  - network-disabled skill wrapper behavior remains intact on supported hosts

- `server/tests/test_agent/test_tools/test_process_session_tool.py`
  - create/list/poll/log/cancel if a Keeper-facing process tool is added
  - no arbitrary command creation
  - project/agent scoping

### Existing tests to update

- `server/tests/test_container/test_sandbox_command_api.py`
  - command status includes new metadata or remains backward compatible
  - logs are bounded/paged
  - cancel still terminates the command

- `server/tests/test_container/test_sandbox_api.py`
  - sandbox entrypoint preserves env-auth exception semantics
  - command outputs/logs do not leak blocked env values

- `server/tests/test_agent/test_tools/test_keeper_sandbox_tools.py` or nearest
  existing dev-task tool test
  - Keeper can follow up on command/session state

- `server/tests/test_acceptance/test_scenario_scout_skill.py`
  - skill path still works after minimal env change

- `server/tests/test_acceptance/test_scenario_dev_task.py`
  - dev-task path still reaches expected terminal or approval state

- `server/tests/test_acceptance/test_relay_secret_boundary.py`
  - include command logs/artifacts in leak-scan fixtures if applicable

- `server/tests/test_gateway/test_api_projects.py`
  - PM-visible dev-task status/log response shape remains scoped and typed

### Frontend tests if UI changes

- `web/e2e/project-workspace.spec.ts`
  - operator sees bounded logs/status and can still approve/reject

- nearest component/unit tests for dev-task review components
  - typed session/log state rendering

## Files explicitly not required for the first pass

- `server/hive/gateway/provider_secrets.py`
  - subprocess env hardening should not broaden provider-secret storage scope

- `server/hive/agent/providers/*`
  - provider routing is out of scope unless a direct secret read is found during
    the subprocess launcher audit

- unrestricted shell wrappers
  - no new `bash -c` execution layer should be added for Keeper/Scout

- Kubernetes manifests
  - no source-tested implementation requires manifest changes unless the
    process-session contract changes container ports, mounts, or env

## Migration sequence by file group

1. Add `server/hive/runtime/subprocess_env.py` and tests.
2. Wire `CommandRunner` env policy while preserving existing callers.
3. Harden `SkillPipeline` and add skill env regression coverage.
4. Add `command_output` normalization and tests.
5. Wire sandbox command logs/status to bounded summaries/artifact refs.
6. Add process-session route/tool contract if required by the implementation
   slice.
7. Audit and migrate first direct subprocess callers.
8. Update docs and proof plans.

