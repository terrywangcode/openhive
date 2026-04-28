# Structural Spec: Human-In-The-Loop Approval Resume

Use this spec with:

- `docs/issue-drafts/resumable-agent-runtime-governance-spec.md`
- `docs/runtime-contracts.md`
- `docs/ARCHITECTURE.md`
- `server/hive/agent/runtime.py`
- `server/hive/agent/run_state.py`
- `server/hive/agent/tools/orchestration.py`
- `server/hive/agent/tools/registry.py`
- `server/hive/governance/approval_results.py`
- `server/hive/pool/`
- `server/hive/gateway/api/projects.py`
- `packages/shared/` only if dashboard/API contracts are exposed

This spec defines the remaining deferred work for durable human-in-the-loop
(HITL) approval resume. It assumes the already-landed runtime-governance slices
exist: `RunState`, `ToolExecutionPlan`, completed tool-call ledger, approval
result tool messages, live RunState snapshots, guardrail result types,
observability taxonomy, and approval-required no-side-effect tool holds.

## 1. Summary

- Problem:
  - OpenHive can source-test run state, planning, approval result messages, and
    no-side-effect approval holds, but it cannot yet complete the durable HITL
    loop: pause a live `HiveAgent` run on a pending side-effecting tool call,
    accept an external approval/rejection/expiration, and resume the same
    logical run without duplicate side effects.
  - Approval-required tool calls currently have enough typed planning metadata
    to be held safely, but the runtime still needs a first-class interruption
    path that records `pending_tool_calls` and `pending_approvals` and returns
    control to the caller instead of continuing as a normal completed run.
  - User/operator confirmation must not be modeled as an ordinary user prompt.
    The approval decision is a governed runtime event that must resume the exact
    pending `tool_use_id` as either a real tool result or a structured approval
    result tool message.
  - Gateway/dashboard approval surfaces can authorize and relay a decision, but
    they must remain LLM-free and must route lifecycle operations through
    `AgentPool`.
- Desired outcome:
  - OpenHive implements the durable HITL paradigm:
    `user prompt -> LLM -> approval-required interrupt -> operator decision ->
    approved tool execution or rejection tool result -> LLM -> normal loop`.
  - `HiveAgent` remains the only runtime; `HiveAgent.run()` remains the normal
    user-message entrypoint, and a new resume method reuses the same private
    runtime loop helper rather than creating another loop.
  - `RunState` is the source of truth for interrupted runs, pending tool calls,
    pending approvals, approval results, completed tool-call dedupe, bounded
    replay messages, and workspace pointers.
  - Approved decisions execute the original pending tool call once, append the
    actual bounded tool result, record completion, and continue the model loop.
  - Rejected, expired, superseded, failed, or more-context decisions append a
    `ToolApprovalResult` as the matching model-visible tool message and continue
    the model loop so the model can replan safely.
  - The implementation is source-tested through backend unit/integration tests
    before any dashboard or public API claims are made.
- Primary users/roles affected:
  - PM/operators approving risky actions, dev-task patches, governed changes,
    and future guardrail-driven tool holds
  - maintainers proving runtime governance, idempotency, and audit behavior
  - Keeper/Scout/Queen configured `HiveAgent` instances
  - dashboard and gateway users viewing pending approvals and resuming runs
- Assumptions:
  - `HiveAgent` remains the only agent runtime class.
  - Gateway and Gateway Bot remain LLM-free; gateway only authorizes and relays
    approval decisions.
  - Agent lifecycle and resume routing go through `AgentPool`.
  - Scoped data access goes through `ScopedDB`.
  - RunState stores bounded normalized snapshots, never raw provider requests,
    full prompts, reusable secrets, auth tokens, or unbounded tool output.
  - Fresh web/chat sessions may resume a pending run by `run_id` and approval
    reference; the in-memory chat message list is not the source of truth.
- Non-goals:
  - adding a second runtime loop or a new agent class
  - treating natural-language user confirmation as the approval source of truth
  - holding an in-memory coroutine open while waiting for human approval
  - dashboard polish before backend source tests prove the resume contract
  - raw MCP runtime support or sandbox provider matrix expansion
  - changing shared contracts without synchronized server/web updates

