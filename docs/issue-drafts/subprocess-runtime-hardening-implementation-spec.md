# Structural Spec: Subprocess Runtime Hardening For Skills, Sandbox Commands, And Agent Tool Output

Use this implementation-facing spec with:

- `docs/current-status.md`
- `docs/container-runtime-contracts.md`
- `docs/runtime-contracts.md`
- `docs/sandbox-validation-plan.md`
- `docs/release-acceptance-test-plan.md`
- `server/hive/runtime/command_runner.py`
- `server/hive/skills/pipeline.py`
- `server/hive/sandbox/local_command_service.py`
- `server/hive/agent/tools/registry.py`

This spec turns the Hermes-Agent subprocess/runtime analysis into OpenHive-native
work. It intentionally preserves OpenHive's argv-first governed command model
instead of adding an unrestricted shell tool.

## 1. Summary

- Problem:
  - OpenHive already has a strong subprocess foundation, but execution behavior
    is still split across `CommandRunner`, skill subprocesses, sandbox command
    APIs, Keeper helper subprocesses, browser helpers, and container runtime
    launchers.
  - Skill subprocesses currently use `CommandRunner` but inherit the parent env
    unless a caller opts out; this weakens the gateway-only secret boundary and
    makes future skill/runtime proofs harder.
  - Sandbox command lifecycle has create/poll/cancel/log primitives, but the
    agent-facing runtime does not yet expose a unified process-session contract
    similar to the lifecycle contract Hermes applies to terminal background
    work.
  - Large subprocess and skill outputs can still be read or reinjected too
    eagerly instead of consistently going through bounded tool summaries plus
    `tool_artifacts`.
  - Tool progress events describe `queued/running/completed/failed`, but do not
    consistently include subprocess state such as pid, elapsed time, log sizes,
    timeout status, or artifact references.
- Desired outcome:
  - `CommandRunner` becomes the canonical governed subprocess lifecycle
    primitive for OpenHive-owned command execution.
  - Skill and sandbox subprocesses default to secret-safe minimal envs and only
    receive explicit allowlisted env values.
  - Keeper and sandbox dev-task flows gain a typed process-session surface for
    polling logs, cancellation, and output paging without exposing raw shell
    execution.
  - Full stdout/stderr remains inspectable as artifacts or log endpoints, while
    prompt/tool results receive bounded summaries.
  - Runtime progress, traces, and acceptance tests can prove subprocess
    behavior without relying on ad hoc logs or human inference.
- Primary users/roles affected:
  - maintainers
  - PM operators reviewing sandbox/dev-task work
  - Keeper
  - Scout
  - release engineers validating trust-boundary claims
- Assumptions:
  - `HiveAgent` remains the only agent runtime.
  - Gateway code remains LLM-free.
  - Real secrets may only exist in gateway process memory or explicitly
    documented opt-in direct-env subprocess paths.
  - OpenHive should keep argv-based governed execution as the default and avoid
    broad `bash -c` exposure.
  - The default local preview topology may remain in-process, but subprocess
    env and output handling still need to be hardened.
- Non-goals:
  - adding a general-purpose terminal/bash tool to Keeper or Scout
  - replacing the sandbox coding backend in this slice
  - claiming all preview-local paths have a process/container trust boundary
  - solving provider relay migration for every runtime path
  - redesigning the browser subprocess protocol

## 2. Classification

- Goal:
  - Make subprocess execution in OpenHive safe, observable, resumable, and
    consistently governed across skills, sandbox commands, and runtime tools.
- Initiative:
  - Runtime subprocess hardening and process-session lifecycle productization.
- Epic(s):
  - secret-safe subprocess environments
  - `CommandRunner` consolidation and compatibility hardening
  - governed process-session API/tool contract
  - output artifact normalization and progress observability
  - validation, docs, and release-proof alignment
- Existing backlog / issue / protocol references:
  - `docs/current-status.md`
  - `docs/issue-drafts/credential-isolation-and-relay-hardening.md`
  - `docs/issue-drafts/skill-governance-and-validation-gaps.md`
  - `docs/sandbox-validation-plan.md`
  - `docs/release-acceptance-test-plan.md`
  - `docs/container-runtime-contracts.md`
  - `docs/runtime-contracts.md`

