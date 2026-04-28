# Subprocess Runtime Hardening Gap-Closure Codex Checklist

This checklist was reconstructed in this branch from the gap-closure execution
prompt because the expected gap-closure source files were absent from the
worktree. Use it with the supporting implementation docs in this directory.

Proof levels: `source_only`, `tested`, `live_proven`, `blocked_by_environment`.

## Phase A - Reconcile Current Gap State

- [x] Read root repo rules and the implementation workflow.
- [x] Confirm the current branch does not contain the requested gap-closure spec
  and file-plan files.
- [x] Record the reconciliation caveat in
  `.artifacts/subprocess-runtime-hardening-ledger.md`.
- proof level: `source_only`

## Phase B - Skill Output Summary Integration

- [x] Add a shared bounded subprocess output summary helper.
- [x] Include bounded output summary metadata for skill timeout events.
- [x] Include bounded output summary metadata for non-zero skill failures.
- [x] Include bounded output summary metadata for empty-output failures.
- [x] Include bounded output summary metadata for invalid-JSON failures.
- [x] Keep successful skill parsed JSON behavior unchanged.
- [x] Keep tool-facing skill errors concise and sanitized.
- [x] Add tests proving large stdout/stderr is summarized instead of injected
  raw and fake sentinel secret values are absent from event/result surfaces.
- proof level: `tested`

## Phase C - Sandbox Command Preview And Log Contract

- [x] Add bounded stdout/stderr previews or a typed preview companion to sandbox
  command status.
- [x] Preserve full log retrieval through explicit log endpoints.
- [x] Include sizes, omitted counts, state, exit code, command/session id, and
  retrieval hints.
- [x] Preserve shell-entrypoint, env-override, and cross-project rejection tests.
- proof level: `tested`

## Phase D - Governed Process-Session Contract

- [x] Add list/poll/log/cancel support for existing governed command ids where
  missing.
- [x] Do not add arbitrary command creation to the process-session tool/API.
- [x] Include typed session metadata and enforce project/agent scoping.
- [x] Update shared contracts and consumers if response shapes change.
- proof level: `tested`

## Phase E - ControlledCommandExecutor Consolidation

- [x] Record the migration decision in the ledger.
- [x] Preserve argv-only validation, `shell=False`, cwd/path bounds, timeout,
  and network/vendor-egress checks.
- [x] Apply central subprocess env policy or document why only shared helpers
  are reused in the first pass.
- [x] Add sentinel secret absence tests.
- proof level: `tested`

## Phase F - CodexAdapter Env Policy Consolidation

- [x] Replace ad hoc environment scrubbing with the central subprocess env
  policy where safe.
- [x] Preserve explicit direct-env auth allowlist semantics.
- [x] Prove secret env values are absent from artifacts, logs, summaries, and
  manifests.
- proof level: `tested`

## Phase G - Progress Events And Observability

- [x] Add optional safe subprocess metadata to progress/runtime events.
- [x] Exclude env values, raw output, and unsanitized argv values.
- [x] Add payload shape and sentinel absence tests.
- proof level: `tested`

## Phase H - Docs And Proof Alignment

- [x] Update runtime, sandbox-validation, container-runtime, and release proof
  docs where behavior or proof claims changed.
- [x] Keep live/K8s/provider proof marked `blocked_by_environment` unless run.
- proof level: `source_only`

## Phase I - Final Validation And Stop Conditions

- [x] Run the strongest reachable source validation for completed slices.
- [x] Record remaining environment-gated proof: K8s smoke is `live_proven`; live dashboard/provider proof remains `blocked_by_environment`.
- proof level: `tested`; K8s smoke `live_proven`; live dashboard/provider proof `blocked_by_environment`