## 2. Classification

- Goal:
  - Complete durable HITL approval resume for side-effecting tool calls while
    preserving OpenHive's single-runtime and scoped-governance architecture.
- Initiative:
  - Resumable agent runtime governance follow-up: HITL approval continuation.
- Epic(s):
  - Resume contract and RunState validation
  - Approval-required runtime interruption
  - HiveAgent resume loop reuse
  - AgentPool resume routing
  - Gateway/API approval continuation
  - Dashboard/session surfaces for pending approvals
  - Idempotency, expiration, and concurrency hardening
  - Documentation and release proof alignment
- Existing backlog / issue / protocol references:
  - `docs/issue-drafts/resumable-agent-runtime-governance-spec.md`
  - `docs/runtime-contracts.md`
  - `.artifacts/runtime-governance/codex-run-state.md`
  - `.artifacts/runtime-governance/codex-verification-log.md`
  - `.artifacts/runtime-governance/codex-backlog-reconciliation.md`

Major item classification:

- story:
  - PM/operator can approve, reject, or let an approval request expire, and the
    agent continues from that decision without repeating completed side effects.
  - Dashboard/gateway can show a pending approval as an actionable runtime state
    rather than as an ordinary chat prompt.
- enabler:
  - Add typed resume request/result models and strict RunState resume validation.
  - Extract a private loop helper inside `HiveAgent` that supports both fresh
    runs and resumed runs.
  - Add `AgentPool` resume routing that loads/creates the configured agent and
    invokes the runtime resume method.
  - Add gateway route(s) that authorize approval decisions and relay them
    through `AgentPool`.
- bug:
  - Approval-required tool calls are not yet persisted as a true interrupted
    runtime state that can be resumed after process/session boundaries.
  - Treating confirmation as a normal user message would not satisfy tool-call
    pairing and can cause duplicate side effects.