Major item classification:

- bug:
  - skill subprocesses can inherit parent env by default
  - large subprocess output can bypass a single prompt-safe normalization layer
- enabler:
  - consolidate governed subprocess launching behind `CommandRunner`
  - add typed subprocess env policy and output-summary contracts
  - add process-session lifecycle metadata to sandbox command status
- story:
  - PM/Keeper can inspect and cancel sandbox command sessions without raw shell
    access
  - maintainers can validate runtime subprocess behavior through deterministic
    tests and trace events
- spike:
  - audit scattered subprocess launchers and classify which must move to
    `CommandRunner` versus which are external lifecycle exceptions

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/runtime/command_runner.py`
  - `server/hive/runtime/execution_classification.py`
  - `server/hive/skills/pipeline.py`
  - `server/hive/sandbox/local_command_service.py`
  - `server/hive/sandbox/api.py`
  - `server/hive/container/sandbox_api.py`
  - `server/hive/agent/tools/registry.py`
  - `server/hive/agent/tools/keeper_tools.py`
  - `server/hive/security/command_executor.py`
  - `server/hive/container/dev_task_backends.py`
  - `server/hive/container/local_agent_runtime.py`
  - `server/hive/browser/playwright_backend.py`
- Dashboard:
  - dev-task review and sandbox status surfaces if process-session fields are
    exposed to operators
- Shared contracts:
  - `packages/shared/api_types.py`
  - `packages/shared/api_types.ts`
- Kubernetes/deploy:
  - no manifest change required for the first source-tested slice
  - K8s smoke proof remains environment-gated
- Docs/protocol:
  - `docs/runtime-contracts.md`
  - `docs/container-runtime-contracts.md`
  - `docs/sandbox-validation-plan.md`
  - `docs/release-acceptance-test-plan.md`
  - `docs/DEVELOPMENT.md`
- Public surfaces:
  - only if docs mention stronger subprocess/secret-boundary guarantees
- External dependencies / environment:
  - deterministic local tests for source/tested proof
  - real sandbox and K8s smoke lanes for `live_proven`

## 4. Scope Breakdown By Epic

### Epic: Secret-Safe Subprocess Environments

- Type:
  - bug + enabler
- Current status: `open`
- Why it exists:
  - OpenHive's architecture says real secrets may only exist in gateway process
    memory, yet subprocess-capable code paths still have env inheritance
    defaults that can leak secrets unless every caller remembers to opt out.
- In scope:
  - define a central subprocess env policy for `CommandRunner`
  - make skills default to `inherit_parent_env=False`
  - block known gateway/provider/internal secret env vars by default even when
    inheritance is enabled for compatibility
  - allow explicit, typed env allowlists for cases that are intentionally
    direct-env, such as documented sandbox `codex_cli` env-auth mode
  - add log/artifact leak-scan fixtures proving blocked env names are absent
- Out of scope:
  - removing the documented `HIVE_SANDBOX_CODEX_AUTH_MODE=env` escape hatch
  - changing how encrypted credentials are stored
  - claiming the in-process `LocalAgentPool` is process-isolated
- Dependencies:
  - existing trust-boundary test harness
  - current skill metadata fields including `required_credentials`
- Risks:
  - existing tests or local workflows may rely on inherited `PATH`, `HOME`, or
    Python runtime variables
  - over-scrubbing can break `unshare`, `python3`, `uv`, `node`, or `codex`
    discovery if the safe PATH policy is too narrow
- Proof level required: `tested`
- Current truth / evidence already available:
  - sandbox `codex_cli` docs already distinguish default secret scrubbing from
    explicit env-auth mode
  - `CommandRunner` already centralizes process-group start, timeout, and
    cancellation for skill and sandbox command paths
- Missing proof still required:
  - skill subprocess envs omit provider keys, DB creds, dashboard secrets, and
    internal relay tokens by default
  - explicit allowlist tests prove only named env vars pass through

#### Bugs

##### Bug: Skill subprocesses inherit parent env by default

- Expected:
  - `SkillPipeline` runs skill scripts with a minimal safe env unless a skill
    or caller explicitly requests and is granted additional env.
- Actual:
  - `SkillPipeline._run_command()` constructs `CommandRunSpec` without setting
    `inherit_parent_env=False`, so `CommandRunner` uses its default parent-env
    inheritance.
- Repro / trigger:
  - run a skill that prints env keys under a process with fake
    `OPENAI_API_KEY`, `DATABASE_URL`, or `HIVE_INTERNAL_SECRET`.
- Likely root cause:
  - `CommandRunSpec.inherit_parent_env` defaults to `True` for sandbox command
    compatibility and skills did not override it.
- Fix direction:
  - make skill execution opt out of inheritance, then add a central safe env
    builder for subprocesses that need PATH/HOME/runtime basics.
- Regression test needed:
  - `server/tests/test_skills/test_skill_subprocess_env.py`
  - assert fake provider and gateway secrets are absent from skill stdout/stderr
    and artifacts.
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Central subprocess env policy

- Purpose:
  - avoid every subprocess caller inventing a different secret-scrubbing rule.
- Why needed:
  - trust-boundary proof depends on one auditable policy rather than scattered
    ad hoc env filters.
- Done when:
  - `CommandRunner` accepts a typed env policy or constructs one from
    `CommandRunSpec`
  - parent inheritance, base safe env, explicit env, secret env, and allowlist
    semantics are documented in code and tests
  - blocked secret names are redacted from logs and metadata
- Likely files/surfaces:
  - `server/hive/runtime/command_runner.py`
  - new `server/hive/runtime/subprocess_env.py`
  - `server/hive/skills/pipeline.py`
  - `server/hive/sandbox/local_command_service.py`
  - `server/hive/container/dev_task_backends.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

