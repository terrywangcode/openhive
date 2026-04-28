# Structural Spec: Subprocess Runtime Hardening Gap Closure

Use this gap-closure spec with:

- `docs/issue-drafts/subprocess-runtime-hardening-implementation-spec.md`
- `docs/issue-drafts/subprocess-runtime-hardening-file-plan.md`
- `docs/issue-drafts/subprocess-runtime-hardening-implementation-checklist.md`
- `.artifacts/subprocess-runtime-hardening-ledger.md`
- `server/hive/runtime/subprocess_env.py`
- `server/hive/runtime/command_output.py`
- `server/hive/runtime/command_runner.py`
- `server/hive/skills/pipeline.py`
- `server/hive/sandbox/local_command_service.py`

This spec only covers the remaining gaps after the completed audit, central env
policy, skill env hardening, and initial bounded output-summary slices. Do not
reopen completed work unless a regression is discovered.

## 1. Summary

- Problem:
  - The first hardening pass added central subprocess env construction and a
    reusable output summary helper, but the helper is not yet wired into every
    subprocess-heavy surface.
  - Sandbox command status/log surfaces still expose full log bodies where a
    bounded process-session preview contract would be safer for agent context
    and operator APIs.
  - Several audited governed command paths still use direct subprocess helpers
    or local env scrubbers, so env/output policy can drift again.
  - Runtime progress events still lack a consistent sanitized process metadata
    shape.
  - Docs and proof plans still need to distinguish source-tested hardening from
    live sandbox/Kubernetes/provider proof.
- Desired outcome:
  - OpenHive has one bounded output-summary contract used by skills, sandbox
    commands, and tool artifact persistence.
  - Existing sandbox command ids become the first governed process-session
    contract for polling, logs, cancellation, output previews, and artifact/log
    retrieval hints, without adding arbitrary shell creation.
  - The first governed command callers outside skills reuse `CommandRunner`,
    `subprocess_env`, and `command_output` where that preserves their existing
    argv-first policy.
  - Tool and runtime events expose value-free subprocess metadata sufficient for
    debugging and release proof.
  - Contributor docs and validation plans name exactly which claims are
    `tested`, `source_only`, `live_proven`, or `blocked_by_environment`.
- Primary users/roles affected:
  - maintainers validating subprocess trust-boundary claims
  - Keeper and Scout consuming tool/skill results
  - PM operators inspecting sandbox/dev-task runs
  - release engineers running local and live proof lanes
- Assumptions:
  - `HiveAgent` remains the only agent runtime.
  - `server/hive/` remains scenario-agnostic.
  - Skills remain stdin/stdout JSON subprocesses; do not import skill scripts.
  - Keeper/Scout do not receive a broad terminal, bash, or `bash -c` surface.
  - Full stdout/stderr can remain available through logs/artifacts, but prompt
    and event surfaces receive bounded summaries.
  - Direct-env sandbox `codex_cli` auth remains an explicit operator exception,
    not the default relay-backed trust-boundary claim.
- Non-goals:
  - adding a general shell/terminal tool
  - redesigning the sandbox coding backend
  - changing Gateway model relay semantics
  - claiming live/K8s/provider proof from deterministic local tests
  - migrating long-lived protocol helpers such as browser and OPA sidecars into
    one-shot `CommandRunner` semantics

## 2. Classification

- Goal:
  - Close the remaining source-testable subprocess runtime hardening gaps while
    preserving OpenHive's governed argv-first execution model.
- Initiative:
  - Subprocess runtime hardening gap closure.
- Epic(s):
  - output summary integration
  - governed process-session contract
  - CommandRunner/env-policy consolidation
  - subprocess observability and progress events
  - docs and proof alignment
