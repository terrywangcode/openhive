# OpenHive Runtime Contracts

This document captures the runtime contract layer that guides the next phase of
OpenHive agent work.

It focuses on three areas:

- context governance
- runtime hooks
- classification of new memory-like surfaces

Use this together with [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) when changing
prompt assembly, memory, compaction, or response-handling behavior.

## 1. Context governance pipeline

OpenHive does not treat all context material as one interchangeable history
blob.

The runtime governs five material classes differently:

1. prompt contract
2. durable memory layers
3. retrieved semantic memory
4. recent dialogue
5. tool-result artifacts

The intended runtime order is:

1. assemble role prompt and runtime context
2. load durable memory layers
3. optionally attach retrieved semantic memory
4. fit recent messages into the current budget
5. execute tools
6. microcompact bulky tool outputs before they become ordinary history
7. refresh session scratch at safe turn boundaries
8. flush durable facts before lossy compaction when pressure is high
9. compact old dialogue in stages only when needed

### Protected surfaces

- role prompt and runtime context are protected and must not be summarized away
- durable memory is budgeted, but it is still a protected contract surface
- session scratch is continuity state and must not silently become
  project-durable memory

### Compaction order

- tool results are the first compaction target
- dialogue compaction is a late-stage control
- chunking is preferred over one monolithic summary when history grows large
- compaction must preserve identifiers, pending work, constraints, file paths,
  URLs, and decision history

### Observability requirements

The runtime contract expects bounded events to expose at least:

- whether semantic recall ran
- which memory layers were loaded
- how many messages were trimmed pre-call
- how many tool results were microcompacted
- whether durable-memory flush ran
- whether compaction used chunking or fallback
- whether post-run review ran or skipped
- which post-run review candidate types were emitted

## 2. Runtime hook contract

OpenHive already has tool lifecycle hooks, but the next runtime phase needs a
stable contract beyond tool execution alone.

### Hook families

| Hook family | Purpose | Default failure mode |
| --- | --- | --- |
| Prompt hooks | prompt metadata collection, retrieval-budget decisions, prompt policy warnings | fail open |
| Compaction hooks | compaction tracing, fallback instrumentation, context-governance review | fail open |
| Tool hooks | reuse and normalize existing tool lifecycle reporting | keep existing tool semantics; policy hooks may fail closed |
| Response hooks | final response validation, duplicate-message suppression, channel-output guards, and safe post-run review triggering after a completed response boundary | fail open unless explicitly configured as governance-critical |

### Payload rules

Hook payloads must be typed and bounded.

They should include stable identifiers such as:

- `project_id`
- `agent_id`
- `trace_id`
- `run_id`

They should not rely on loose unbounded dict blobs or pass full raw prompts and
full raw tool outputs through every callback by default.

### Ownership rules

- runtime owns invocation order
- tools may participate, but do not define the hook bus contract
- policy and observability consumers must not mutate core runtime state unless
  the hook contract explicitly allows it

## 3. Memory-like surface classification

OpenHive must not adopt new memory-like files from external agent systems
without classification first.

Every new memory-like surface must be placed into one of these buckets:

1. project-shared durable memory
2. runtime-managed continuity state
3. operator personalization or setup metadata

Before a new file surface is added, the design must answer:

- who owns it
- who may write it
- whether it is injected into prompts
- whether it is durable across runs
- whether it may contain private or sensitive data

If those answers are unclear, the surface is not ready to become part of the
supported OpenHive contract.

### RunState records

`RunState` is runtime-managed continuity state for one resumable agent run. It
complements, but does not replace, `agent_runs`, `agent_run_events`,
`execution_spans`, or agent-level checkpoints.

Current source-tested behavior:

- statuses are explicit: `running`, `interrupted`, `awaiting_approval`,
  `completed`, `failed`, `expired`, and `cancelled`
- state is persisted in the project-scoped `agent_run_states` table through
  `ScopedDB`; old `agent_runs` do not require backfilled state rows
- persisted payloads are typed and bounded: message snapshots, pending tool
  calls, pending approval refs, approval results, completed tool-call ids,
  completed-call ledger previews, session-summary version, workspace resume
  pointers, and transition metadata