### Epic: CommandRunner Consolidation And Lifecycle Hardening

- Type:
  - enabler + spike
- Current status: `open`
- Why it exists:
  - OpenHive already has a shared process runner, but subprocess execution is
    still scattered. A consolidation pass reduces duplicate timeout, env,
    output, and cancellation behavior.
- In scope:
  - audit every non-test subprocess launcher
  - classify launchers as governed command, external helper daemon, lifecycle
    bootstrap, or intentionally direct runtime wrapper
  - migrate governed command paths to `CommandRunner`
  - preserve argv-only execution and `ControlledCommandExecutor` validation
  - add process-group cleanup and monitor-thread regression coverage
- Out of scope:
  - forcing long-lived daemons such as Playwright helper into the same API if
    their protocol needs a dedicated adapter
  - changing installer or K8s test subprocess helpers that run outside runtime
    code
- Dependencies:
  - env policy epic
- Risks:
  - moving a blocking helper to `CommandRunner` can alter sync/async call
    timing
  - helper processes with bidirectional protocols may need adapter-specific
    lifecycle code
- Proof level required: `tested`
- Current truth / evidence already available:
  - `CommandRunner` already has sidecar stdout/stderr/result/pid files,
    background monitor threads, timeout, cancel markers, and process-group
    termination
- Missing proof still required:
  - audited launchers have a documented classification
  - migrated paths have regression tests for timeout/cancel/log behavior

#### Spikes

##### Spike: Subprocess launcher audit and classification

- Unknown:
  - which runtime launchers can safely move to `CommandRunner` in the first
    implementation slice without destabilizing unrelated lifecycle code.
- Question to answer:
  - for each subprocess call under `server/hive/`, is it governed command
    execution, a long-lived protocol helper, a container/runtime bootstrap, or
    external validation/test infrastructure?
- Timebox:
  - one focused source-inspection pass.
- Output expected:
  - a markdown table added to the implementation PR or this issue draft naming
    path, current launcher, classification, and migration decision.
- Follow-up decision:
  - migrate governed command paths first; keep protocol helpers behind explicit
    adapter exceptions.