- spike:
  - Decide the smallest dashboard contract for pending approvals and run resume
    status after backend behavior is tested.

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/agent/runtime.py`
  - `server/hive/agent/run_state.py`
  - `server/hive/agent/tools/orchestration.py`
  - `server/hive/agent/tools/registry.py`
  - `server/hive/governance/approval_results.py`
  - `server/hive/agent/guardrails.py` if staged guardrails start requesting
    approval
- Pool/lifecycle:
  - `server/hive/pool/base.py`
  - `server/hive/pool/local.py` and any other concrete pool implementation
  - tests under `server/tests/test_pool/` or existing pool-focused tests
- Gateway/API:
  - `server/hive/gateway/api/projects.py`
  - existing approval relay surfaces for dev tasks, governed changes, and
    post-run review only when they need to call runtime resume
- Dashboard/shared contracts:
  - `packages/shared/` and `web/` only after backend source tests prove the API
    shape
  - likely surfaces: run detail, trace detail, dev-task approval, governed
    change review, and pending approval cards
- Docs/protocol:
  - `docs/runtime-contracts.md`
  - this spec
  - existing runtime-governance artifacts under `.artifacts/runtime-governance/`
- External dependencies / environment:
  - deterministic backend tests required for `tested`
  - browser/dashboard E2E only after API exposure exists
  - no new vendor SDK, network dependency, or sandbox provider dependency

## 4. Scope Breakdown By Epic

### Epic: Resume Contract and RunState Validation

- Type: enabler
- Current status: `open`
- Why it exists:
  - Approval decisions need a typed boundary that is separate from ordinary user
    prompts and can be validated against the pending `RunState` before the
    runtime continues.
- In scope:
  - add typed request/result shapes, for example `RunResumeRequest`,
    `RunResumeResult`, `RunResumeStatus`, and typed errors
  - add `RunStateStore.load_for_resume(run_id)` or equivalent
  - validate status is `awaiting_approval` or `interrupted`, not terminal
  - validate `approval_request_id` and `tool_use_id` match pending refs
  - validate expiration before resume
  - make approval result recording idempotent by approval request id
  - reject cross-project access via existing `ScopedDB` scope filters
- Out of scope:
  - executing tools or calling LLM from the store
  - exposing public APIs before runtime-level tests pass
- Dependencies:
  - current `RunState`, `PendingToolCall`, `PendingApprovalRef`, and
    `ToolApprovalResult`
- Risks:
  - accepting a mismatched approval decision can unblock the wrong tool call
  - idempotency that silently ignores conflicting decisions can hide operator
    errors
- Proof level required: `tested`
- Current truth / evidence already available:
  - RunState can store pending approvals and append approval result tool
    messages in store-level tests
- Missing proof still required:
  - validation for terminal, expired, missing, mismatched, duplicate, and
    cross-project resume attempts

#### Enablers

##### Enabler: Add Typed Resume Request And Result Models

- Purpose:
  - Make approval continuation explicit at the runtime boundary.
- Why needed:
  - A plain user prompt cannot safely encode authorization, tool-call pairing,
    or idempotency semantics.
- Done when:
  - request includes `run_id`, `approval_request_id`, `tool_use_id`,
    `ToolApprovalResult`, and optional actor/audit fields
  - result distinguishes `resumed`, `already_recorded`, `expired`, `not_found`,
    `terminal`, `mismatch`, and `failed`
  - models are frozen/typed and sanitize bounded audit fields
- Likely files/surfaces:
  - `server/hive/agent/run_state.py`
  - `server/tests/test_agent/test_approval_resume.py`
- Proof level required: `tested`
- Status: `open`

##### Enabler: Add Strict RunState Resume Validation

- Purpose:
  - Protect the pending approval/tool-call pair before any model/tool resume.
- Why needed:
  - Prevent duplicate approvals, stale approvals, and incorrect tool resumes.
- Done when:
  - terminal states cannot resume
  - expired approvals become typed expired approval results
  - duplicate same-result submissions are idempotent
  - conflicting duplicate submissions fail loudly
  - pending approval refs/tool calls are cleared only after a valid decision is
    recorded
- Likely files/surfaces:
  - `server/hive/agent/run_state.py`
  - `server/tests/test_agent/test_approval_resume.py`
- Proof level required: `tested`
- Status: `open`

### Epic: Approval-Required Runtime Interruption

- Type: enabler + bug
- Current status: `open`
- Why it exists:
  - The runtime must stop at the HITL boundary and persist pending state instead
    of continuing as though approval-required were a normal tool result.
- In scope:
  - when `ToolExecutionPlan.approval_required_calls` is non-empty, build
    `PendingToolCall` and `PendingApprovalRef` records
  - persist `RunState` status `awaiting_approval`
  - keep the assistant tool-call message in the bounded replay snapshot
  - do not append a normal tool result for the pending call yet
  - return a bounded user-visible message indicating approval is required
  - mark `agent_runs.status` consistently, using `awaiting_approval` or a
    documented equivalent if shared status constraints require one
  - emit `approval/tool_call_requires_approval` and `run_state_interrupted`
    events with bounded payloads
- Out of scope:
  - dashboard approval UI in this epic
  - holding an async task open for human input
  - executing the held tool before approval
- Dependencies:
  - `ToolExecutionPlan` approval-required decisions
  - `RunStateStore.interrupt`
- Risks:
  - accidentally marking held tool calls completed
  - provider adapters may require a subsequent matching tool message; this must
    be supplied only during resume
- Proof level required: `tested`
- Current truth / evidence already available:
  - ToolRegistry can hold approval-required calls without side effects and
    runtime can emit approval-category events
- Missing proof still required:
  - live `HiveAgent.run()` returns interrupted/awaiting approval without making
    another LLM call after the held assistant tool call

#### Stories

##### Story: Operator Sees A Durable Approval Wait Instead Of A Completed Run

- As a PM/operator:
  - I want risky tool calls to pause and request approval.
- I want:
  - the run to be visibly awaiting approval with a stable approval id.
- So that:
  - I can approve/reject later from a fresh session without losing context.
- Acceptance criteria:
  - a model-requested approval-required tool does not execute
  - the run state contains exactly one pending tool call and approval ref
  - completed tool-call ledger is unchanged for the held call
  - the caller receives a bounded approval-required message
  - run/event payloads contain no raw full prompt, raw provider request, or
    unbounded tool output
- Proof level required: `tested`
- Status: `open`

#### Tasks

##### Task: Persist Pending Approval Refs From ToolExecutionPlan

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/agent/runtime.py`
  - `server/hive/agent/run_state.py`
  - `server/tests/test_agent/test_approval_resume.py`
  - `server/tests/test_agent/test_runtime.py`