- Existing backlog / issue / protocol references:
  - `.artifacts/subprocess-runtime-hardening-ledger.md`
  - `docs/issue-drafts/subprocess-runtime-hardening-implementation-checklist.md`
  - `docs/runtime-contracts.md`
  - `docs/container-runtime-contracts.md`
  - `docs/sandbox-validation-plan.md`
  - `docs/release-acceptance-test-plan.md`

Major item classification:

- enabler:
  - wire `command_output.py` into skill and sandbox command surfaces
  - add process-session status/log models backed by existing command ids
  - consolidate first direct governed command caller onto shared env/output
    policy
- story:
  - PM/Keeper can inspect sandbox command progress and bounded logs without raw
    output flooding agent context
  - maintainers can prove subprocess env/output handling through deterministic
    tests
- bug:
  - direct full stdout/stderr can still enter some tool/API/event surfaces
  - env/output policy can drift in direct subprocess paths outside
    `CommandRunner`
- spike:
  - decide whether `ControlledCommandExecutor` should delegate to
    `CommandRunner.run_foreground()` or only reuse shared env/output helpers in
    the first migration

## 3. OpenHive Surfaces Affected

- Backend/runtime:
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
  - `server/hive/agent/runtime.py`
- Dashboard:
  - only if process-session fields become dashboard-visible in this round
- Shared contracts:
  - `packages/shared/api_types.py`
  - `packages/shared/api_types.ts`
  - only required if Gateway/dashboard API response shapes change
- Kubernetes/deploy:
  - no required manifest change for source-tested slices
  - live/K8s proof remains environment-gated
- Docs/protocol:
  - `docs/runtime-contracts.md`
  - `docs/container-runtime-contracts.md`
  - `docs/sandbox-validation-plan.md`
  - `docs/release-acceptance-test-plan.md`
  - `.artifacts/subprocess-runtime-hardening-ledger.md`
- Public surfaces:
  - only if public copy claims stronger subprocess isolation or secret
    residency
- External dependencies / environment:
  - deterministic backend tests for `tested`
  - live backend/dashboard/sandbox/K8s/provider credentials for `live_proven`

## 4. Scope Breakdown By Epic

### Epic: Output Summary Integration

- Type: enabler + bug
- Current status: `partially_done`
- Why it exists:
  - `server/hive/runtime/command_output.py` exists and tool microcompaction uses
    it, but direct skill and sandbox command output surfaces still need
    explicit integration.
- In scope:
  - use `summarize_command_output()` or stream summaries in skill failure,
    timeout, invalid JSON, and event payloads
  - use summaries/previews in sandbox command status/log responses while
    retaining full log retrieval through existing log files/endpoints
  - preserve parsed JSON success behavior for skills
  - preserve exact full log bytes/text in persisted logs/artifacts where those
    are intentionally inspectable
- Out of scope:
  - changing skill script protocol
  - hiding full logs from authenticated retrieval endpoints
  - adding dashboard UI unless shared/API response changes require it
- Dependencies:
  - completed `command_output.py` helper
  - completed `tool_artifacts` persistence path
- Risks:
  - summarizing before parsing skill JSON can break successful skill execution
  - truncating full logs instead of previewing them can weaken debugging
- Proof level required: `tested`
- Current truth / evidence already available:
  - `server/tests/test_runtime/test_command_output.py` covers helper shape
  - `server/tests/test_agent/test_runtime.py::test_runtime_persists_oversized_tool_artifact_and_records_events` covers tool artifact persistence
- Missing proof still required:
  - large skill stdout/stderr does not enter event/tool surfaces raw
  - sandbox command status/log previews are bounded and full logs remain
    retrievable

#### Bug: Skill failure/event paths can expose raw subprocess output slices inconsistently

- Expected:
  - Skill subprocess events and tool-facing errors include bounded summaries and
    output sizes, not raw large stdout/stderr bodies.
- Actual:
  - Existing failure paths use direct `snapshot.stderr[:200]` / `err_msg[:100]`
    style snippets and do not use the shared output summary metadata.