- Exit criteria:
  - no runtime subprocess path remains unclassified.

#### Enablers

##### Enabler: CommandRunner foreground and background compatibility contract

- Purpose:
  - let callers choose synchronous wait, background session, or fire-and-poll
    behavior without leaving the shared lifecycle runner.
- Why needed:
  - Keeper tools, sandbox commands, and skills need different wait behavior but
    the same env, timeout, cancel, and logging rules.
- Done when:
  - `CommandRunner.run_foreground()` returns bounded snapshots and does not
    block the event loop unexpectedly
  - background `start/get_logs/cancel/wait_for_task` behavior is documented and
    tested
  - process-group termination covers child/grandchild subprocesses
- Likely files/surfaces:
  - `server/hive/runtime/command_runner.py`
  - `server/tests/test_runtime/test_command_runner.py`
  - `server/tests/test_skills/test_skill_subprocess_lifecycle.py`
  - `server/tests/test_container/test_sandbox_command_api.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

### Epic: Governed Process-Session Surface

- Type:
  - story + enabler
- Current status: `open`
- Why it exists:
  - sandbox-local commands already have stable ids and logs, but agents and PMs
    need a consistent process-session contract for inspect/cancel/log paging
    without gaining raw shell access.
- In scope:
  - define a `ProcessSession` / `CommandSession` contract backed by sandbox
    command ids
  - expose list/poll/log/cancel for governed sandbox commands and dev tasks
  - keep session visibility scoped by project, agent, and task ownership
  - optionally add a Keeper-only tool for process follow-up if existing dev-task
    tools cannot cover the workflow
- Out of scope:
  - exposing unrestricted host process ids
  - giving Scouts a generic process manager unless a concrete installed skill
    use case requires it
  - PTY or interactive stdin support in the first slice
- Dependencies:
  - shared-contract update if dashboard/API response shapes change
- Risks:
  - a process tool can become an implicit shell if it includes arbitrary create
    semantics; first slice should manage existing governed command sessions
    only
  - log APIs must not leak secret env values from stdout/stderr
- Proof level required: `tested`
- Current truth / evidence already available:
  - `SandboxLocalCommandService` already has create/get/cancel/logs
  - sandbox API already exposes command routes
- Missing proof still required:
  - process-session list/poll/log/cancel is scoped and cannot manage unrelated
    project commands
  - PM/operator route shows status without raw unrestricted command creation

#### Stories

##### Story: Maintainer can inspect governed subprocess sessions

- As a maintainer:
  - I want:
    - one typed runtime surface to inspect subprocess command ids, status, log
      summaries, timeout state, and cancellation state
  - So that:
    - debugging skills and sandbox tasks does not require tailing local files or
      reading ad hoc logs.
- Acceptance criteria:
  - command/session status includes run id, pid when known, command argv,
    sanitized cwd, state, exit code, duration, timeout/interrupted flags, and
    bounded stdout/stderr previews
  - full logs are available through explicit log/artifact retrieval, not
    unbounded tool-result injection
  - cancellation writes the existing cancel marker and terminates the process
    group
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: PM can review sandbox task progress without shell access

- As a PM:
  - I want:
    - sandbox/dev-task progress, logs, and cancellation state shown through
      governed project APIs
  - So that:
    - I can decide whether to approve, reject, or retry work without direct
      server filesystem access.
- Acceptance criteria:
  - project-scoped APIs expose only commands for the current project/task
  - PM-visible output is bounded and scrubbed
  - approving/rejecting sandbox patches still uses the existing governed review
    flow
- Proof level required:
  - `tested`
- Status:
  - `open`

### Epic: Output Artifact Normalization And Prompt Safety

- Type:
  - bug + enabler
- Current status: `open`
- Why it exists:
  - OpenHive has `tool_artifacts`, but subprocess output handling should apply
    one consistent rule before tool results re-enter the agent context.
- In scope:
  - add a shared subprocess output summary helper
  - persist oversized stdout/stderr or skill results as `tool_artifacts`
  - return head/tail summaries plus artifact ids in tool envelopes
  - add log pagination for large command outputs
  - ensure binary or invalid UTF-8 output is sanitized consistently
- Out of scope:
  - changing every non-subprocess tool's output semantics in the same slice
  - hiding useful small skill outputs
- Dependencies:
  - current `ToolExecutionEnvelope` and `classify_tool_artifact`
  - DB migration `0023_tool_artifacts`
- Risks:
  - over-aggressive truncation can make agent follow-up worse
  - storing logs as artifacts must preserve scope/project ownership
- Proof level required: `tested`
- Current truth / evidence already available:
  - tool envelopes already compute raw size and artifact class
  - release acceptance plan expects `tool_artifacts` for large skill output
- Missing proof still required:
  - one high-volume skill output and one sandbox command log are persisted
    outside prompt context with usable summaries

#### Bugs

##### Bug: Large subprocess output lacks one enforced normalization seam

- Expected:
  - full output is persisted outside the prompt and the agent receives a useful
    bounded summary with retrieval metadata.
- Actual:
  - subprocess snapshots and tool results can carry raw stdout/stderr strings
    unless each caller trims separately.
- Repro / trigger:
  - run a skill or sandbox command that emits >100k chars.
- Likely root cause:
  - output normalization is split between command snapshots, tool envelopes, and
    artifact classification rather than one subprocess-aware policy.
- Fix direction:
  - add a reusable normalizer invoked by skill tools, sandbox command tools, and
    tool envelope construction.
- Regression test needed:
  - high-volume stdout/stderr tests that assert artifact persistence and bounded
    prompt result.
- Proof level required:
  - `tested`
- Status:
  - `open`

### Epic: Progress Observability And Release Proof

- Type:
  - enabler
- Current status: `open`
- Why it exists:
  - subprocess hardening only matters if tests and operators can see the
    lifecycle state and prove the trust boundary.
- In scope:
  - enrich `ToolProgressEvent` and runtime events with subprocess metadata
  - add event payloads for start, stdout/stderr size updates, timeout, cancel,
    completion, artifact creation, and env-policy mode
  - update release validation docs to distinguish source/tested/live proof
  - extend trust-boundary verification to scan command logs/artifacts produced
    by the new paths
- Out of scope:
  - real K8s smoke proof in source-only PRs
  - adding a new tracing backend
- Dependencies:
  - output normalization epic
  - process-session epic
- Risks:
  - progress events can leak argv/env if not sanitized
  - claiming live proof from deterministic tests would violate repo proof
    semantics
- Proof level required: `tested`; K8s and live operator proof are
  `blocked_by_environment` until saved evidence exists.
- Current truth / evidence already available:
  - `ToolProgressEvent` exists in the tool registry
  - skill subprocess events already include run id, pid, command, cwd, and
    timeout seconds
- Missing proof still required:
  - progress events consistently correlate tool use id, subprocess run id, and
    artifact id
  - docs state exactly which proof level each validation command provides

## 5. Stories / Enablers / Bugs / Spikes

### Story: Keeper can follow up on sandbox command sessions

- As a Keeper runtime maintainer:
  - I want:
    - Keeper to poll, inspect logs, and cancel sandbox command sessions through
      governed APIs
  - So that:
    - long-running dev-task work has an auditable lifecycle instead of a
      fire-and-forget subprocess.
- Acceptance criteria:
  - Keeper can obtain a command/session id from sandbox task creation
  - follow-up polling returns current state and bounded log previews
  - cancellation is scoped to the same project/task and emits an event
  - no arbitrary shell command creation is added to Keeper
- Proof level required:
  - `tested`
- Status:
  - `open`

### Enabler: Subprocess result envelope

- Purpose:
  - standardize what tool/runtime callers get back from command execution.
- Why needed:
  - current snapshots are useful but not enough for prompt-safe summaries,
    artifact metadata, env-policy proof, and UI/API reuse.
- Done when:
  - a typed result includes state, exit code, duration, output sizes, previews,
    artifact refs, env policy id, and sanitized command metadata
  - skill and sandbox command paths consume it consistently
- Likely files/surfaces:
  - `server/hive/runtime/command_runner.py`
  - new `server/hive/runtime/command_output.py`
  - `server/hive/agent/tools/registry.py`
  - `server/hive/skills/pipeline.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