- Depends on:
  - resume validation helpers
- Done when:
  - `HiveAgent.run()` records pending call/ref and stops before side effects
- Validation owner / lane:
  - backend runtime tests

### Epic: HiveAgent Resume Loop Reuse

- Type: enabler
- Current status: `open`
- Why it exists:
  - The resumed path must continue the same logical agent loop without creating
    a second runtime class or duplicating LLM/tool loop behavior.
- In scope:
  - add `HiveAgent.resume_from_run_state(...)` or a similarly scoped method
  - keep `HiveAgent.run()` as the normal fresh-prompt entrypoint
  - extract only the minimal private helper needed to share loop execution, for
    example `_continue_loop(...)`
  - initialize active `run_id`, trace id, event sequence, session id, and
    delegation context from the loaded RunState
  - reconstruct bounded provider-neutral message dicts from normalized RunState
    snapshots
  - pass completed tool-call ids into planning/execution
  - on approved decision, execute the original pending tool call once and append
    its actual tool result before calling the LLM again
  - on rejected/expired/superseded/failed/more-context decision, append the
    `ToolApprovalResult` tool message before calling the LLM again
  - finish, fail, or re-interrupt the RunState consistently with the resulting
    runtime outcome
- Out of scope:
  - broad runtime module extraction beyond what tests require
  - replacing prompt assembly, memory, checkpoint, or span behavior wholesale
- Dependencies:
  - resume validation and approval interruption
- Risks:
  - duplicating the runtime loop can create divergent behavior
  - normal prompt assembly can accidentally add a new user prompt during resume
    and break tool-call pairing
  - incomplete message reconstruction can fail provider adapters
- Proof level required: `tested`
- Current truth / evidence already available:
  - `HiveAgent` records live RunState snapshots and completed ledgers
- Missing proof still required:
  - end-to-end source test for approve -> execute pending tool once -> tool
    result -> LLM final answer
  - end-to-end source test for reject -> approval result tool message -> LLM
    replans without side effect

#### Enablers

##### Enabler: Extract Shared Private Loop Helper

- Purpose:
  - Let fresh runs and resumed runs use the same tool/LLM loop logic.
- Why needed:
  - OpenHive must not create a second runtime loop.
- Done when:
  - fresh `run()` tests still pass
  - resume method calls the shared helper
  - helper accepts existing messages, start turn, existing run state, and resume
    mode without accepting raw provider payloads
- Likely files/surfaces:
  - `server/hive/agent/runtime.py`
  - `server/tests/test_agent/test_runtime.py`
- Proof level required: `tested`
- Status: `open`

##### Enabler: Resume Approved Pending Tool Call

- Purpose:
  - Execute the originally approved tool call once and continue the model loop.
- Why needed:
  - Approved HITL continuation should produce a real tool result, not a user
    prompt confirmation.
- Done when:
  - pending call args are loaded from RunState
  - tool executes once
  - completed ledger records the tool id
  - duplicate resume does not execute the tool again
  - model sees assistant tool call followed by matching tool result
- Likely files/surfaces:
  - `server/hive/agent/runtime.py`
  - `server/hive/agent/tools/registry.py`
  - `server/tests/test_agent/test_approval_resume.py`
- Proof level required: `tested`
- Status: `open`

##### Enabler: Resume Rejected Or Expired Pending Tool Call

- Purpose:
  - Feed a structured tool message back to the model for safe replanning.
- Why needed:
  - Rejection/expiration should not be free-form prompt text.
