# Structural Spec: Resumable Agent Runtime Governance

Use this spec with:

- `server/hive/agent/runtime.py`
- `server/hive/agent/tools/orchestration.py`
- `server/hive/agent/tools/registry.py`
- `server/hive/agent/providers/base.py`
- `server/hive/agent/hooks.py`
- `server/hive/agent/runtime_policy.py`
- `server/hive/governance/change_control.py`
- `server/hive/container/sandbox_api.py`
- `server/hive/container/dev_task_workspace.py`
- `server/hive/sandbox/`
- `server/hive/db/models.py`
- `docs/runtime-contracts.md`
- `docs/container-runtime-contracts.md`

This spec converts the OpenAI Agents SDK borrowing review into an OpenHive-native
implementation plan. It intentionally borrows runtime engineering patterns, not
OpenAI Agents' object model. `HiveAgent` remains the only agent runtime.

## 1. Summary

- Problem:
  - `HiveAgent._run_inner()` still owns too many runtime phases in one method:
    prompt preparation, turn execution, LLM call, tool execution, checkpointing,
    session memory, tracing, and post-run review.
  - OpenHive has run records, events, spans, checkpoints, tool artifacts, and
    approval surfaces, but it does not yet have a stable per-run resumable state
    model for pending tool calls, approval interruptions, or completed tool-call
    deduplication.
  - Tool execution goes directly from model tool calls into validation and
    execution. There is no persisted `ToolExecutionPlan` that can be reviewed,
    audited, resumed, or used to avoid duplicate side effects after interruption.
  - Approval and rejection semantics are split across governed changes,
    post-run review candidates, dev-task patches, and dashboard actions. Rejects
    usually end a side path instead of feeding a structured tool result back to
    the model for safe replanning.
  - Runtime spans and hook events exist, but operation names are not yet a full
    stable taxonomy across run, turn, tool planning, approval, guardrails,
    memory, delegation, sandbox, and post-run review.
  - Runtime policy, validators, capability registry, and sandbox policy exist,
    but guardrails are not expressed as explicit runtime stages.
  - Provider abstraction already returns a unified `LLMResponse`, but streaming,
    reasoning items, provider retry advice, and model capability metadata are not
    represented as first-class internal model items.
  - Dev-task workspace manifests and artifact manifests exist, but workspace
    snapshot/resume semantics are still task-specific rather than a reusable
    workspace runtime contract.
  - Future MCP support is not implemented and must not enter as a raw tool path
    that bypasses Plugins, Skills, Capabilities, approval, or audit.
- Desired outcome:
  - OpenHive has a durable `RunState` model that can pause, resume, expire, and
    finish agent runs without duplicating already-completed side-effecting tools.
  - Tool calls are converted into a typed `ToolExecutionPlan` before execution;
    the plan records capabilities, policy decisions, approval requirements,
    idempotency keys, and resume status.
  - Approval/rejection/expiration results become structured model-visible tool
    outputs so the model can replan safely after a PM/operator decision.
  - `HiveAgent.run()` remains the only public runtime entrypoint while internal
    phases move into smaller runtime modules with targeted tests.
  - Spans, run events, and hooks use a stable taxonomy that supports dashboard,
    audit, and release proof without duplicating raw prompt/tool outputs.
  - Guardrails are explicit runtime stages for input, tool input, tool output,
    and response output, built on existing policies and validators.
  - Provider-neutral response extensions support future streaming, reasoning,
    and provider capability checks without adopting OpenAI Responses items as the
    internal format.
  - Workspace manifest/snapshot concepts extend the current dev-task workspace
    lane without introducing `SandboxAgent` or expanding sandbox providers.
  - MCP is treated only as a future extension-owned tool source that maps into
    OpenHive capability, policy, approval, and audit lanes.
- Primary users/roles affected:
  - maintainers evolving the agent runtime safely
  - PM/operators approving changes, dev-task patches, workspace commands, and
    post-run review candidates
  - Keeper/Scout/Queen configured `HiveAgent` instances
  - dashboard users inspecting runs, traces, approvals, and tool artifacts
  - release engineers proving governance and trust-boundary claims
- Assumptions:
  - `HiveAgent` remains the only agent runtime.
  - Gateway and Gateway Bot remain LLM-free except documented relay paths.
  - Scoped data access continues through `ScopedDB`.
  - Provider secrets stay inside gateway/runtime boundaries documented in
    `docs/ARCHITECTURE.md` and `docs/container-runtime-contracts.md`.
  - New persistent records use Pydantic/dataclass typed boundaries and JSONB only
    behind typed creation/serialization helpers.
  - Existing `agent_runs`, `agent_run_events`, `execution_spans`,
    `agent_checkpoints`, `tool_artifacts`, `agent_changes`, `dev_tasks`, and
    `post_run_review_candidates` stay as current source of truth unless a
    migration explicitly extends them.
- Non-goals:
  - adding `KeeperAgent`, `ScoutAgent`, `QueenAgent`, `SandboxAgent`, or any
    second agent runtime class
  - adopting OpenAI Responses item format as the only OpenHive internal format
  - adding E2B, Daytona, Modal, Runloop, Cloudflare, Vercel, or other sandbox
    provider matrices in this workstream
  - exposing raw MCP servers directly to agents
  - turning every tool call into a human approval flow
  - changing public API contracts before the backend runtime state model is
    proven by tests
  - claiming live provider, K8s, or sandbox proof from deterministic unit tests

## 2. Classification

- Goal:
  - Make OpenHive's agent runtime resumable, auditable, and policy-governed
    while preserving the single-runtime architecture.
- Initiative:
  - Resumable agent runtime governance.
- Epic(s):
  - RunState and checkpoint ledger
  - ToolExecutionPlan and idempotent tool execution
  - Unified approval/rejection output
  - Runtime loop phase extraction
  - Observability taxonomy and dashboard-readiness
  - Guardrail stages
  - Provider-neutral model item extensions
  - Workspace manifest and snapshot contract
  - MCP extension-source spike
  - Documentation, validation, and migration alignment
- Existing backlog / issue / protocol references:
  - `docs/ARCHITECTURE.md`
  - `docs/current-status.md`
  - `docs/runtime-contracts.md`
  - `docs/container-runtime-contracts.md`
  - `docs/CAPABILITIES.md`
  - `docs/issue-drafts/dashboard-risky-action-guardrails-spec.md`
  - `docs/issue-drafts/governed-post-run-review-closure-spec.md`
  - `docs/issue-drafts/live-search-tool-mvp-implementation-spec.md`
  - `docs/issue-drafts/subprocess-runtime-hardening-gap-closure-spec.md`

Major item classification:

- story:
  - PM/operator can approve, reject, or let approval requests expire and the
    agent resumes from that decision instead of rerunning side-effecting work.
  - Maintainer can inspect run/turn/tool/approval state and determine what
    happened without raw prompt or secret exposure.
  - Dashboard can eventually show resumable run state, tool plans, approval
    waits, and model-visible rejection outputs through typed APIs.