- Repro / trigger:
  - Run a skill that exits non-zero or returns invalid JSON after emitting large
    stdout/stderr.
- Likely root cause:
  - `command_output.py` was added after the skill pipeline failure paths existed.
- Fix direction:
  - Add a skill-local helper that builds `CommandOutputSummary` from
    `CommandRunSnapshot` and attaches value-bounded `stdout_summary` /
    `stderr_summary` or `output_summary` payloads to events.
  - Keep final tool error concise and include retrieval hints/run id when
    available.
- Regression test needed:
  - `server/tests/test_skills/test_skill_subprocess_output.py`
- Proof level required: `tested`
- Status: `open`

#### Enabler: Sandbox command log preview normalization

- Purpose:
  - Prevent sandbox command log/status surfaces from injecting large raw
    stdout/stderr into agent or operator context.
- Why needed:
  - Process-session work depends on bounded previews plus full-log retrieval
    hints.
- Done when:
  - `SandboxCommandStatus` or companion preview object includes stdout/stderr
    size and bounded preview fields.
  - `SandboxCommandLogs` either remains a full-log retrieval type with explicit
    naming or gains a preview/full mode that is tested.
  - API callers can still retrieve full logs intentionally.
- Likely files/surfaces:
  - `server/hive/sandbox/local_command_service.py`
  - `server/hive/container/sandbox_api.py`
  - `server/tests/test_container/test_sandbox_command_api.py`
- Proof level required: `tested`
- Status: `open`

### Epic: Governed Process-Session Contract

- Type: story + enabler
- Current status: `open`
- Why it exists:
  - Sandbox commands already have create/poll/cancel/log primitives, but PM and
    agent-visible status does not yet have a stable typed session contract with
    bounded previews and artifact/log hints.
- In scope:
  - define a typed process-session model backed by existing sandbox command ids
  - list/poll/log/cancel existing sessions only
  - include safe fields: session id, project id, task id, state, pid, exit code,
    duration, timeout/cancel flags, output sizes, bounded previews, retrieval
    hints, artifact ids when available
  - enforce project and agent scoping at every route/tool boundary
- Out of scope:
  - arbitrary process creation through Keeper/Scout
  - shell command strings or `bash -c`
  - broad terminal emulation
  - dashboard UI unless explicitly selected as a later story
- Dependencies:
  - output preview normalization
  - existing sandbox command service and API tests
- Risks:
  - accidentally creating a new unrestricted command tool while exposing session
    management
  - shared contract drift if API response types change without TS regeneration
- Proof level required: `tested`
- Current truth / evidence already available:
  - `SandboxLocalCommandService` has create/get/cancel/get_logs
  - `server/tests/test_container/test_sandbox_command_api.py` covers command API
    basics
- Missing proof still required:
  - process-session list/poll/log/cancel tests with scoping and bounded previews

#### Story: PM/Keeper inspects and cancels governed sessions

- As a maintainer/operator:
  - I want a typed process-session status and log-preview contract
  - So that long-running sandbox work is inspectable and cancellable without a
    raw shell surface.
- Acceptance criteria:
  - Existing sandbox command ids can be listed/polled/cancelled through scoped
    APIs or tools.
  - Status includes state, pid when known, duration, exit code, timed_out,
    interrupted/cancelled, output sizes, and bounded previews.
  - Full logs remain available through an explicit retrieval path.
  - Cross-project reads/cancels fail closed.
  - No API/tool accepts a shell command string for this session-management path.
- Proof level required: `tested`
- Status: `open`

### Epic: CommandRunner And Env-Policy Consolidation

- Type: enabler + spike
- Current status: `partially_done`
- Why it exists:
  - Skills and sandbox commands now flow through shared env policy, but direct
    subprocess helpers remain in audited governed or lifecycle paths.