### Bug: Blocking subprocess calls remain in agent/tool-adjacent paths

- Expected:
  - runtime tool paths use async-compatible subprocess execution or background
    handles.
- Actual:
  - some helper paths under `server/hive/agent/tools/keeper_tools.py`,
    `server/hive/runtime_workspace.py`, and sandbox/container helpers still use
    direct `subprocess.run`.
- Repro / trigger:
  - source inspection and targeted tests around long-running helper commands.
- Likely root cause:
  - these helpers predate `CommandRunner` or are narrow utilities that were not
    pulled into the shared runtime.
- Fix direction:
  - migrate governed paths to `CommandRunner` or explicitly classify them as
    bootstrap/protocol exceptions with bounded timeout and env scrubbing.
- Regression test needed:
  - timeout and no-event-loop-blocking tests for any migrated path.
- Proof level required:
  - `tested`
- Status:
  - `open`

### Spike: Define first-slice migration boundary

- Unknown:
  - how much consolidation should land before becoming too broad for one PR.
- Question to answer:
  - which three to five subprocess paths provide the highest security and
    observability payoff if migrated first?
- Timebox:
  - one PR-planning pass.
- Output expected:
  - ordered migration list with file paths and deferred exceptions.
- Follow-up decision:
  - split implementation PRs by disjoint write scopes:
    - env policy and skill pipeline
    - command session API/tool
    - output artifacts and progress