- enabler:
  - Add `RunState` typed model and persistence helpers.
  - Add `ToolExecutionPlan` typed model and planning service.
  - Add tool-call idempotency ledger and completed tool-call status.
  - Add runtime phase modules behind `HiveAgent.run()`.
  - Align span operation names, hooks, and run event categories.
  - Add provider-neutral model response item extensions.
  - Add workspace manifest/snapshot types around existing dev-task workspace
    layout.
- bug:
  - Approval rejection is not consistently converted into a model-visible tool
    result.
  - Agent checkpointing is agent-level and message-only, so it cannot safely
    resume a run interrupted by tool approval.
  - Side-effecting tool calls can be retried by a resumed or repeated run
    without a persisted completed-call ledger.
- spike:
  - Decide the minimal MCP extension adapter contract without adding raw MCP to
    the runtime.
  - Decide which dashboard API shape should expose run state after backend tests
    prove the state model.
  - Decide whether workspace snapshots need DB persistence in the first slice or
    can start as manifest files plus dev-task metadata.

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/agent/runtime.py`
  - `server/hive/agent/run_state.py` (new)
  - `server/hive/agent/turn_preparation.py` (new, later phase)
  - `server/hive/agent/turn_resolution.py` (new, later phase)
  - `server/hive/agent/session_persistence.py` (new, later phase)
  - `server/hive/agent/response_resolution.py` (new, later phase)
  - `server/hive/agent/guardrails.py` (new or staged inside policy module)
  - `server/hive/agent/tools/orchestration.py`
  - `server/hive/agent/tools/registry.py`
  - `server/hive/agent/providers/base.py`
  - `server/hive/agent/hooks.py`
  - `server/hive/agent/runtime_policy.py`
  - `server/hive/tracing.py`
  - `server/hive/governance/change_control.py`
  - `server/hive/governance/post_run_review.py`
  - `server/hive/container/sandbox_api.py`
  - `server/hive/container/dev_task_workspace.py`
  - `server/hive/sandbox/types.py`
  - `server/hive/sandbox/service.py`
  - `server/hive/db/models.py`
  - Alembic migrations under `server/alembic/versions/` as required
- Dashboard:
  - no required dashboard change in the first backend slices
  - later slices may touch run detail, trace detail, post-run review, and
    dev-task approval surfaces if typed API exposure changes
- Shared contracts:
  - `packages/shared/api_types.py`
  - `packages/shared/api_types.ts`
  - `packages/shared/dashboard_openapi.json`
  - only required once run-state/tool-plan/approval-state data is exposed to the
    dashboard API
- Kubernetes/deploy:
  - no required manifest change for source-tested backend slices
  - live proof for relay-backed isolated runtime and sandbox resume remains
    environment-gated
- Docs/protocol:
  - `docs/runtime-contracts.md`
  - `docs/container-runtime-contracts.md`
  - `docs/ARCHITECTURE.md` only if invariants or proof claims change
  - `docs/release-acceptance-test-plan.md` if release proof gates change
  - this spec file
- Public surfaces:
  - no public website/marketplace update unless claims about resumability,
    approvals, sandbox, or provider support are promoted publicly
- External dependencies / environment:
  - deterministic backend tests for `tested`
  - live backend/dashboard/sandbox/provider/K8s only for `live_proven`
  - no new vendor SDK or sandbox provider dependency in this initiative

## 4. Scope Breakdown By Epic

### Epic: RunState and Checkpoint Ledger

- Type: enabler + bug
- Current status: `partially_done`
- Why it exists:
  - `agent_runs`, `agent_run_events`, `execution_spans`, session summaries, and
    `agent_checkpoints` exist, but there is no typed per-run state that captures
    current turn, pending tool calls, pending approvals, completed tool-call ids,
    and resumable message state.
- In scope:
  - add an OpenHive-owned `RunState` typed model under `server/hive/agent/`
  - persist the state through `ScopedDB` and a migration-backed table or a
    constrained JSONB extension to existing run/checkpoint tables
  - represent status values: `running`, `interrupted`, `awaiting_approval`,
    `completed`, `failed`, `expired`, `cancelled`
  - represent current messages in provider-neutral normalized form sufficient to
    resume the next model turn
  - record original input, current turn, last model response summary, pending
    tool calls, pending approvals, completed tool-call ids, session summary
    version, sandbox/dev-task resume pointers, and trace/run metadata
  - add helper methods to create, load, update, complete, fail, interrupt, and
    expire a run state
  - preserve existing run/event/span behavior during the first migration
- Out of scope:
  - dashboard exposure in the first slice
  - cross-process distributed locking beyond safe DB state transitions
  - resuming arbitrary historical runs that lack the new state record
  - replacing `agent_runs` or `agent_checkpoints` entirely
- Dependencies:
  - current `AgentRun`, `AgentRunEvent`, `AgentCheckpoint`, and `ScopedDB`
  - existing run id and trace id propagation
- Risks:
  - storing full prompts or raw tool outputs can leak sensitive data or bloat DB
  - agent-level checkpoint semantics can conflict with run-level state if both
    are updated without clear precedence
  - partial migrations can make old local DBs fail startup
- Proof level required: `tested`
- Current truth / evidence already available:
  - `server/hive/agent/runtime.py` already sets `run_id`, starts run records,
    persists checkpoints, and flushes spans
  - `server/hive/db/models.py` has `AgentRun`, `AgentRunEvent`, and
    `AgentCheckpoint`
- Missing proof still required:
  - a run interrupted by approval can be reloaded without losing pending tool
    calls
  - completed tool-call ids survive reload and are not duplicated
  - failed/expired states are explicit and typed

#### Story: Operator can resume an interrupted governed agent run

- As a PM/operator:
  - I want an agent run waiting on my approval to resume from the approval
    result.
- I want:
  - the model to receive a structured approval/rejection result instead of the
    runtime rerunning prior side-effecting steps.
- So that:
  - approvals are safe, auditable, and do not duplicate workspace changes,
    notifications, skill mutations, or dev-task patch applications.
- Acceptance criteria:
  - A runtime test creates a run state with one pending tool approval, reloads
    it, records approval, and resumes from the next model turn.
  - The resumed messages include the original assistant tool call and a matching
    tool result with the same `tool_use_id`.
  - Completed tool-call ids are preserved in the run state.
  - The agent run status transitions from `awaiting_approval` to `running` to
    `completed` or `failed` with run events for each transition.
  - No raw provider secret, full prompt, or unbounded tool output is written to
    the run state payload.
- Proof level required: `tested`
- Status: `open`

#### Enabler: Add typed RunState model and store

- Purpose:
  - Provide a stable, testable persistence boundary for resumable runs.
- Why needed:
  - Tool planning, approvals, and loop decomposition need one source of truth for
    run progress.
- Done when:
  - `server/hive/agent/run_state.py` defines typed dataclasses or Pydantic models
    for run status, pending tool calls, approval pointers, completed tool ids,
    and normalized message snapshots.
  - A store/helper uses `ScopedDB` and refuses unscoped access.
  - A migration creates the needed table or columns with indexes on project,
    agent, run, status, and expiration.
  - Tests cover create/load/update/status transitions and malformed payload
    rejection.
- Likely files/surfaces:
  - `server/hive/agent/run_state.py`
  - `server/hive/db/models.py`
  - `server/alembic/versions/*_agent_run_state.py`
  - `server/tests/test_agent/test_run_state.py`
- Proof level required: `tested`
- Status: `open`

#### Bug: Agent checkpoint cannot express approval interruption safely

- Expected:
  - A checkpoint can identify pending approvals and completed tool-call ids for a
    specific run.
- Actual:
  - `AgentCheckpoint` stores agent-level last messages and session scratch, not
    per-run interruption state.
- Repro / trigger:
  - A side-effecting tool needs approval mid-run, then the process restarts or
    the operator approves later.
- Likely root cause:
  - MVP checkpointing was designed for crash recovery, not resumable governance.
- Fix direction:
  - Keep `AgentCheckpoint` for crash-recovery compatibility, but introduce
    run-level state as the authoritative resume source for interrupted runs.
- Regression test needed:
  - `server/tests/test_agent/test_run_state_resume.py`
- Proof level required: `tested`
- Status: `open`

#### Task: Add run-state migration compatibility guard

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/alembic/versions/`
  - `server/hive/db/models.py`
  - `server/tests/test_migrations/` if present, otherwise nearest DB tests
- Depends on:
  - RunState table/column decision
- Done when:
  - migration applies cleanly from current head
  - new state table does not require backfilling old `agent_runs`
  - startup remains tolerant of old completed runs without `RunState`
- Validation owner / lane:
  - backend DB test lane

### Epic: ToolExecutionPlan and Idempotent Tool Execution

- Type: enabler + bug
- Current status: `partially_done`
- Why it exists:
  - `ToolExecutionEnvelope`, validation, hooks, concurrency partitioning, and
    artifact persistence exist, but execution starts before a persisted plan is
    available. This blocks approval resume, replay-safe deduplication, and a
    clear audit trail of policy decisions.
- In scope:
  - add `ToolExecutionPlan`, `PlannedToolCall`, `ToolApprovalRequest`, and
    `ToolExecutionDecision` types
  - derive capability ids from existing capability bindings and tool schemas
  - compute conservative idempotency keys from run id, turn, tool use id, tool
    name, and normalized arguments hash
  - mark calls as `ready`, `requires_approval`, `blocked`, `completed`,
    `skipped_duplicate`, `failed`, or `rejected`
  - persist plan summaries and completed tool-call ids in `RunState`
  - execute only approved/ready calls
  - emit model-visible blocked/duplicate/rejected outputs with matching
    `tool_use_id`
  - preserve current concurrency partition semantics for ready calls
- Out of scope:
  - making every tool approval-gated
  - distributed exactly-once execution for external systems without idempotency
    support
  - adding new business-specific tool policies to core runtime
- Dependencies:
  - RunState epic
  - existing capability registry and tool validator
  - existing `ToolRegistry.execute_envelopes()` and hooks
- Risks:
  - incorrectly marking a non-idempotent tool as replay-safe can duplicate side
    effects
  - normalizing arguments inconsistently can break dedupe
  - planning layer can become too generic if it tries to encode all future MCP or
    sandbox cases immediately
- Proof level required: `tested`
- Current truth / evidence already available:
  - `server/hive/agent/tools/orchestration.py` has orchestration primitives
  - `ToolRegistry.execute_envelopes()` already validates, hooks, partitions, and
    executes calls
  - `docs/CAPABILITIES.md` maps core tools to capability ids
- Missing proof still required:
  - a tool plan is created before side effects
  - a completed call is skipped on resume and converted to the stored result or
    duplicate-safe message
  - approval-required calls do not execute before approval

#### Story: Side-effecting tool calls do not execute twice after resume

- As a maintainer:
  - I want completed tool-call ids persisted with the run.
- I want:
  - resumed runs to skip already-completed side-effecting calls.
- So that:
  - notifications, skill installs, workspace patches, and governed changes are
    not repeated after crash, approval, or retry.
- Acceptance criteria:
  - A regression test simulates one completed side-effecting tool call, reloads
    run state, and verifies execution is skipped on resume.
  - The skipped call emits a bounded model-visible result indicating prior
    completion.
  - The skip path records an `agent_run_events` entry with category `tool` and
    event type `tool_call_skipped_duplicate` or equivalent stable name.
  - The dedupe key includes `tool_use_id` and a normalized arguments hash.
- Proof level required: `tested`
- Status: `open`

#### Enabler: Add ToolExecutionPlan types and planner

- Purpose:
  - Separate planning from execution so approval and replay decisions happen
    before side effects.
- Why needed:
  - OpenHive governance needs auditable pre-execution decisions.
- Done when:
  - `server/hive/agent/tools/orchestration.py` contains typed plan structures or
    imports them from a focused `tool_planning.py` module.
  - Planner returns plan records with `run_id`, `turn`, `tool_use_id`,
    `tool_name`, `capability_ids`, arguments preview/hash,
    `requires_approval`, `approval_policy`, `idempotency_key`, and
    `resume_status`.
  - Unknown/blocked tools become planned rejected results, not runtime crashes.
  - Unit tests cover ready, unknown, validator-blocked, approval-required,
    duplicate-completed, and mixed batch plans.
- Likely files/surfaces:
  - `server/hive/agent/tools/orchestration.py`
  - `server/hive/agent/tools/registry.py`
  - `server/hive/agent/runtime.py`
  - `server/tests/test_agent/test_tool_execution_plan.py`
- Proof level required: `tested`
- Status: `open`

#### Enabler: Add conservative approval policy resolver

- Purpose:
  - Decide whether a planned tool call can run, must wait for PM/operator
    approval, or should be blocked.
- Why needed:
  - Approval decisions should be explicit and auditable, not hidden in each tool.
- Done when:
  - policy resolver uses existing runtime policy, capability ids, tool metadata,
    and governance surfaces
  - the first policy set covers only known high-impact lanes such as governed
    change application, dev-task patch application, workspace command/patch
    actions, installed skill mutation, and PM notification as needed
  - low-risk read-only tools remain non-approval by default
  - tests prove high-impact tools require approval and read-only tools do not
- Likely files/surfaces:
  - `server/hive/agent/runtime_policy.py`
  - `server/hive/agent/tools/orchestration.py`
  - `server/hive/capabilities/bindings.py`
- Proof level required: `tested`
- Status: `open`

#### Bug: Direct execution prevents pre-approval audit for some side effects

- Expected:
  - Every side-effecting tool has an auditable decision before side effects.
- Actual:
  - Current registry validates and hooks before execution, but does not persist a
    plan that can survive interruption.
- Repro / trigger:
  - Any model response with a side-effecting tool call and process interruption
    between model response and completion.
- Likely root cause:
  - Tool execution predates resumable approval requirements.
- Fix direction:
  - Insert a tool planning phase between LLM response and registry execution;
    store the plan in `RunState` before executing ready calls.
- Regression test needed:
  - runtime test that interrupts after plan persistence and before execution
- Proof level required: `tested`
- Status: `open`

### Epic: Unified Approval/Rejection Output

- Type: story + enabler + bug
- Current status: `partially_done`
- Why it exists:
  - Governed changes, post-run review candidates, and dev-task patches support
    approval/rejection, but the model does not receive one common structured
    tool result that allows safe replanning after rejection, expiration, or a
    request for more context.
- In scope:
  - define `ToolApprovalResult` or equivalent typed output
  - normalize statuses: `approved`, `rejected`, `expired`,
    `requires_more_context`, `superseded`, `failed`
  - include `tool_use_id`, approval request id, reason/comment, model-visible
    message, operator-visible audit metadata, and timestamp
  - map governed change review, dev-task patch approval, and post-run review
    review outcomes into this result shape where they are agent-facing
  - append approval/rejection outputs to resumed messages as tool messages
  - record run events and spans for approval wait/result
- Out of scope:
  - changing dashboard UX confirmation primitives in this backend-first slice
  - granting agents authority to self-approve high-impact operations
  - exposing operator comments to the model when policy marks them private
- Dependencies:
  - RunState epic
  - ToolExecutionPlan epic
  - existing `GovernedChangeService`, dev-task approval API, and post-run review
    governance helpers
- Risks:
  - model-visible rejection messages can leak operator-only detail if not
    bounded/sanitized
  - approval APIs can become inconsistent if old bool-only paths remain the
    only public contract
- Proof level required: `tested`
- Current truth / evidence already available:
  - `GovernedChangeService.review_change()` returns `ChangeReviewResult`
  - dev-task approval records applied/rejected events
  - post-run review candidate review returns typed statuses
- Missing proof still required:
  - rejection produces a tool message with the original `tool_use_id`
  - expired approval produces a model-visible safe alternative instruction
  - approval result is persisted and resumable

#### Story: PM rejection lets the agent replan instead of silently stopping

- As a PM/operator:
  - I want to reject a risky proposed action and have the agent understand the
    rejection.
- I want:
  - the model to receive a safe, bounded explanation of the rejection.
- So that:
  - the agent can propose a lower-risk alternative or explain why it cannot
    proceed.
- Acceptance criteria:
  - A rejected approval creates a typed approval result with status `rejected`.
  - The resumed agent turn receives a matching tool result for the original
    `tool_use_id`.
  - Operator comment handling distinguishes model-visible text from audit-only
    comment metadata.
  - Tests prove the model-visible message does not include raw secrets, full
    diffs, or unbounded tool output.
- Proof level required: `tested`
- Status: `open`

#### Enabler: Normalize approval request and result records

- Purpose:
  - Give tool plans and governed actions one approval result contract.
- Why needed:
  - Approval/rejection semantics are currently spread across services.
- Done when:
  - a typed approval request/result module exists under `server/hive/governance/`
    or `server/hive/agent/tools/`
  - existing governed change/dev-task/post-run review paths can convert their
    decisions into the shared result type without losing their domain metadata
  - the result serializer can build a provider-neutral tool message
- Likely files/surfaces:
  - `server/hive/governance/approval_results.py` (new)
  - `server/hive/governance/change_control.py`
  - `server/hive/container/sandbox_api.py`
  - `server/hive/governance/post_run_review.py`
  - `server/tests/test_governance/test_approval_results.py`
- Proof level required: `tested`
- Status: `open`

#### Bug: Rejection is not consistently model-visible

- Expected:
  - Rejection of a pending tool action becomes a structured tool result visible
    to the resumed model turn.
- Actual:
  - Rejection is recorded in domain state but not generally fed back into the
    model's tool-call conversation.
- Repro / trigger:
  - Reject a governed change/dev-task patch that originated from an agent tool
    plan and ask the agent to continue.
- Likely root cause:
  - Approval flows predate resumable run-state and tool-plan semantics.
- Fix direction:
  - Persist approval result in run state and append a tool result on resume.
- Regression test needed:
  - `server/tests/test_agent/test_approval_resume.py`
- Proof level required: `tested`
- Status: `open`

### Epic: Runtime Loop Phase Extraction

- Type: enabler
- Current status: `partially_done`
- Why it exists:
  - `PromptAssembler`, `ContextManager`, `MemorySystem`, and `ToolRegistry` are
    separate, but `HiveAgent._run_inner()` still coordinates too many phases and
    is hard to test in isolation.
- In scope:
  - keep `HiveAgent.run()` as the only public runtime entrypoint
  - extract internal helpers only after RunState and ToolExecutionPlan contracts
    stabilize
  - create small modules for turn preparation, turn resolution, session
    persistence, and response resolution when each extraction can be covered by
    tests
  - preserve current external behavior and config-driven Keeper/Scout/Queen
    instance model
  - keep business terms out of generic runtime modules
- Out of scope:
  - changing `AgentConfig` into OpenAI Agents-style agent classes
  - broad refactors without behavior-preserving tests
  - adding new model call loops outside `HiveAgent`
- Dependencies:
  - RunState and ToolExecutionPlan epics should land first
- Risks:
  - refactor churn can obscure governance behavior changes
  - splitting too aggressively can create framework abstractions without current
    needs
- Proof level required: `tested`
- Current truth / evidence already available:
  - `PromptAssembler.assemble()` and `ContextManager.fit_messages()` already
    isolate some phases
  - runtime tests cover existing run/tool/artifact behavior
- Missing proof still required:
  - phase extraction preserves existing runtime behavior
  - extracted modules have focused unit tests

#### Enabler: Extract turn preparation

- Purpose:
  - Isolate prompt assembly, memory/session hydration, checkpoint restoration,
    tool schema assembly, and context fitting inputs.
- Why needed:
  - Resumable runs need deterministic reconstruction of the next model turn.
- Done when:
  - a `TurnPreparation` result includes system prompt, messages, tool schemas,
    memory/prompt metadata, restored state metadata, and context-fit metadata
  - existing prompt assembly run events remain equivalent
  - tests cover human, scheduler, delegated, and resumed invocation sources
- Likely files/surfaces:
  - `server/hive/agent/turn_preparation.py`
  - `server/hive/agent/runtime.py`
  - `server/tests/test_agent/test_turn_preparation.py`
- Proof level required: `tested`
- Status: `open`

#### Enabler: Extract turn resolution

- Purpose:
  - Decide whether a model response is final text, tool calls, duplicate
    notification suppression, interruption, max-turn failure, or no-response
    failure.
- Why needed:
  - Approval interruptions and resumed tool outputs should be explicit turn
    outcomes.
- Done when:
  - response decisions are represented by a typed `TurnResolution` result
  - duplicate `notify_pm` suppression remains covered
  - max-turn and no-response failures remain loud typed failures
- Likely files/surfaces:
  - `server/hive/agent/turn_resolution.py`
  - `server/hive/agent/runtime.py`
  - `server/tests/test_agent/test_turn_resolution.py`
- Proof level required: `tested`
- Status: `open`

#### Enabler: Extract session persistence and response resolution

- Purpose:
  - Keep memory save, session summary persistence, post-run review, response
    hook, and final run status updates separate from the main loop.
- Why needed:
  - Completed, failed, interrupted, and resumed runs need distinct persistence
    behavior.
- Done when:
  - session scratch and summary persistence still work
  - post-run review runs only after safe completed response boundaries
  - response hooks still emit bounded payloads
  - tests cover completed, failed, max-turn, and interrupted paths
- Likely files/surfaces:
  - `server/hive/agent/session_persistence.py`
  - `server/hive/agent/response_resolution.py`
  - `server/hive/agent/runtime.py`
- Proof level required: `tested`
- Status: `open`

### Epic: Observability Taxonomy and Dashboard-Readiness

- Type: enabler + story
- Current status: `partially_done`
- Why it exists:
  - Tracing and run events exist, but stable operation names and hook alignment
    are incomplete. Dashboard and release audit need a consistent vocabulary.
- In scope:
  - define stable span operation names and event categories
  - avoid duplicate nested `llm.chat` spans unless intentionally parent/child
  - add tool planning and approval spans/events
  - align hook payloads with span/run-event payloads where useful
  - add tests for span operation names emitted by representative runs
  - update docs to name the taxonomy and proof caveats
- Out of scope:
  - building full dashboard UI in the first observability slice
  - storing raw prompts or raw tool outputs in spans
  - changing external tracing providers
- Dependencies:
  - ToolExecutionPlan and approval result epics for new event types
- Risks:
  - too much metadata in spans can leak secrets or bloat DB
  - renaming existing operations without compatibility can break dashboard/API
    consumers
- Proof level required: `tested`
- Current truth / evidence already available:
  - `server/hive/tracing.py` records `ExecutionSpan`
  - runtime uses `agent.run`, `llm.chat`, and `tool.execute` spans
  - `agent_run_events` already record prompt/llm/tool/memory/context/review
- Missing proof still required:
  - stable taxonomy is documented
  - tests verify representative event/span names

#### Story: Maintainer can inspect a run timeline without reading raw prompts

- As a maintainer:
  - I want a stable run/turn/tool/approval/memory timeline.
- I want:
  - enough bounded metadata to diagnose runtime behavior.
- So that:
  - debugging and release proof do not require exposing prompt bodies, secrets,
    or full tool outputs.
- Acceptance criteria:
  - Run events include categories for `run`, `prompt`, `turn`, `llm`, `tool`,
    `approval`, `memory`, `context`, `guardrail`, `delegation`, `sandbox`, and
    `review` when those phases occur.
  - Spans use stable operation names such as `agent.run`, `agent.turn`,
    `llm.chat`, `tool.plan`, `tool.execute`, `tool.approval`,
    `memory.recall`, `memory.compaction`, `guardrail.*`, `sandbox.exec`, and
    `post_run_review`.
  - Span/run-event payloads are bounded and do not include raw secrets or full
    prompts.
  - Existing trace detail APIs continue to return valid data.
- Proof level required: `tested`
- Status: `open`

#### Enabler: Add runtime observability taxonomy document

- Purpose:
  - Make event/span naming a contract rather than ad hoc strings.
- Why needed:
  - Dashboard, audit, tests, and future docs need stable names.
- Done when:
  - `docs/runtime-contracts.md` lists the taxonomy and what each event/span may
    include
  - the doc distinguishes source-tested taxonomy from live dashboard proof
- Likely files/surfaces:
  - `docs/runtime-contracts.md`
  - `server/hive/tracing.py`
  - `server/hive/agent/hooks.py`
- Proof level required: `tested`
- Status: `open`

#### Task: Add span/event regression tests

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/tests/test_agent/test_runtime_observability.py`
  - `server/tests/test_agent/test_runtime.py`
- Depends on:
  - taxonomy names chosen
- Done when:
  - tests run a representative final-response run and a tool-call run and assert
    required event/span operation names
- Validation owner / lane:
  - backend unit/contract

### Epic: Guardrail Stages

- Type: enabler + story
- Current status: `partially_done`
- Why it exists:
  - OpenHive has validators and policies, but guardrails are not explicit
    runtime stages. Explicit stages make policy ordering, hooks, audit, and
    tests clearer.
- In scope:
  - introduce stage labels for input guardrail, tool input guardrail, tool output
    guardrail, and response guardrail
  - reuse existing runtime policy, capability registry, tool validator, sandbox
    policy, microcompaction, and response hook behavior
  - return typed guardrail results: `passed`, `blocked`, `requires_approval`,
    `warned`, `failed`
  - record bounded guardrail events and spans
  - keep fail-open/fail-closed behavior explicit per guardrail class
- Out of scope:
  - adding broad content moderation or business-specific sentiment logic to
    `server/hive/`
  - replacing existing tool validator immediately
  - making guardrails LLM-dependent in gateway paths
- Dependencies:
  - ToolExecutionPlan and observability taxonomy
- Risks:
  - guardrails can become a dumping ground for business logic
  - response guardrails can accidentally suppress valid channel output if too
    aggressive
- Proof level required: `tested`
- Current truth / evidence already available:
  - `ToolRegistry` validates tool calls before hooks
  - `runtime_policy` controls memory/tool/delegation behavior
  - `microcompact_tool_results()` bounds tool outputs
  - response hook exists before final response emit
- Missing proof still required:
  - guardrail stage results are explicit and logged
  - high-risk tool inputs are blocked or approval-gated before side effects
  - tool outputs are classified/microcompacted before model re-entry

#### Story: Runtime applies guardrails in a predictable order

- As a maintainer:
  - I want guardrails to run in a documented order.
- I want:
  - input, tool input, tool output, and response checks to produce typed results.
- So that:
  - policy regressions are testable and audit-friendly.
- Acceptance criteria:
  - A representative run records guardrail events in the expected order.
  - Tool input guardrail blocks a disallowed tool call before execution.
  - Tool output guardrail classifies and bounds large output before it re-enters
    messages.
  - Response guardrail can emit a warning/suppression event without mutating
    Pydantic models in place.
- Proof level required: `tested`
- Status: `open`

#### Enabler: Add guardrail result types

- Purpose:
  - Make guardrail outcomes typed and reusable.
- Why needed:
  - Planning, runtime events, and hooks need a common shape.
- Done when:
  - `server/hive/agent/guardrails.py` or equivalent defines guardrail stages and
    typed results
  - result payloads are bounded and serializable
  - tests cover pass/block/approval/warn outcomes
- Likely files/surfaces:
  - `server/hive/agent/guardrails.py`
  - `server/hive/agent/runtime_policy.py`
  - `server/hive/agent/tools/registry.py`
- Proof level required: `tested`
- Status: `open`

### Epic: Provider-Neutral Model Item Extensions

- Type: enabler + spike
- Current status: `partially_done`
- Why it exists:
  - OpenHive already has provider-neutral `LLMResponse`, but future support for
    streaming, reasoning, Responses API, Anthropic tool-use variants, and retry
    advice needs richer internal items without adopting OpenAI Responses items.
- In scope:
  - extend provider base types with OpenHive-owned model items such as
    `ModelMessage`, `ModelToolCall`, `ModelReasoning`, `ModelUsage`,
    `ModelResponse`, and `ModelStreamEvent`, or evolve existing `LLMResponse`
    in a backward-compatible way
  - add provider capability metadata for tool calls, streaming, reasoning,
    context window, and response format support
  - keep current providers working through adapters
  - add tests for Anthropic and OpenAI-compatible conversions
  - add optional `stream_response()` only if a concrete runtime consumer lands in
    the same or next slice
- Out of scope:
  - forcing all agents to use structured final output
  - converting OpenHive internals to OpenAI Responses item schemas
  - adding new vendor SDKs in this initiative
- Dependencies:
  - runtime state/turn resolution should clarify what response shape is needed
- Risks:
  - a broad provider abstraction rewrite can destabilize currently working model
    paths
  - exposing reasoning content as final answer can be provider-sensitive and
    should stay policy-governed
- Proof level required: `tested` for adapter changes; `spike` if only design
- Current truth / evidence already available:
  - `server/hive/agent/providers/base.py` defines `LLMResponse`, `ToolCall`, and
    `TokenUsage`
  - `openai_compat.py` already handles Qwen `reasoning_content` fallback
  - `anthropic.py` converts tool-use ids
- Missing proof still required:
  - richer response/item structure remains provider-neutral
  - current providers still pass existing runtime tests

#### Spike: Choose backward-compatible model item shape

- Unknown:
  - whether to add new `ModelResponse` alongside `LLMResponse` or evolve
    `LLMResponse` in place.
- Question to answer:
  - What is the smallest internal structure needed for resumable tool planning,
    reasoning metadata, and future streaming without rewriting providers now?
- Timebox:
  - one focused backend design/test spike
- Output expected:
  - short design note in this spec or a companion issue draft with chosen type
    names, migration path, and non-goals
- Follow-up decision:
  - implement the minimal type extension only after runtime state needs are
    clear
- Exit criteria:
  - no provider rewrite is required for RunState/ToolExecutionPlan Phase 1

#### Enabler: Add provider capability metadata

- Purpose:
  - Let runtime/validation know whether a provider supports tool calls,
    streaming, reasoning metadata, and structured output.
- Why needed:
  - future model routing and response handling should not infer capabilities only
    from model names.
- Done when:
  - provider base exposes a typed capability snapshot
  - model registry metadata remains static and not a live pricing table
  - tests cover OpenAI-compatible and Anthropic capability snapshots
- Likely files/surfaces:
  - `server/hive/agent/providers/base.py`
  - `server/hive/agent/providers/__init__.py`
  - `server/hive/agent/provider_catalog.py`
- Proof level required: `tested`
- Status: `open`

### Epic: Workspace Manifest and Snapshot Contract

- Type: enabler + spike
- Current status: `partially_done`
- Why it exists:
  - Dev-task workspace layout, artifact manifest, archive seeding, and apply
    relay exist, but workspace manifest/snapshot semantics are not yet a
    reusable runtime contract for resume, audit, and provider-neutral sandbox
    evolution.
- In scope:
  - define OpenHive-native `WorkspaceManifest`, `WorkspaceSnapshot`,
    `WorkspaceClient`, and `WorkspaceSession` concepts only around current
    local/docker/k8s/codex paths
  - map current dev-task metadata and artifact manifest into these concepts
  - preserve `SandboxCommandService` and `DevTaskWorkspaceManager` behavior
  - document snapshot/resume expectations and apply-back caveats
  - avoid new provider dependencies
- Out of scope:
  - adding a `SandboxAgent`
  - adding new sandbox vendors
  - claiming remote/cluster snapshot proof without live evidence
- Dependencies:
  - RunState should include only pointers to sandbox/dev-task resume state in the
    first slice
- Risks:
  - mixing host workspace paths with sandbox-local paths can reintroduce apply
    relay confusion
  - over-abstracting workspace clients before one more provider exists can add
    complexity without value
- Proof level required: `tested` for local/dev-task mapping;
  `blocked_by_environment` for K8s/live resume
- Current truth / evidence already available:
  - `DevTaskWorkspaceManager` writes `meta.json`, `prompt.txt`, and
    `artifacts/manifest.json`
  - `sandbox_api.py` supports archive seeding and apply relay
  - `docs/container-runtime-contracts.md` documents current proof caveats
- Missing proof still required:
  - manifest/snapshot types preserve requested/source workspace paths correctly
  - run state can point to sandbox/dev-task resume state without raw host path
    assumptions

#### Story: Maintainer can reason about workspace resume state

- As a maintainer:
  - I want dev-task workspace state described by stable manifest/snapshot terms.
- I want:
  - host path, task-local repo, artifacts, logs, patch manifest, and apply-back
    target to be explicit.
- So that:
  - resumable runs and sandbox approvals do not confuse host and sandbox
    filesystem boundaries.
- Acceptance criteria:
  - `WorkspaceManifest` or equivalent serializes task id, repo path class,
    artifact refs, target paths, requested workspace path presence, source
    workspace path presence, and apply-back mode without exposing secrets.
  - Tests cover local path, archive-seeded path, and apply relay selection.
  - Docs state that live remote/K8s apply-back proof remains environment-gated.
- Proof level required: `tested` plus `blocked_by_environment` for live remote
- Status: `open`

#### Spike: Decide first snapshot persistence mechanism

- Unknown:
  - whether first workspace snapshots should be DB rows, manifest files, or
    pointers from `RunState` to existing dev-task metadata.
- Question to answer:
  - What is the smallest persistence mechanism that supports resumable approvals
    without duplicating large workspace state?
- Timebox:
  - one backend design spike
- Output expected:
  - decision note and follow-up tasks
- Follow-up decision:
  - implement only pointers in `RunState` if full snapshot persistence is not
    required yet
- Exit criteria:
  - no raw workspace archive or full patch content is stored in run state

### Epic: MCP Extension-Source Spike

- Type: spike
- Current status: `open`
- Why it exists:
  - OpenAI Agents has MCP lifecycle support, but OpenHive currently has no
    first-class MCP substrate and existing live-search specs explicitly avoid raw
    MCP pass-through. Any future MCP support must enter through extension/plugin
    governance.
- In scope:
  - define a non-implementation design for MCP as an extension-owned tool source
  - specify mapping from MCP server/tool metadata to OpenHive capability ids,
    policy, approval, audit, and tool output guardrails
  - identify lifecycle needs: connect, list tools, schema strict conversion,
    cleanup, failure formatting
  - identify security boundaries: credentials, network, scopes, and output
    handling
- Out of scope:
  - implementing MCP client/server support now
  - exposing MCP tools directly to `HiveAgent`
  - using MCP to replace native `search_live`, browser, skill, or governed
    workspace tools
- Dependencies:
  - ToolExecutionPlan and guardrail stages provide the future integration points
- Risks:
  - raw MCP can bypass OpenHive governance if added as a shortcut
  - MCP schemas and outputs can be too broad without strict conversion and
    microcompaction
- Proof level required: `source_only` for design; implementation deferred
- Current truth / evidence already available:
  - live-search specs document that direct MCP support is out of scope
  - extension and capability docs define OpenHive plugin/capability boundaries
- Missing proof still required:
  - no implementation proof required until a future MCP issue is accepted

#### Spike: Draft MCP-as-extension contract

- Unknown:
  - exact lifecycle and security contract for MCP-backed extension tools.
- Question to answer:
  - How can an MCP server become a governed OpenHive extension tool source
    without bypassing capability registry, ScopedDB, approval, audit, and output
    guardrails?
- Timebox:
  - one design spike after tool planning/guardrails land
- Output expected:
  - issue draft or docs section with integration points and non-goals
- Follow-up decision:
  - either create a narrow MCP implementation issue or keep MCP deferred
- Exit criteria:
  - no runtime code path is added in this initiative

### Epic: Documentation, Validation, and Migration Alignment

- Type: enabler
- Current status: `open`
- Why it exists:
  - Runtime governance changes affect contributor expectations, release proof,
    and possibly dashboard/shared contracts.
- In scope:
  - update `docs/runtime-contracts.md` for RunState, tool planning, approval
    results, guardrails, spans, and proof levels
  - update `docs/container-runtime-contracts.md` if workspace snapshot/apply-back
    claims change
  - update release validation docs only if new validation commands or release
    gates are introduced
  - add migration notes for new DB tables/columns and legacy run behavior
  - keep public claims precise about source-tested vs live-proven behavior
- Out of scope:
  - marketing/public website copy unless requested separately
  - duplicating `AGENTS.md` policy in docs
- Dependencies:
  - each backend slice should update docs when behavior becomes real
- Risks:
  - docs can overclaim resumability before end-to-end approval resume is tested
  - private companion docs can drift if public docs do not receive contributor
    relevant conclusions
- Proof level required: `tested` for docs/test alignment;
  `blocked_by_environment` for live proof claims
- Current truth / evidence already available:
  - current docs already distinguish preview/local, relay-backed, and live proof
    caveats in related areas
- Missing proof still required:
  - docs updated alongside code slices
  - validation commands documented and passing

#### Task: Add backend validation matrix for runtime governance

- Owner type needed: backend
- Files/surfaces likely affected:
  - `docs/runtime-contracts.md`
  - `docs/release-acceptance-test-plan.md` if release gates change
  - `server/tests/test_agent/`
  - `server/tests/test_governance/`
- Depends on:
  - first RunState and ToolExecutionPlan slices
- Done when:
  - docs name targeted tests required for source-tested completion
  - release docs do not claim live resume proof unless live evidence exists
- Validation owner / lane:
  - docs + backend test lane

## 5. Validation Plan

### Unit / Contract

- Verify:
  - `RunState` typed model validates status transitions and malformed payloads.
  - run-state store creates, loads, updates, interrupts, resumes, completes,
    fails, expires, and preserves completed tool-call ids.
  - `ToolExecutionPlan` planner handles ready, unknown, blocked,
    requires-approval, rejected, duplicate-completed, and mixed batch calls.
  - approval/rejection result serializer creates provider-neutral tool messages
    with matching `tool_use_id`.
  - guardrail stages return typed pass/block/warn/approval results.
  - provider adapters still produce existing `LLMResponse` behavior after any
    model item extensions.
  - workspace manifest/snapshot mapping handles local, archive-seeded, and apply
    relay path classes.
- Minimum pass condition:
  - targeted backend pytest files pass with no network or live provider access.
- Required for done: yes

### Integration

- Verify:
  - a mocked `HiveAgent` run can persist a tool plan, interrupt for approval,
    reload state, append approval/rejection tool output, skip completed calls,
    and finish.
  - existing tool execution, microcompaction, tool artifact persistence, session
    scratch, post-run review, and run events still work.
  - governed change and dev-task approval paths can map decisions into shared
    approval result types without breaking current APIs.
  - DB migration applies cleanly and existing run records without run-state rows
    remain readable.
- Minimum pass condition:
  - targeted integration-style backend tests pass using local test DB/session
    factories.
- Required for done: yes

### E2E / Operator Workflow

- Verify:
  - once dashboard/shared contracts expose the new state, PM/operator can see a
    pending approval, approve/reject it, and observe the resumed run timeline.
  - existing dashboard risky-action confirmation behavior still works if approval
    APIs or shared contracts change.
- Minimum pass condition:
  - fixture-backed dashboard tests pass for any changed API/UI surface.
  - no dashboard work is required for backend-only slices.
- Required for done:
  - no for backend-only first slices
  - yes once shared/dashboard contracts are changed

### Smoke / Deployment / Live Proof

- Verify:
  - source-local backend smoke can run `python3 scripts/validate.py quick` after
    the main backend slices.
  - live backend/dashboard/sandbox approval resume is proven only when the
    environment is available.
  - K8s or remote sandbox workspace resume/apply-back proof is not claimed until
    live evidence exists.
- Minimum pass condition:
  - local quick validation passes for `tested`
  - live proof artifacts are captured separately for `live_proven`
- Required for done:
  - yes for local tested completion
  - no for live/K8s proof unless the ticket explicitly requires live proof
- Environment-gated items:
  - real provider-backed model calls
  - live PM/operator approval through dashboard/IM
  - remote sandbox or K8s workspace apply-back
  - MCP server integration if a future implementation ticket is accepted

Suggested targeted commands:

- Backend tests:
  - `cd server && .venv/bin/python -m pytest tests/test_agent/test_run_state.py -v --tb=short -m "not integration"`
  - `cd server && .venv/bin/python -m pytest tests/test_agent/test_tool_execution_plan.py -v --tb=short -m "not integration"`
  - `cd server && .venv/bin/python -m pytest tests/test_agent/test_approval_resume.py -v --tb=short -m "not integration"`
  - `cd server && .venv/bin/python -m pytest tests/test_governance/test_approval_results.py -v --tb=short -m "not integration"`
  - `cd server && .venv/bin/python -m pytest tests/test_agent/test_runtime_observability.py -v --tb=short -m "not integration"`
- Existing regression suites to rerun after touching runtime/tool paths:
  - `cd server && .venv/bin/python -m pytest tests/test_agent/ -v --tb=short -m "not integration"`
  - `cd server && .venv/bin/python -m pytest tests/test_governance/ -v --tb=short -m "not integration"`
  - `cd server && uv run ruff check hive/ tests/`
- Repo-level validation after main slices:
  - `python3 scripts/validate.py quick`

## 6. Definition Of Done

- Source done means:
  - new code preserves `HiveAgent` as the only runtime
  - new DB state is typed, scoped, migration-backed, and documented
  - tool planning happens before side-effecting execution
  - approval/rejection results can be serialized as model-visible tool outputs
  - no raw prompts, secrets, or unbounded tool outputs are stored in new state
  - docs name behavior and proof caveats for the completed slice
- Tested done means:
  - targeted backend tests pass for run state, tool planning, approval result,
    resume/dedupe, guardrail, and observability behavior touched by the slice
  - existing runtime/tool/governance tests continue to pass
  - ruff passes on touched backend surfaces
  - repo-root quick validation passes before broad merge if the slice is not
    docs-only or isolated
- Live proven means:
  - a real operator approval/resume flow completes in a live backend/dashboard or
    IM environment
  - any sandbox/dev-task apply-back proof uses the actual target topology named
    in the claim
  - evidence is saved under `.artifacts/` with dates, environment, command, and
    result summary
- Still blocked if:
  - DB migration cannot be validated from current head
  - approval resume only works in memory and not after reload
  - side-effecting duplicate suppression lacks persisted completed-call ids
  - docs imply live or K8s proof that has not actually run
  - the implementation adds a second agent runtime or raw MCP bypass

## 7. Recommended Delivery Order

1. Add `RunState` types, persistence, migration, and store tests.
2. Add `ToolExecutionPlan` types/planner and integrate the planner before tool
   execution without changing approval behavior yet.
3. Add completed tool-call ledger and duplicate-skip behavior on resume.
4. Add approval request/result types and rejection/expiration model-visible tool
   messages.
5. Integrate approval interruption/resume into `HiveAgent` with mocked runtime
   tests.
6. Add observability taxonomy events/spans for tool planning, approval wait, and
   resume.
7. Add explicit guardrail stage result types and wire first tool input/output
   guardrail events.
8. Extract runtime loop phases after behavior is covered by tests.
9. Extend provider-neutral response types only as needed by the above slices.
10. Add workspace manifest/snapshot pointers for dev-task resume state.
11. Run the MCP-as-extension design spike after tool planning and guardrails are
    stable.
12. Update docs and validation/release proof wording after each concrete slice.

Parallel-safe items:

- Provider capability metadata can proceed in parallel with RunState if it does
  not touch `HiveAgent._run_inner()`.
- Workspace manifest/snapshot design can proceed in parallel with approval
  result work if it only touches `container/dev_task_workspace.py` and docs.
- Observability taxonomy documentation can begin before implementation, but code
  tests should land with the event/span changes.
- MCP design spike can proceed independently as docs-only work after this spec,
  but no runtime implementation should begin until planning/guardrails exist.

Must stay serial:

- RunState before approval resume.
- ToolExecutionPlan before side-effecting approval/dedupe behavior.
- Approval result serialization before model-visible rejection/resume tests.
- Runtime phase extraction after behavior-preserving tests exist.
- Dashboard/shared contract exposure after backend state model is tested.

Do not start until:

- Any `SandboxAgent`/multi-agent class proposal is removed or rejected as a
  non-goal.
- Existing dirty worktree changes are understood by the implementer; do not
  revert unrelated work.
- DB migration head and local test DB expectations are confirmed.

Protocol / backlog updates required after each completed phase:

- `.artifacts/codex-run-state.md`
- `.artifacts/codex-verification-log.md`
- `.artifacts/codex-backlog-reconciliation.md`

If those protocol files do not exist in a local run, create scoped notes under
`.artifacts/runtime-governance/` instead of the repo root.

## 8. Ticketization

- Initiative: Resumable agent runtime governance
  - Epic: RunState and checkpoint ledger
    - Enabler: Add typed RunState model and store
      - Task: Add migration and model indexes
      - Task: Add status transition tests
      - Task: Add legacy completed-run compatibility tests
    - Story: Operator can resume an interrupted governed agent run
      - Task: Add approval-interrupted run-state fixture
      - Task: Add resume helper and mocked runtime test
    - Bug: Agent checkpoint cannot express approval interruption safely
      - Task: Make run-state authoritative for interrupted runs
  - Epic: ToolExecutionPlan and idempotent tool execution
    - Enabler: Add ToolExecutionPlan types and planner
      - Task: Add planned call model with capability ids and argument hash
      - Task: Add planner tests for ready/blocked/unknown/approval/duplicate
    - Enabler: Add conservative approval policy resolver
      - Task: Map high-impact tools/capabilities to approval policies
      - Task: Keep read-only tools non-approval by default
    - Story: Side-effecting tool calls do not execute twice after resume
      - Task: Persist completed tool-call ledger
      - Task: Add duplicate skip tool result
  - Epic: Unified approval/rejection output
    - Enabler: Normalize approval request and result records
      - Task: Add approval result model and serializer
      - Task: Map governed change/dev-task/post-run review decisions
    - Story: PM rejection lets the agent replan instead of silently stopping
      - Task: Append rejection tool output on resume
      - Task: Add rejection sanitization tests
    - Bug: Rejection is not consistently model-visible
      - Task: Add regression test for rejected approval resume
  - Epic: Runtime loop phase extraction
    - Enabler: Extract turn preparation
    - Enabler: Extract turn resolution
    - Enabler: Extract session persistence and response resolution
  - Epic: Observability taxonomy and dashboard-readiness
    - Story: Maintainer can inspect a run timeline without reading raw prompts
    - Enabler: Add runtime observability taxonomy document
    - Task: Add span/event regression tests
  - Epic: Guardrail stages
    - Story: Runtime applies guardrails in a predictable order
    - Enabler: Add guardrail result types
  - Epic: Provider-neutral model item extensions
    - Spike: Choose backward-compatible model item shape
    - Enabler: Add provider capability metadata
  - Epic: Workspace manifest and snapshot contract
    - Story: Maintainer can reason about workspace resume state
    - Spike: Decide first snapshot persistence mechanism
  - Epic: MCP extension-source spike
    - Spike: Draft MCP-as-extension contract
  - Epic: Documentation, validation, and migration alignment
    - Task: Add backend validation matrix for runtime governance
    - Task: Update runtime/container contract docs after each shipped slice

Suggested labels if converted to GitHub issues:

- `area:runtime`
- `area:tools`
- `area:governance`
- `area:sandbox`
- `type:enabler`
- `type:bug`
- `type:spike`
- `priority:p1`
- `release-impact:hardening`

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - RunState and approval outputs must not move provider secrets, gateway relay
    tokens, dashboard/session secrets, or cloud credentials into agent-readable
    storage.
  - Gateway must not gain LLM calls while supporting approval resume.
  - Approval resume must preserve project/agent scope through `ScopedDB`.
- Secret handling:
  - Store metadata such as env key names, counts, ids, hashes, and bounded
    previews only.
  - Never persist API key values, full headers, auth tokens, or raw provider
    request/response bodies in run state, spans, or events.
- Workspace / filesystem boundaries:
  - `requested_workspace_path` and `source_workspace_path` need clear path-class
    metadata; remote sandbox paths cannot assume host filesystem access.
  - RunState should point to dev-task/workspace records and artifacts rather
    than embedding archives or full patch bodies.
  - Apply relay proof must distinguish operator-local relay from model-token
    relay.
- Provider or network assumptions:
  - Unit tests should mock provider responses and not require network access.
  - Provider-neutral model item changes should preserve Anthropic and
    OpenAI-compatible behavior.
  - Streaming and Responses API support are future work unless a concrete
    consumer and tests land in this initiative.
- Places people may overclaim completion:
  - A `RunState` table alone is not resumable approval proof.
  - In-memory duplicate suppression is not completed-call ledger proof.
  - Rejection recorded in `agent_changes` is not model-visible rejection output
    proof.
  - Fixture-backed dashboard approval is not live sandbox/provider proof.
  - Local source tests are not K8s or remote sandbox proof.
  - An MCP design spike is not MCP support.
- Docs that must change if behavior changes:
  - `docs/runtime-contracts.md` for RunState, tool planning, approval result,
    guardrail, and taxonomy contracts
  - `docs/container-runtime-contracts.md` for workspace snapshot/apply-back
    behavior
  - `docs/release-acceptance-test-plan.md` if release validation gates change
  - `docs/ARCHITECTURE.md` only if current invariant wording needs a more
    precise proof caveat
- Architecture red lines:
  - Do not add multiple agent runtime classes.
  - Do not bypass `AgentPool` for lifecycle/delegation.
  - Do not bypass `ScopedDB` for scoped persistence.
  - Do not add business-specific terms to generic runtime modules.
  - Do not route MCP, sandbox, or provider calls around Plugins/Skills/
    Capabilities/Governance layers.