- In scope:
  - migrate or partially consolidate the first safe governed path without
    weakening validation
  - recommended first target: `ControlledCommandExecutor`
  - recommended second target: `CodexAdapter` env scrubber replacement with
    shared `SubprocessEnvPolicy`
  - keep long-lived protocol helpers classified and bounded rather than forced
    into `CommandRunner`
- Out of scope:
  - browser helper migration
  - OPA sidecar migration
  - installer/local preview helper migration
  - broad cleanup of every direct `subprocess.run` in one PR
- Dependencies:
  - central env policy
  - output summary helper
  - launcher audit table
- Risks:
  - breaking foreground command semantics in `RunProjectCommandTool`
  - weakening `ControlledCommandExecutor` no-shell allowlist
  - mishandling direct-env `codex_cli` exception semantics
- Proof level required: `tested` for migrated paths; `source_only` for
  deferred classifications
- Current truth / evidence already available:
  - ledger classifies direct subprocess launchers
  - `ControlledCommandExecutor` already uses `shell=False` and a minimal env
  - `CodexAdapter` has local `_scrub_subprocess_env()` plus tests
- Missing proof still required:
  - migrated path still blocks shell/inline code and vendor egress
  - fake sentinel secrets absent from stdout/stderr/artifacts/log metadata

#### Spike: ControlledCommandExecutor migration strategy

- Unknown:
  - Whether `ControlledCommandExecutor` should fully delegate to
    `CommandRunner.run_foreground()` in the first slice or only reuse
    `build_subprocess_env()` and `summarize_command_output()`.
- Question to answer:
  - Can foreground semantics, timeout handling, output capture, and existing
    tests be preserved with `CommandRunner` without broad rewrites?
- Timebox:
  - one focused source-inspection/test spike before implementation
- Output expected:
  - a short note in the ledger and one chosen migration plan
- Follow-up decision:
  - full migration if tests remain narrow; helper reuse if full migration adds
    unnecessary lifecycle complexity
- Exit criteria:
  - first implementation PR has a bounded write set and targeted tests

#### Enabler: Replace CodexAdapter ad hoc env scrubber with shared policy

- Purpose:
  - Remove duplicate secret-name filtering in sandbox dev-task backend code.
- Why needed:
  - Direct-env sandbox exceptions should be documented as allowlists in one
    central policy, not separate suffix checks.
- Done when:
  - `CodexAdapter` builds `_base_env` through `SubprocessEnvPolicy`.
  - Existing direct-env auth allowlist behavior remains explicit and tested.
  - No provider, DB, gateway, relay, or cloud sentinel value appears in command
    logs/artifacts.
- Likely files/surfaces:
  - `server/hive/container/dev_task_backends.py`
  - `server/tests/test_container/test_dev_task_backends.py`
  - `docs/container-runtime-contracts.md` if behavior wording changes
- Proof level required: `tested`
- Status: `open`

### Epic: Progress Events And Observability

- Type: enabler + story
- Current status: `open`
- Why it exists:
  - Tool progress events are useful but too coarse for subprocess lifecycle
    debugging and release proof.
- In scope:
  - enrich progress/event payloads with sanitized subprocess metadata
  - correlate tool use id, subprocess run id, command id, state, duration,
    output sizes, timeout/cancel flags, artifact ids, and env policy mode
  - keep payloads bounded and value-free
- Out of scope:
  - full trace backend redesign
  - raw argv logging in PM-visible events
  - raw stdout/stderr in events
- Dependencies:
  - output summary integration
  - process-session status fields
- Risks:
  - leaking env values or secret-bearing command args into events
  - adding untyped metadata blobs that later drift
- Proof level required: `tested`
- Current truth / evidence already available:
  - `ToolProgressEvent` exists with queued/running/completed/failed
  - skill subprocess events already carry run id, pid, state, sizes, and env
    policy metadata in part
- Missing proof still required:
  - tests asserting event shape and absence of sentinel secrets

#### Enabler: Typed subprocess progress metadata

