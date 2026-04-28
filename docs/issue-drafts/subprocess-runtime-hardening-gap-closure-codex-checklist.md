# Subprocess Runtime Hardening Gap Closure Codex Checklist

Use this checklist as the executable backlog for Codex after the initial
subprocess runtime hardening commits.

Rules:

- Work from a clean dedicated worktree.
- Read `AGENTS.md`, `LESSONS.md`, `codex-skills/openhive-implementation-workflow/SKILL.md`, and nearest scoped `AGENTS.md` files before editing.
- Treat `.artifacts/subprocess-runtime-hardening-ledger.md` as the local status ledger.
- Preserve argv-first governed execution; do not add a broad shell, terminal,
  or `bash -c` tool.
- Update the ledger and this checklist after each completed slice.
- Commit each completed, validated slice separately.
- Use proof levels exactly: `source_only`, `tested`, `live_proven`,
  `blocked_by_environment`.

## Phase A - Reconcile Current Gap State

- [ ] Confirm current branch includes commits for:
  - launcher audit
  - central subprocess env policy
  - skill subprocess env hardening
  - initial command output helper / tool microcompaction
- [ ] Read current source:
  - `server/hive/runtime/command_output.py`
  - `server/hive/runtime/subprocess_env.py`
  - `server/hive/runtime/command_runner.py`
  - `server/hive/skills/pipeline.py`
  - `server/hive/sandbox/local_command_service.py`
  - `server/hive/container/sandbox_api.py`
  - `server/hive/security/command_executor.py`
  - `server/hive/container/dev_task_backends.py`
  - `server/hive/agent/tools/orchestration.py`
  - `server/hive/agent/tools/registry.py`
- [ ] Re-run or inspect latest tests only as needed to confirm baseline.
- [ ] Update `.artifacts/subprocess-runtime-hardening-ledger.md` with the chosen next slice.
- Proof level after this phase: `source_only`

## Phase B - Skill Output Summary Integration

- [ ] Add bounded `CommandOutputSummary` payloads to skill timeout/failure/invalid-output events.
- [ ] Keep successful skill JSON parsing and result return behavior unchanged.
- [ ] Keep skill subprocess stdin/stdout protocol unchanged.
- [ ] Ensure tool-facing skill errors are concise and include run id/retrieval hints when useful.
- [ ] Add large stdout/stderr regression skill fixtures.
- [ ] Assert large output is summarized in events/tool result surfaces.
- [ ] Assert full raw large output is not injected into prompt-facing tool results.
- [ ] Assert fake sentinel secret values are absent from emitted metadata/events.
- [ ] Run targeted skill tests and Ruff.
- Proof level after this phase: `tested`

## Phase C - Sandbox Command Preview And Log Contract

- [ ] Add bounded stdout/stderr preview fields to sandbox command status or a typed companion preview model.
- [ ] Preserve explicit full-log retrieval path.
- [ ] Include total stdout/stderr sizes, omitted counts, state, exit code, run/command id, and retrieval hints.
- [ ] Keep command API shell-entrypoint and env-override rejection unchanged.
- [ ] Preserve cross-project scoping.
- [ ] Add large stdout/stderr sandbox command API tests.
- [ ] Add cancel/status regression assertions for interrupted/cancelled fields.
- [ ] Run targeted sandbox command/local service tests and Ruff.
- Proof level after this phase: `tested`

## Phase D - Governed Process-Session Contract

- [ ] Decide API-only, Keeper-tool-only, or both for first process-session slice.
- [ ] Do not add arbitrary command creation to process-session tooling.
- [ ] Back sessions with existing sandbox command ids or dev-task command ids.
- [ ] Add typed session fields:
  - command/session id
  - project id
  - task id if applicable
  - state
  - pid when known
  - exit code
  - duration
  - timed_out
  - interrupted/cancelled
  - stdout/stderr preview
  - output/artifact refs or retrieval hints
- [ ] Enforce project and agent scoping.
- [ ] Add list/poll/log/cancel tests.
- [ ] If shared API contracts change, update `packages/shared/api_types.py` and `packages/shared/api_types.ts` together.
- [ ] If dashboard UI changes, update `web/src/lib/api.ts` and relevant tests.
- Proof level after this phase: `tested`

## Phase E - ControlledCommandExecutor Consolidation

- [ ] Record migration decision in the ledger:
  - full `CommandRunner.run_foreground()` delegation, or
  - shared env/output helper reuse only for first pass
- [ ] Preserve argv-only validation and `shell=False` semantics.
- [ ] Preserve cwd/path bounds.
- [ ] Preserve timeout behavior.
- [ ] Preserve network-mode/vendor-egress checks.
- [ ] Apply `SubprocessEnvPolicy` or `build_subprocess_env()`.
- [ ] Route output formatting through `command_output.py` or explain why not.
- [ ] Add sentinel secret absence tests.
- [ ] Run project command executor tests and Ruff.
- Proof level after this phase: `tested`

## Phase F - CodexAdapter Env Policy Consolidation

- [ ] Replace ad hoc `_scrub_subprocess_env()` with central subprocess env policy.
- [ ] Preserve direct-env auth allowlist semantics where intentionally configured.
- [ ] Do not persist secret env values in backend artifacts, logs, summaries, or manifests.
- [ ] Run `test_dev_task_backends` and relevant trust-boundary tests.
- [ ] Update container runtime docs if operator-facing behavior changes.
- Proof level after this phase: `tested`

## Phase G - Progress Events And Observability

- [ ] Add typed optional subprocess metadata to progress/runtime events.
- [ ] Include safe metadata only:
  - tool use id
  - subprocess run id
  - command/session id
  - state
  - pid when known
  - duration
  - output sizes
  - timeout/cancel flags
  - artifact ids
  - env policy mode
- [ ] Do not include env values, raw output, or unsanitized argv values.
- [ ] Correlate skill subprocess events with tool batch events where possible.
- [ ] Add event payload shape tests and sentinel absence tests.
- Proof level after this phase: `tested`

## Phase H - Docs And Proof Alignment

- [ ] Update `docs/runtime-contracts.md` with subprocess env, output, artifact, and process-session contracts.
- [ ] Update `docs/sandbox-validation-plan.md` with env-scrubbing, output-preview, process-session, and K8s proof rows.
- [ ] Update `docs/container-runtime-contracts.md` only if sandbox/container behavior changed.
- [ ] Update `docs/release-acceptance-test-plan.md` if release acceptance expectations changed.
- [ ] Keep `codex_cli` direct-env mode and `relay_helper` mode clearly distinct.
- [ ] Keep live/K8s/provider proof marked `blocked_by_environment` unless actually run.
- Proof level after this phase:
  - `source_only` for docs-only updates
  - `tested` when linked deterministic tests pass
  - `live_proven` only with real saved evidence

## Phase I - Final Validation And Stop Conditions

- [ ] Run the narrow tests for every touched surface.
- [ ] Run Ruff over touched backend files/tests.
- [ ] Run `python3 scripts/verify/trust_boundary.py` with Python 3.12 backend venv if secret-boundary behavior changed.
- [ ] Run `python3 scripts/validate.py quick` only when scope warrants and the environment is ready.
- [ ] Mark live backend/dashboard/K8s/provider proof as `blocked_by_environment` unless intentionally run.
- [ ] Stop when all source-testable checklist items are complete or the remaining work is environment-gated.

## Recommended Commit Boundaries

- `summarize skill subprocess output`
- `add sandbox command output previews`
- `add governed process session metadata`
- `consolidate project command env policy`
- `reuse env policy for codex adapter`
- `enrich subprocess progress events`
- `document subprocess proof contracts`