- Done when:
  - `ToolApprovalResult.to_tool_message()` is appended with matching
    `tool_use_id`
  - pending refs are cleared
  - completed ledger is not updated for a rejected/expired side effect
  - model is called once with the structured result and can return a new answer
    or new tool plan
- Likely files/surfaces:
  - `server/hive/agent/runtime.py`
  - `server/hive/agent/run_state.py`
  - `server/tests/test_agent/test_approval_resume.py`
- Proof level required: `tested`
- Status: `open`

### Epic: AgentPool Resume Routing

- Type: enabler
- Current status: `open`
- Why it exists:
  - Gateway and other callers must not instantiate or address concrete runtime
    objects directly.
- In scope:
  - add an abstract `AgentPool.resume_run(...)` method or equivalent lifecycle
    operation
  - implement local pool support by acquiring the correct configured
    `HiveAgent` and invoking its resume method
  - preserve idle/lifecycle semantics and release behavior
  - route by project id, agent id, run id, and approval result
- Out of scope:
  - distributed pool locking beyond clear status checks and idempotency
  - background job queues unless needed by existing pool implementations
- Dependencies:
  - HiveAgent resume method
- Risks:
  - bypassing pool lifecycle can break container/local pool parity
  - resuming the wrong agent id can cross scope boundaries
- Proof level required: `tested`
- Current truth / evidence already available:
  - existing agent lifecycle operations go through `AgentPool`
- Missing proof still required:
  - tests that pool resume calls the configured agent and preserves scope

#### Enablers

##### Enabler: Add Pool Resume Interface

- Purpose:
  - Provide a single lifecycle path for approval continuation.
- Why needed:
  - Gateway must remain runtime-agnostic and LLM-free.
- Done when:
  - base pool interface exposes resume semantics
  - local pool implementation routes to `HiveAgent.resume_from_run_state`
  - tests cover missing agent/run and successful resume call
- Likely files/surfaces:
  - `server/hive/pool/base.py`
  - `server/hive/pool/local.py`
  - `server/tests/test_pool/` or nearest existing pool tests
- Proof level required: `tested`
- Status: `open`

### Epic: Gateway/API Approval Continuation

- Type: story + enabler
- Current status: `open`
- Why it exists:
  - Operators need an authorized route to approve/reject pending runtime tool
    calls from dashboard/gateway flows.
- In scope:
  - add a project-scoped approval resume endpoint after backend runtime tests
    pass
  - authorize current user/operator against project and approval surface
  - map domain decisions into `ToolApprovalResult`
  - call `AgentPool.resume_run(...)`
  - return a bounded response that distinguishes resumed, awaiting approval,
    completed, failed, expired, or already processed
  - preserve gateway LLM-free architecture
- Out of scope:
  - direct gateway LLM calls
  - raw provider request forwarding
  - frontend UI until API shape stabilizes
- Dependencies:
  - AgentPool resume routing
  - shared API contract only if exposed to dashboard
- Risks:
  - endpoint can become a scope/auth bypass if it accepts arbitrary run ids
  - API can overclaim completion if resume returns another approval wait
- Proof level required: `tested`; dashboard E2E later may be `live_proven` or
  fixture-backed depending on environment
- Current truth / evidence already available:
  - gateway already has project routes and dev-task approval proxy routes
- Missing proof still required:
  - route tests for authorization, project scope mismatch, approved, rejected,
    duplicate, terminal, and expired cases

#### Stories

##### Story: Operator Decision Resumes A Pending Agent Run

- As a PM/operator:
  - I want to approve or reject a pending tool call from a trusted surface.
- I want:
  - the agent to continue from the exact pending tool call.
- So that:
  - risky side effects require approval without losing the agent's task context.
- Acceptance criteria:
  - unauthorized users cannot resume a run
  - project-scope mismatches return 403/404 consistently with existing gateway
    conventions
  - approved decisions execute the pending tool at most once
  - rejected decisions append model-visible rejection tool output and continue
    to a final/replanned response
  - duplicate decision submissions are idempotent or typed conflicts
  - response payload is typed and bounded
- Proof level required: `tested`
- Status: `open`

#### Tasks

##### Task: Add Project-Scoped Runtime Approval Resume Route