- Exit criteria:
  - Codex can start implementation without redoing the full architectural
    analysis.

## 6. Validation Plan

### Unit / Contract

- Verify:
  - skill subprocesses do not inherit blocked env vars
  - explicit env allowlists pass only named keys
  - `CommandRunner` timeout, cancel, process-group kill, and result files work
  - output normalizer returns bounded summaries and artifact refs
  - process-session schemas remain typed and scoped
- Minimum pass condition:
  - targeted pytest files pass under `server/.venv/bin/python -m pytest`
- Required for done:
  - yes

### Integration

- Verify:
  - real skill execution still succeeds with minimal env
  - sandbox command create/poll/log/cancel works with the new result envelope
  - large skill and sandbox command outputs persist outside prompt context
  - Keeper dev-task flow can poll subprocess status without raw shell access
- Minimum pass condition:
  - existing sandbox command API tests plus new subprocess/session tests pass
- Required for done:
  - yes

### E2E / Operator Workflow

- Verify:
  - Scenario 2 skill subprocess path still works
  - Scenario 4 sandbox dev-task path still works
  - PM review APIs remain scoped and prompt-safe
- Minimum pass condition:
  - deterministic acceptance tests pass; live dashboard flow remains optional
    unless the implementation changes PM-visible UI
- Required for done:
  - yes for deterministic acceptance, no for live browser proof unless UI
    changed

### Smoke / Deployment / Live Proof

- Verify:
  - local `make run-sandbox` command status/log/cancel path works
  - K8s sandbox executes one real governed command and exposes bounded logs
  - trust-boundary scanner finds no leaked fake/real secrets in produced logs or
    artifacts
- Minimum pass condition:
  - source/tested PRs must document that live/K8s proof is
    `blocked_by_environment` unless executed with saved evidence
- Required for done:
  - required for release hardening, not required for initial source-tested PR
- Environment-gated items:
  - K8s real sandbox task smoke
  - live user-flow acceptance with running backend/dashboard/sandbox
  - real provider-backed sandbox `codex_cli` env-auth proof

## 7. Definition Of Done

- Source done means:
  - specs, code, and docs align on subprocess env policy, output handling, and
    process-session semantics
  - no new unrestricted shell tool or business-specific runtime leak is added
- Tested done means:
  - targeted backend tests cover env scrubbing, skill subprocess execution,
    command lifecycle, output artifacts, scoped session operations, and
    regression paths
  - `server/.venv/bin/python -m pytest` target slices pass
  - `uv run ruff check hive/ tests/` passes for touched backend files
