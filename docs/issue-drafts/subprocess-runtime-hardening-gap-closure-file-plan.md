# Subprocess Runtime Hardening Gap Closure File Plan

Use this file plan with:

- `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-spec.md`
- `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-codex-checklist.md`

This plan is intentionally incremental. Do not bundle all sections into one PR.
Each Codex execution should choose the smallest highest-value reachable slice,
validate it, update the ledger/checklist, and commit.

## Current Completed Foundation

Already completed on `codex/subprocess-runtime-hardening`:

- launcher audit and ledger
- `server/hive/runtime/subprocess_env.py`
- `server/hive/runtime/command_output.py`
- `CommandRunner` env policy wiring
- skill subprocess default `inherit_parent_env=False`
- initial tool-output microcompaction integration

Do not recreate these files from memory. Inspect current source first.

## Slice A - Skill Output Summary Integration

### Primary files

- `server/hive/skills/pipeline.py`
  - Add a small helper such as `_output_summary_payload(snapshot)` that calls
    `summarize_command_output()`.
  - Include bounded output summary metadata in:
    - `skill_subprocess_timed_out`
    - `skill_subprocess_failed` for non-zero exit
    - `skill_subprocess_failed` for empty output
    - `skill_subprocess_failed` for invalid JSON
    - exception events only when a snapshot exists
  - Keep successful parsed JSON output unchanged.
  - Keep stdin/stdout JSON subprocess protocol unchanged.
  - Do not log full stderr/stdout beyond existing bounded snippets; prefer the
    shared summary.

- `server/hive/runtime/command_output.py`
  - Add helper methods only if the existing render/payload shape is not enough.
  - Keep helpers scenario-agnostic.

### Tests

- New or updated: `server/tests/test_skills/test_skill_subprocess_output.py`
  - non-zero skill emits large stderr; event contains bounded summary and sizes
  - invalid JSON with large stdout does not inject full output into event/tool
    result
  - timeout event includes run id, state, exit code, size metadata
  - sentinel fake secrets emitted by a skill are not copied into event metadata
    beyond bounded content rules; if testing secret absence, use values not
    names

### Validation

- `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_skills/test_skill_subprocess_output.py tests/test_skills/test_pipeline.py tests/test_skills/test_pipeline_extra.py tests/test_acceptance/test_scenario_scout_skill.py -v`
- Ruff on touched files.

## Slice B - Sandbox Command Preview/Session Metadata

### Primary files

- `server/hive/sandbox/local_command_service.py`
  - Add bounded preview fields to `SandboxCommandStatus` or introduce a typed
    companion dataclass such as `SandboxCommandOutputPreview`.
  - Use `summarize_command_output()` against current stdout/stderr for status
    snapshots.
  - Keep `SandboxCommandLogs` as full retrieval or explicitly split into
    preview/full modes.
  - Add retrieval hints that point to existing log endpoints/files, not raw
    host paths when API-visible.

- `server/hive/container/sandbox_api.py`
  - If response models are local to this module, add fields there.
  - Preserve cross-project checks.
  - Preserve shell-entrypoint rejection.
  - Preserve environment override rejection for governed command API.

- `server/hive/sandbox/api.py`
  - Touch only if the Gateway-facing sandbox route shape changes.

### Shared contracts / dashboard

- `packages/shared/api_types.py`
- `packages/shared/api_types.ts`
- `web/src/lib/api.ts`

Only touch these if Gateway/dashboard API shapes change. If touched, regenerate
TS types and update consumers in the same commit.

### Tests

- `server/tests/test_container/test_sandbox_command_api.py`
  - large stdout/stderr status preview is bounded
  - full logs remain retrievable through logs endpoint
  - cross-project log/session access remains denied
  - cancel still terminates command and preserves interrupted/cancelled fields
  - secret sentinel values are absent from status metadata and previews when
    they came from env, not command output

### Validation

- `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_container/test_sandbox_command_api.py tests/test_runtime/test_local_command_service.py tests/test_runtime/test_local_sandbox_backend.py -v`
- Add shared contract checks only if shared types changed.

## Slice C - Governed Process-Session Contract

### Primary files

- `server/hive/sandbox/local_command_service.py`
  - Add list support if missing: scoped by root and command metadata.
  - Define stable session/status/log fields.

- `server/hive/container/sandbox_api.py`
  - Add or refine endpoints for list/poll/log/cancel existing sessions.
  - Do not add arbitrary command creation beyond existing governed command API.

- `server/hive/agent/tools/keeper_tools.py`
  - Add a follow-up/session inspection tool only if the existing dev-task or
    sandbox tools cannot expose required status.
  - New tool must not accept arbitrary command strings.

- Shared/web files only if process-session fields are dashboard-visible.

### Tests

- `server/tests/test_agent/test_tools/test_process_session_tool.py` if a Keeper
  tool is added.