- message, argument, error, and result text is sanitized and size-bounded before
  it enters run-state JSON; raw provider requests, reusable secrets, full
  prompts, and unbounded tool outputs are not part of this contract
- status changes and approval-result recording emit bounded run events and keep
  the matching `agent_runs` status aligned when a run row exists
- approval resume decisions enter through a typed `RunResumeRequest` boundary
  that validates the run status, `approval_request_id`, `tool_use_id`, pending
  approval ref, and pending tool call before recording model-visible output
- duplicate submissions of the same approval decision are idempotent, while
  conflicting duplicate decisions fail closed; same-runtime resume calls are
  serialized before side effects, and approval-result recording wins a scoped DB
  compare-and-set over the current RunState payload before any approved tool
  execution so separate runtime replicas cannot both claim stale pending
  approvals; expired pending approvals are converted into explicit expired
  approval-result tool messages
- runs with multiple pending approval-required tool calls stay in
  `awaiting_approval` after each partial approval result; the runtime records the
  corresponding tool result, returns a bounded "still awaiting approval"
  response, and resumes the model loop only after all tool-call results for the
  original assistant turn exist
- approved decisions whose pending tool-call arguments cannot be replayed
  without truncation or sanitization fail closed before the tool is executed;
  live approval-required calls with unreplayable arguments are rejected before
  interruption so the model can replan with bounded, non-sensitive inputs
- live `HiveAgent` runs create RunState rows when scoped DB persistence is
  available, keep bounded replay snapshots current, and record successful tool
  calls in the completed-call ledger without changing the single runtime loop

Proof caveat: these slices prove the typed store, migration model, bounded
serialization, reload, transitions, completed-call ledger, and approval-result
resume snapshots by backend tests. Store-level approval resume validation now
covers terminal, missing, mismatched, expired, duplicate, and conflicting
decisions. Runtime tests prove live RunState creation, snapshot updates,
completed tool-call ledger recording, run-event sequence alignment,
same-runtime concurrent duplicate serialization, cross-runtime duplicate
serialization through the scoped RunState compare-and-set, pre-interruption
rejection for unreplayable approval arguments, and approved/rejected
continuation through the shared `HiveAgent` loop. Runtime tests also prove
partial multi-approval resume remains interrupted until all pending tool calls
have model-visible results. Gateway tests prove the project-scoped operator
relay path through `AgentPool`; remote container
entrypoint tests prove the authenticated `/run` resume contract plus the
`/resume-run` compatibility alias. Dashboard pending-approval UI rendering
remains a follow-up.

### ToolExecutionPlan records

`ToolExecutionPlan` is the source-tested pre-side-effect decision boundary for
model-requested tool calls. The runtime now creates a bounded plan before
calling the existing `ToolRegistry` execution path.

Current source-tested behavior:

- each planned call records run id, turn, tool-use id, tool name, capability
  ids, argument preview/hash, idempotency key, decision status, and approval
  policy metadata
- statuses include `ready`, `requires_approval`, `blocked`, `completed`,
  `skipped_duplicate`, `failed`, and `rejected`
- unknown tools and validator-blocked calls are represented as planned
  rejected/blocked decisions instead of only appearing after execution
- the runtime's default tool policy marks high-impact tools such as
  `apply_dev_task_patch`, `approve_change`, and `run_project_command` as
  approval-required before execution; low-risk read-only tools remain
  non-approval by default
- duplicate-completed calls can be identified from a completed tool-call id
  ledger and skipped with a bounded model-visible tool result so the side
  effect is not repeated
- approval-required planned calls interrupt live `HiveAgent` runs before tool
  hooks or side effects, persist matching pending tool-call and approval refs in
  RunState, and return a bounded awaiting-approval response to the caller
- argument previews and decision reasons are sanitized and bounded; raw
  provider requests, secrets, and unbounded tool outputs are not stored in the
  plan

Proof caveat: this slice proves planning and runtime pre-execution plan
creation with backend tests while preserving current execution behavior for
non-duplicate calls. Runtime tests now prove that approval-required plans stop
before side effects and persist `awaiting_approval` RunState refs without
manual plan injection. Registry tests prove pre-execution plans run the tool
validator before reporting ready/blocked status. Resume tests prove operator
decisions continue from those refs without modeling the decision as a plain user
message; live runs pass the active completed-call ledger into planning when
RunState is available.