- Owner type needed: backend
- Files/surfaces likely affected:
  - `server/hive/gateway/api/projects.py`
  - server API models near existing project route models
  - `server/tests/test_gateway/test_api_projects.py`
- Depends on:
  - `AgentPool.resume_run(...)`
- Done when:
  - route tests prove auth, scope, success, duplicate, and terminal cases
- Validation owner / lane:
  - gateway backend tests

### Epic: Dashboard And Session Surfaces

- Type: story + spike
- Current status: `open`
- Why it exists:
  - Human operators need a clear surface for pending approval refs and resume
    results, but the API shape should follow backend proof.
- In scope:
  - expose pending approval status on run detail or a dedicated approval list
  - show bounded context: tool name, reason, approval surface, requested time,
    expiry, and safe model-visible preview
  - submit approve/reject/expire decisions through the typed route
  - show whether resume completed, failed, or awaits another approval
- Out of scope:
  - large dashboard redesign
  - displaying raw prompts, raw provider payloads, secrets, or unbounded tool
    output
- Dependencies:
  - gateway API contract
- Risks:
  - UI can imply approval applies to a different tool or stale run
  - shared contract drift if server/web/types are not updated together
- Proof level required:
  - `tested` for unit/API contract
  - fixture-backed E2E if route is surfaced in browser tests
- Current truth / evidence already available:
  - dashboard already has project settings and dev-task operation tests
- Missing proof still required:
  - API response model and frontend behavior tests after backend route lands

#### Spikes

##### Spike: Decide Minimal Pending Approval UI Contract

- Unknown:
  - whether first UI should live on run detail, dev-task approval, or a small
    pending approvals panel.
- Question to answer:
  - what is the smallest UI that proves the operator workflow without widening
    scope?
- Timebox:
  - one implementation session after gateway API tests pass
- Output expected:
  - chosen route/component files and shared API type changes
- Follow-up decision:
  - implement UI or defer to backend-only release note
- Exit criteria:
  - maintainer can point to one concrete UI path and validation command

### Epic: Idempotency, Expiration, And Concurrency Hardening

- Type: enabler
- Current status: `open`
- Why it exists:
  - HITL approvals are frequently clicked twice, retried after network errors,
    or resumed after process restarts.
- In scope:
  - idempotent approval result recording keyed by `approval_request_id`
  - conflict detection for different results on the same approval request
  - expiration handling that appends an expired tool approval result
  - completed-call dedupe during approved resume
  - bounded run events for duplicate/conflict/expired cases
  - optional optimistic transition guard if current DB helper supports it safely
- Out of scope:
  - full distributed lock manager in the first pass
  - exactly-once execution across all possible external side effects without
    tool-level idempotency support
- Dependencies:
  - resume validation and runtime resume method
- Risks:
  - partial tool execution followed by crash can still need tool-specific
    idempotency keys and external reconciliation
- Proof level required: `tested`
- Current truth / evidence already available:
  - completed tool-call ledger exists and duplicate skips are source-tested
- Missing proof still required:
  - duplicate approved resume does not execute the tool twice
  - duplicate rejected resume does not append duplicate tool messages

## 5. Validation Plan

### Unit / Contract

- Verify:
  - typed resume request/result models validate and sanitize fields
  - RunState resume validation rejects terminal, expired, mismatched, and
    cross-scope cases
  - approval result idempotency and conflicts are explicit
  - `ToolApprovalResult` remains model-visible only through tool message shape
- Minimum pass condition:
  - targeted tests under `server/tests/test_agent/test_approval_resume.py`
    pass
- Required for done: yes

### Runtime Integration

- Verify:
  - approval-required tool plans interrupt `HiveAgent.run()` before side effects
  - approved resume executes original pending tool once and continues to LLM
  - rejected/expired resume appends matching tool approval result and continues
    to LLM
  - completed ledger is used during resume planning/execution
  - event sequence stays ordered across run, RunState, approval, tool, and final
    events
- Minimum pass condition:
  - targeted runtime tests under `server/tests/test_agent/test_runtime.py` and
    `server/tests/test_agent/test_tool_execution_plan.py` pass