- Live proven means:
  - saved evidence shows local or K8s sandbox command execution, bounded logs,
    cancellation, and trust-boundary scan results in the requested environment
- Still blocked if:
  - only source inspection exists for secret-boundary behavior
  - tests prove deterministic env scrubbing but no live sandbox/K8s operator
    proof was run
  - direct-env `codex_cli` paths are overclaimed as relay-backed

## 8. Recommended Delivery Order

1. Add subprocess launcher audit and central env-policy helper.
2. Harden `SkillPipeline` env inheritance and add regression tests.
3. Add output-summary/artifact normalization for skill and sandbox command
   results.
4. Add process-session contract/API/tool follow-up for governed sandbox
   command ids.
5. Enrich progress/events and update docs/proof plans.
6. Migrate the first audited set of scattered governed subprocess callers to
   `CommandRunner`.

Parallel-safe items:

- env-policy tests and output-normalizer tests can be drafted in parallel if
  they write disjoint helper modules
- docs/proof-plan updates can proceed after APIs are named

Must stay serial:

- process-session shared contract changes before dashboard/API consumers
- env-policy behavior before broad subprocess migration
- artifact normalizer before prompt-result changes in tool registry

Do not start until:

- launcher audit identifies which subprocess paths are in scope for the current
  PR

Protocol / backlog updates required after each completed phase:

- update this issue draft or successor implementation checklist with status and
  proof level
- update `.artifacts/codex-verification-log.md` if a Codex run performs live or
  environment-gated proof

## 9. Ticketization

- Initiative: Runtime subprocess hardening
  - Epic: Secret-safe subprocess environments
    - Bug: Skill subprocesses inherit parent env by default
    - Enabler: Central subprocess env policy
    - Task: Add env leak regression tests for skills and sandbox commands
  - Epic: CommandRunner consolidation and lifecycle hardening
    - Spike: Subprocess launcher audit and classification
    - Enabler: CommandRunner foreground/background compatibility contract
    - Task: Migrate first governed helper subprocess path
  - Epic: Governed process-session surface
    - Story: Maintainer can inspect governed subprocess sessions
    - Story: PM can review sandbox task progress without shell access
    - Task: Add scoped command-session API and tests
  - Epic: Output artifact normalization and prompt safety
    - Bug: Large subprocess output lacks one enforced normalization seam
    - Enabler: Subprocess result envelope
    - Task: Persist high-volume skill and sandbox command output as artifacts
  - Epic: Progress observability and release proof
    - Enabler: Correlate tool use id, subprocess run id, and artifact ids
    - Task: Extend trust-boundary validation to command logs/artifacts

## 10. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - This work strengthens subprocess env and output boundaries. It does not by
    itself turn the default in-process `LocalAgentPool` topology into a
    process-isolated runtime.
- Secret handling:
  - Tests should use fake sentinel secrets and assert absence from env, stdout,
    stderr, event payloads, artifacts, and logs.
  - Explicit sandbox `codex_cli` env-auth allowlists must remain documented as
    direct-env paths, not relay-backed proof.
- Workspace / filesystem boundaries:
  - `CommandRunner` sidecar files must stay under configured runtime/sandbox
    roots and must not create committed runtime state.
  - project-scoped process-session APIs must not expose commands from other
    projects or agents.
- Provider or network assumptions:
  - deterministic env tests do not prove direct vendor egress is impossible.
    Network egress proof remains a separate trust-boundary validation lane.
- Places people may overclaim completion:
  - saying "all subprocesses are hardened" before the launcher audit is
    complete
  - saying "gateway-only secrets are live proven" after only source/unit tests
  - treating direct-env `codex_cli` as equivalent to relay-helper mode
- Docs that must change if behavior changes:
  - `docs/runtime-contracts.md`
  - `docs/container-runtime-contracts.md`
  - `docs/sandbox-validation-plan.md`
  - `docs/release-acceptance-test-plan.md`
  - `docs/DEVELOPMENT.md`