### Approval result messages

Tool approvals, rejections, expirations, superseded requests, and failures use a
shared provider-neutral `ToolApprovalResult` shape when an outcome must be fed
back to a resumed model turn.

Current source-tested behavior:

- statuses are explicit: `approved`, `rejected`, `expired`,
  `requires_more_context`, `superseded`, and `failed`
- serialized model-visible output is a normal OpenHive tool message with the
  original `tool_use_id`, the approval request id, status, and bounded safe
  message
- operator comments and domain review messages are audit metadata by default;
  they are sanitized and are not copied into model-visible content unless a
  caller deliberately supplies separate safe text
- rejected or expired approval decisions can be recorded through the typed
  resume boundary, appended as matching tool messages, and continued through the
  same private `HiveAgent` loop used by fresh runs
- approved decisions load the original pending tool call from RunState, execute
  it once through the normal tool registry path, append the real tool result
  with the original `tool_use_id`, and record the completed-call ledger before
  continuing the shared loop
- approval resume returns a typed runtime status instead of requiring callers to
  infer `resumed`, `already_recorded`, or `expired` from human-readable reply text
- the project API exposes a bounded approval-resume route that authorizes the
  project, validates the run's project-owned agent id, maps the operator
  decision into `ToolApprovalResult`, and relays continuation through
  `AgentPool.resume_run()`
- governed change reviews, dev-task patch decisions, and post-run review
  outcomes can map into the shared result type without changing their current
  domain storage

Proof caveat: this slice proves approval result serialization and sanitization
by backend tests. The RunState store can append these messages as
resume-visible snapshots and clear matching pending approval refs, and runtime
tests prove rejected approval resume continues through `HiveAgent` without
adding a plain user confirmation. Runtime tests also prove approved resume
executes the original pending tool call once and skips duplicate approved
submissions after the decision is already recorded, including the case where two
runtime instances race without sharing an in-memory lock. Gateway route tests
prove the project-scoped relay path and conflict mapping; container entrypoint
tests prove remote pool parity for authenticated `/run` resume requests and the
`/resume-run` compatibility alias; dashboard UI rendering remains a follow-up.

### Guardrail stage results

Guardrails use typed stage results so policy ordering and audit events can share
one bounded shape.

Current source-tested behavior:

- stages are explicit: `input`, `tool_input`, `tool_output`, and
  `response_output`
- statuses are explicit: `passed`, `blocked`, `requires_approval`, `warned`,
  and `failed`
- each result carries an explicit failure mode, `fail_open` or `fail_closed`
- reasons, model-visible messages, and metadata values are sanitized and
  bounded before becoming event payloads

Proof caveat: this slice proves reusable guardrail result types only. Wiring
guardrail events into the runtime loop and replacing existing validators with
staged guardrail calls are follow-up implementation slices.

### Observability taxonomy

Runtime event categories and span operation names are stable enough for backend
tests, audit logs, and future dashboard timelines to share a vocabulary.

Source-tested event categories:

- `run`, `prompt`, `turn`, `llm`, `tool`, `approval`, `memory`, `context`,
  `guardrail`, `delegation`, `sandbox`, and `review`
- implementation-support categories such as `hook`, `skill`, and `checkpoint`
  may also appear when those phases run

Source-tested span operations:

- `agent.run`, `agent.turn`, `llm.chat`, `tool.plan`, `tool.execute`,
  `tool.approval`, `memory.recall`, `memory.compaction`, `guardrail.input`,
  `guardrail.tool_input`, `guardrail.tool_output`,
  `guardrail.response_output`, `sandbox.exec`, and `post_run_review`

Payloads must stay bounded and must not include raw prompts, raw provider
requests, reusable secrets, or unbounded tool output. Dashboard timeline
rendering remains a future API/UI proof item.

### Workspace manifest pointers

Resumable runtime state should point at workspace resume state instead of
embedding archives, patches, or raw command logs. Dev-task workspaces expose a
source-tested `WorkspaceManifest` shape for that purpose.

Current source-tested behavior:

- manifests record task id, repo path class, apply-back mode, task root, repo
  path, artifact manifest path, target paths, source/requested workspace path
  presence, and whether an apply relay is configured
- repo path classes distinguish task-local, external-local, and archive-seeded
  workspaces
- apply-back modes distinguish task workspace, source workspace, requested
  workspace, apply relay, and unavailable
- the manifest stores path pointers and booleans only; it does not inline raw
  workspace archives, patch content, command logs, provider secrets, or relay
  tokens

Proof caveat: local manifest mapping is covered by backend tests. Remote/K8s
apply-back remains environment-gated and must not be claimed without live
topology evidence.

### Post-run review candidates

Post-run review candidates are a runtime-managed continuity lane, not an
implicit durable-memory write path.

The supported contract is:

- candidate rows persist in bounded database storage rather than a new
  prompt-injected Markdown surface
- project-scoped dashboard API routes expose candidate list, detail, queue
  summary, and typed review actions without local schema redefinition in web
- candidate creation may reference durable-memory or installed-skill targets,
  but it must not mutate those targets silently
- durable-fact promotion into `MEMORY.md` or a dated memory log must route
  through an explicit governed review/apply action with previewable diffs
- installed-skill patch candidates must translate into the existing local-copy
  proposal lane rather than mutating a promoted template directly
- candidate queues must track review timestamps, counts, and expiration so
  stale continuity state can decay without hidden accumulation
- project review actions stay honest about their effect:
  - approving `durable_fact` applies a governed `memory_promotion`
  - approving `installed_skill_patch` applies a governed installed-local-copy
    change immediately through the existing change-control lane while still
    preserving the audit record and never mutating a promoted template
  - `continuity_note` remains runtime-managed continuity state and may be
    dismissed from the queue, but it is not promoted into durable memory
- the real project API caller path refreshes stale candidate expiry on list,
  detail, summary, and review requests, and emits bounded lifecycle logs when
  candidates age out
- governed promotion and application remain explicit and auditable; the
  dashboard may still collapse them into one operator action when the runtime
  can safely approve and apply through the same bounded governance path

## 4. Subprocess Runtime Contracts

OpenHive preserves an argv-first governed execution model. Runtime hardening
does not add a broad shell, terminal, `bash`, or `bash -c` tool surface.

### Environment Contract

- subprocesses use `hive.runtime.subprocess_env.build_subprocess_env()` for
  common env construction
- sensitive parent env names such as provider API keys, database credentials,
  dashboard/session secrets, gateway relay tokens, app credentials, and cloud
  credentials are scrubbed from inherited env by default
- governed skills run with parent-env inheritance disabled and receive only the
  safe base env required to locate the interpreter and writable runtime basics
- explicit direct-env exceptions remain opt-in and name-based, such as the
  documented sandbox `codex_cli` provider-env allowlist
- env policy metadata may include safe facts such as mode, key names, or counts,
  but never env values

### Output Contract

- subprocess stdout/stderr status surfaces use
  `hive.runtime.command_output.summarize_command_output()` for bounded previews
- summaries include state, exit code, run id, stream sizes, omitted character
  counts, truncation flags, redaction flags, and retrieval hints
- skill error paths include bounded output summaries for timeout, non-zero exit,
  empty output, and invalid JSON while preserving successful parsed JSON results
- full sandbox command logs remain available only through explicit log retrieval
  routes; prompt-facing and status-facing surfaces must not inline unbounded logs

### Process-Session Contract

- governed process-session operations are list, poll, log, and cancel over
  existing sandbox command ids; this contract does not create arbitrary commands
- session metadata includes command id, project id, backend, state, pid, exit
  code, duration, timeout/cancel flags, bounded output previews, and log
  retrieval hints
- project scoping is enforced before command status, logs, or cancellation are
  returned
- expanding this contract to dev-task ids or dashboard-specific controls should
  reuse the same safe metadata shape rather than introducing a shell-like API

### Progress Event Contract

- tool progress and skill runtime events may include a nested `subprocess`
  metadata object
- allowed metadata includes tool use id, subprocess run id, state, pid, duration,
  output sizes, timeout/cancel flags, artifact ids, and env policy mode
- progress/runtime events must not include env values, raw unbounded output, or
  unsanitized argv values