- Required for done: yes

### Pool / Gateway Integration

- Verify:
  - `AgentPool.resume_run(...)` routes through the configured agent lifecycle
  - gateway route authorizes user/project/surface and remains LLM-free
  - shared response models are bounded and typed
- Minimum pass condition:
  - pool tests and gateway route tests pass
- Required for done: yes before exposing dashboard/API claims

### Dashboard / E2E / Operator Workflow

- Verify:
  - pending approvals are visible with safe bounded context
  - approve/reject actions call the typed route and render the resumed status
- Minimum pass condition:
  - frontend unit tests and shared contract sync pass; Playwright/fixture-backed
    test only if UI is implemented
- Required for done:
  - no for backend-only source completion; yes for dashboard-facing claim

### Smoke / Deployment / Live Proof

- Verify:
  - optional live backend/dashboard flow can approve a real pending run without
    duplicate side effects
- Minimum pass condition:
  - saved validation log and no secret/raw prompt exposure
- Required for done:
  - no for `tested`; yes for `live_proven`
- Environment-gated items:
  - real provider, deployed dashboard, sandbox relay, K8s, and production-like
    operator approval proof

Recommended validation commands:

```bash
cd server && .venv/bin/python -m pytest tests/test_agent/test_approval_resume.py -v --tb=short -m "not integration"
cd server && .venv/bin/python -m pytest tests/test_agent/test_runtime.py tests/test_agent/test_tool_execution_plan.py -v --tb=short -m "not integration"
cd server && .venv/bin/python -m pytest tests/test_gateway/test_api_projects.py -v --tb=short -m "not integration"
cd server && uv run ruff check hive/ tests/
python3 scripts/validate.py quick
```

## 6. Definition Of Done

- Source done means:
  - typed resume contract exists
  - approval-required runs persist pending state and return awaiting approval
  - `HiveAgent` can resume approved and rejected decisions through the same
    private loop helper
  - pool and gateway routes exist if the feature is externally invokable
  - docs describe proof caveats accurately
- Tested done means:
  - targeted backend tests prove store validation, runtime interruption,
    approved resume, rejected/expired resume, completed-call dedupe, pool
    routing, gateway auth/scope checks, and bounded event payloads
  - ruff and repo-root quick validation pass or documented environment blockers
    exist
- Live proven means:
  - a real operator flow creates a pending approval, resumes it from a fresh
    session/process path, and confirms no duplicate side effect in saved
    evidence
- Still blocked if:
  - no safe runtime/API entrypoint exists for external decisions
  - resume requires a raw user prompt confirmation instead of typed approval
  - side-effecting tools can run before approval or run twice on duplicate
    approval submission
  - gateway bypasses `AgentPool` or calls LLM directly

## 7. Recommended Delivery Order

1. Add typed resume request/result models and strict RunState resume validation.
2. Make approval-required plans interrupt `HiveAgent.run()` and persist pending
   tool/approval refs without executing the tool or continuing to another LLM
   turn.
3. Extract the minimum private `HiveAgent` loop helper needed for both fresh and
   resumed runs while preserving existing tests.
4. Implement rejected/expired resume first because it appends an existing
   `ToolApprovalResult` and does not execute side effects.
5. Implement approved resume and completed-call dedupe around the original
   pending tool call.
6. Add `AgentPool.resume_run(...)` and local pool routing.
7. Add gateway route and API model tests.
8. Add dashboard/shared contract work only after the backend route is stable.
9. Run repo-root quick validation and update docs/progress ledgers.

Parallel-safe items:

- Dashboard UI spike can proceed after gateway response shape is drafted, but
  should not merge before backend API tests are green.
- Docs/proof updates can be prepared alongside implementation but should be
  committed with the behavior they describe.

Must stay serial:

- Runtime resume loop extraction before approved resume execution.
- AgentPool routing before gateway route merges.
- Shared contract/dashboard changes after backend API model is stable.

Do not start until:

- the previous slice has targeted tests passing and a focused commit.
- approval-required interruption semantics are settled; avoid building UI over
  placeholder no-side-effect envelopes.