- Purpose:
  - Give runtime hooks and logs a stable subprocess metadata envelope.
- Why needed:
  - Release hardening should be provable through events, not ad hoc log reading.
- Done when:
  - a typed dataclass or Pydantic model is used for optional progress metadata
  - events include subprocess ids and output sizes without values
  - skill and sandbox command events can be correlated with tool use ids
- Likely files/surfaces:
  - `server/hive/agent/tools/orchestration.py`
  - `server/hive/agent/tools/registry.py`
  - `server/hive/agent/runtime.py`
  - `server/tests/test_agent/test_tools/`
- Proof level required: `tested`
- Status: `open`

### Epic: Docs And Proof Alignment

- Type: enabler
- Current status: `open`
- Why it exists:
  - Runtime, sandbox, and release docs must not overclaim live proof or
    gateway-only secret residency for direct-env/local paths.
- In scope:
  - document subprocess env contract
  - document output summary/artifact contract
  - document process-session lifecycle contract after source implementation
  - add validation rows for env scrubbing, output previews, session lifecycle,
    and live/K8s caveats
- Out of scope:
  - public marketing claims unless product copy changes
- Dependencies:
  - source-tested implementation slices
- Risks:
  - marking source-tested behavior as live-proven
  - conflating `codex_cli` direct-env mode with relay-backed proof
- Proof level required: `source_only` for docs; `tested` only where linked tests
  are run; `blocked_by_environment` for live lanes
- Current truth / evidence already available:
  - current docs already distinguish direct-env `codex_cli` and relay helper in
    several places
- Missing proof still required:
  - updated docs linked to the new tests and explicit blocked live lanes

## 5. Validation Plan

### Unit / Contract

- Verify:
  - `command_output.py` summary shape, head/tail, bytes/chars, omitted counts,
    invalid UTF-8 sanitization
  - skill subprocess events/errors carry bounded output metadata
  - process-session models serialize expected fields without secret values
  - env policy allowlist behavior still filters sentinel secrets
- Minimum pass condition:
  - targeted pytest files pass under Python 3.12 backend venv
- Required for done: yes

### Integration

- Verify:
  - sandbox command API create/poll/log/cancel returns bounded previews and
    preserves full-log retrieval
  - `RunProjectCommandTool` / `ControlledCommandExecutor` behavior remains
    argv-only and no-shell after consolidation
  - CodexAdapter env policy replacement preserves existing sandbox dev-task
    tests
- Minimum pass condition:
  - relevant runtime/container/agent-tool tests pass
- Required for done: yes

### E2E / Operator Workflow

- Verify:
  - Scout skill execution acceptance still passes
  - dev-task sandbox acceptance still passes if process-session API fields
    affect dev-task surfaces
  - dashboard fixture-backed tests pass if shared API/dashboard UI changes are
    included
- Minimum pass condition:
  - no regression in existing acceptance lanes touched by the implementation
- Required for done: yes when those surfaces change

### Smoke / Deployment / Live Proof

- Verify:
  - live backend + sandbox + dashboard operator flow
  - K8s sandbox command/session execution
  - real provider-backed `codex_cli` behavior when explicitly selected
- Minimum pass condition:
  - `python3 scripts/validate.py full --profile release --include-live-backend`
  - `python3 scripts/validate.py full --profile release --include-live-backend --include-live-user-flow`
  - K8s smoke/proof command when cluster is available
- Required for done: no for source-tested slices; yes before claiming
  `live_proven`
- Environment-gated items:
  - cluster, credentials, live backend/dashboard/sandbox, real provider config

## 6. Definition Of Done

- Source done means:
  - scoped code/docs/checklist/ledger updates are committed
  - no unrelated launcher migrations are bundled
  - no new shell or terminal creation surface exists