- `server/tests/test_container/test_sandbox_command_api.py` for API-only session
  list/poll/log/cancel.
- Shared contract sync tests if shared types change.

### Validation

- Targeted container/API tests.
- Agent tool tests only if a Keeper-facing tool is added.

## Slice D - ControlledCommandExecutor Consolidation

### Primary files

- `server/hive/security/command_executor.py`
  - First decide whether to delegate to `CommandRunner.run_foreground()`.
  - If delegating:
    - preserve `shell=False` / argv-only behavior by passing argv directly
    - preserve cwd bounds and timeout behavior
    - write stdout/stderr to temp files under a runtime-safe temp dir
    - route result output through `command_output.py`
  - If not delegating in first pass:
    - reuse `build_subprocess_env()` for env construction
    - reuse `summarize_text_stream()` for truncation/summary behavior
  - Do not loosen `_COMMAND_SPECS`, network checks, or inline-code blocks.

- `server/hive/agent/tools/keeper_tools.py`
  - Update formatting only if result shape changes.

### Tests

- Existing project command executor tests.
- Add/verify:
  - shell entrypoints still blocked
  - inline interpreter code still blocked
  - timeout behavior preserved
  - vendor egress still blocked
  - fake sentinel parent env is not present in subprocess env or result surfaces

### Validation

- `cd server && /Users/terrywong/Downloads/vibe_coding/openhive/server/.venv/bin/python -m pytest tests/test_agent/test_tools/test_project_command_executor.py -v`
- Include relevant Keeper tool tests if formatting changes.

## Slice E - CodexAdapter Env Policy Consolidation

### Primary files

- `server/hive/container/dev_task_backends.py`
  - Replace `_scrub_subprocess_env()` with `SubprocessEnvPolicy` and
    `build_subprocess_env()`.
  - Preserve current direct-env allowlist behavior for
    `HIVE_SANDBOX_CODEX_AUTH_MODE=env` paths if this module participates in
    that configuration.
  - Ensure secret env values are not written into `BackendArtifact.metadata`,
    command logs, summary files, or manifests.

- `server/hive/container/sandbox_api.py`
  - Touch only if env-auth allowlist wiring is built here.

- `docs/container-runtime-contracts.md`
  - Update if operator-facing env-auth behavior wording changes.

### Tests

- `server/tests/test_container/test_dev_task_backends.py`
  - existing env scrub tests should continue to pass
  - add central-policy metadata/value absence checks if useful
- `server/tests/test_acceptance/test_relay_secret_boundary.py`
  - run if relay/direct-env boundary wording or behavior changes

### Validation

- Targeted container backend tests.
- Trust-boundary verifier with Python 3.12 backend venv when secret-boundary
  behavior changes.

## Slice F - Progress Observability

### Primary files

- `server/hive/agent/tools/orchestration.py`
  - Add a typed optional metadata model or dataclass for progress metadata.
  - Keep `ToolProgressEvent` bounded.

- `server/hive/agent/tools/registry.py`
  - Emit progress metadata when a tool result or runtime event provides safe
    subprocess metadata.
  - Do not include full argv values, env values, or raw output.

- `server/hive/agent/runtime.py`
  - Correlate skill subprocess events and artifact ids with tool batch events
    where possible.

### Tests

- `server/tests/test_agent/test_tools/test_tool_orchestration.py`
- `server/tests/test_agent/test_runtime.py`
- Skill lifecycle event tests in `server/tests/test_skills/test_pipeline_extra.py`

### Validation

- Targeted agent/tool tests plus Ruff.

## Slice G - Docs And Proof Alignment

### Primary files

- `docs/runtime-contracts.md`
  - subprocess env contract
  - output summary/artifact contract
  - process-session lifecycle contract after implemented

- `docs/sandbox-validation-plan.md`
  - command session lifecycle proof rows
  - env-scrubbing checks
  - output preview/artifact checks
  - live/K8s proof caveats

- `docs/container-runtime-contracts.md`
  - update only if sandbox/container behavior or direct-env exception behavior
    changes

- `docs/release-acceptance-test-plan.md`
  - add acceptance expectations for output previews, process-session lifecycle,
    and proof taxonomy if behavior changed

### Tests / validation

- Docs-only changes are `source_only` unless linked tests run in the same slice.
- Run `python3 scripts/verify/trust_boundary.py` with Python 3.12 backend venv
  when secret-boundary docs or behavior change.

## Files To Avoid Unless Needed

- Do not touch `server/hive/gateway/` unless Gateway API shapes change.
- Do not touch `server/hive/db/` unless durable schema changes are required.
- Do not touch `web/` unless shared/API process-session fields become visible
  in dashboard UI.
- Do not migrate browser or OPA sidecars to `CommandRunner` in these slices.