Protocol / backlog updates required after each completed phase:

- `.artifacts/runtime-governance/codex-run-state.md`
- `.artifacts/runtime-governance/codex-verification-log.md`
- `.artifacts/runtime-governance/codex-backlog-reconciliation.md`
- `docs/runtime-contracts.md` when behavior/proof claims change

## 8. Ticketization

- Initiative: Durable HITL approval resume
  - Epic: Resume contract and RunState validation
    - Enabler: Add typed resume request/result models
    - Enabler: Add strict RunState resume validation
    - Task: Cover terminal, expired, mismatched, duplicate, and cross-scope
      resume attempts
  - Epic: Approval-required runtime interruption
    - Story: Operator sees a durable approval wait instead of a completed run
    - Task: Persist pending approval refs from `ToolExecutionPlan`
    - Task: Return bounded awaiting-approval response and stop before next LLM
      turn
  - Epic: HiveAgent resume loop reuse
    - Enabler: Extract shared private loop helper
    - Enabler: Resume rejected or expired pending tool call
    - Enabler: Resume approved pending tool call
    - Task: Prove completed-call dedupe during duplicate approved resume
  - Epic: AgentPool resume routing
    - Enabler: Add pool resume interface
    - Task: Implement local pool routing and tests
  - Epic: Gateway/API approval continuation
    - Story: Operator decision resumes a pending agent run
    - Task: Add project-scoped runtime approval resume route
    - Task: Add auth/scope/duplicate/terminal route tests
  - Epic: Dashboard and session surfaces
    - Spike: Decide minimal pending approval UI contract
    - Story: Dashboard can render pending approval and submit decision
  - Epic: Idempotency, expiration, and concurrency hardening
    - Enabler: Duplicate decision idempotency
    - Enabler: Expiration-to-tool-result flow
    - Task: Add bounded observability events for conflicts and expirations

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - Approval decisions cross user/dashboard/gateway/runtime boundaries. Gateway
    authorizes and relays; `HiveAgent` executes/resumes; `RunState` persists the
    trusted runtime state.
- Secret handling:
  - Never store raw provider requests, full prompts, tokens, reusable secrets,
    or unbounded tool outputs in RunState, events, spans, tests, or docs.
- Workspace / filesystem boundaries:
  - Workspace resume should use existing manifest/pointer fields. Do not inline
    archives, patches, command logs, or raw workspace contents into RunState.
- Provider or network assumptions:
  - Source tests use mocked providers/tools. Do not claim live provider proof
    until a real environment run is recorded.
- Places people may overclaim completion:
  - Store-level approval result replay is not full live HITL resume.
  - A gateway route that stores a decision but does not continue `HiveAgent` is
    not full resume.
  - A natural-language "yes, approved" prompt is not tool-call-aware approval
    continuation.
  - A no-side-effect approval-required tool envelope is a safe hold primitive,
    not durable interruption by itself.
- Docs that must change if behavior changes:
  - `docs/runtime-contracts.md`
  - `docs/issue-drafts/resumable-agent-runtime-governance-spec.md` if backlog
    status is reconciled there
  - shared API docs/types if a dashboard-facing route is added

## 10. Implementation Notes For Codex

- Start with store-level resume validation because every later slice depends on
  it and it is source-testable without risky loop edits.
- Preserve the existing `HiveAgent.run()` behavior for fresh prompts; add resume
  behavior through the smallest private helper extraction required by tests.
- Do not let approval confirmation enter the LLM as a normal `user` message.
  Resume must append either:
  - a real tool result for an approved pending tool call, or
  - a `ToolApprovalResult.to_tool_message()` result for rejected/expired/etc.
- The resumed message list must contain a valid assistant tool call followed by
  a matching tool message with the same `tool_use_id` before the next LLM call.
- If an approved tool call has already completed, skip execution and append a
  bounded duplicate-completed tool result; do not repeat the side effect.
- If a rejected/expired result is already recorded for the same approval request,
  return an idempotent result instead of appending duplicate model-visible tool
  messages.
- Keep every slice narrow, validated, documented, and committed separately.