- Tested done means:
  - targeted deterministic pytest and Ruff commands pass
  - sentinel secret values are absent from outputs, events, logs, artifacts, and
    metadata in tests
  - full logs remain inspectable through explicit retrieval paths
- Live proven means:
  - live backend/dashboard/sandbox or K8s/provider proof commands pass with
    saved evidence
- Still blocked if:
  - live environment, cluster, provider credentials, or release smoke services
    are unavailable
  - shared contract changes cannot be regenerated and checked in
  - implementation would require broad API/UI design beyond a narrow source
    slice

## 7. Recommended Delivery Order

1. Finish output summary integration for skills and sandbox command logs/status.
2. Add process-session metadata backed by existing sandbox command ids.
3. Consolidate the first direct governed command path, starting with a
   `ControlledCommandExecutor` migration spike/decision.
4. Replace `CodexAdapter` ad hoc env scrubber with shared env policy.
5. Enrich progress events with typed sanitized subprocess metadata.
6. Update runtime/sandbox/release docs and proof plans.
7. Run live/K8s/provider proof only when environment is intentionally available.

Parallel-safe items:

- `CodexAdapter` env-policy consolidation can run in parallel with process
  session API work if write scopes are kept to `server/hive/container/` and
  tests under `server/tests/test_container/`.
- Docs/proof alignment can start after each completed source slice, but final
  docs should wait until API shapes stabilize.

Must stay serial:

- output preview normalization before process-session API response assertions
- process-session model design before shared contract/dashboard changes
- `ControlledCommandExecutor` spike before full migration

Do not start until:

- the current branch contains the completed env and output helper commits
- `git status --short` is clean or unrelated changes are explicitly avoided

Protocol / backlog updates required after each completed phase:

- `.artifacts/subprocess-runtime-hardening-ledger.md`
- `docs/issue-drafts/subprocess-runtime-hardening-implementation-checklist.md`
- relevant docs under `docs/` when behavior/proof claims change

## 8. Ticketization

- Initiative: Subprocess Runtime Hardening Gap Closure
  - Epic: Output Summary Integration
    - Bug: Skill failure/event paths can expose raw subprocess output slices inconsistently
    - Enabler: Sandbox command log preview normalization
  - Epic: Governed Process-Session Contract
    - Story: PM/Keeper inspects and cancels governed sessions
  - Epic: CommandRunner And Env-Policy Consolidation
    - Spike: ControlledCommandExecutor migration strategy
    - Enabler: Replace CodexAdapter ad hoc env scrubber with shared policy
  - Epic: Progress Events And Observability
    - Enabler: Typed subprocess progress metadata
  - Epic: Docs And Proof Alignment
    - Enabler: Runtime, sandbox, and release proof docs reflect source-tested vs live-proof claims

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - Source-tested subprocess env filtering does not prove gateway-only vendor
    secret residency for every topology.
  - Direct-env `codex_cli` mode is an explicit operator exception.
- Secret handling:
  - Events, tool results, logs, artifacts, metadata, and tests must use fake
    sentinel secrets and assert values are absent.
  - Metadata may include secret env names only when value-free and necessary for
    proof.
- Workspace / filesystem boundaries:
  - Sandbox command and process-session APIs must remain project scoped.
  - Runtime artifacts belong under configured runtime workspace roots or
    `.artifacts/` for local Codex ledgers.
- Provider or network assumptions:
  - Real provider execution is not required for deterministic source tests.
  - Vendor egress and network allowlist behavior must not regress during command
    consolidation.
- Places people may overclaim completion:
  - Treating bounded local tests as K8s/live proof.
  - Treating `relay_helper` proof as proof of default `codex_cli` direct-env
    behavior.
  - Treating process-session polling as arbitrary terminal support.
- Docs that must change if behavior changes:
  - `docs/runtime-contracts.md`
  - `docs/container-runtime-contracts.md`
  - `docs/sandbox-validation-plan.md`
  - `docs/release-acceptance-test-plan.md`
