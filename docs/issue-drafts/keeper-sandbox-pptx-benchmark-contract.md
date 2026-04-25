# Keeper Sandbox PPTX Benchmark Contract

This contract defines the first truthful benchmark lane for the future
Keeper-invoked sandbox PPTX workflow described in:

- `docs/issue-drafts/keeper-sandbox-pptx-generation.md`
- `docs/issue-drafts/pptx-generation-path-decision.md`
- `docs/issue-drafts/benchmark-surface-gap-closure-implementation-draft.md`
- `evals/samples/README.md`

It is an issue-shaping and implementation-alignment document. It does not claim
that the runtime already ships this benchmark lane today.

## Current Truth To Preserve

- OpenHive already live-proves sandbox-backed PPTX generation through the
  artifact-workflow benchmark.
- OpenHive does not yet live-prove Keeper choosing that sandbox PPTX path
  autonomously.
- Keeper has sandbox task tools today:
  - `start_dev_task`
  - `get_dev_task_status`
  - `apply_dev_task_patch`
- Scout does not yet have equivalent sandbox-task coverage.
- OpenHive still does not ship a first-class in-process PPTX-generation tool for
  Keeper or Scout.

The benchmark contract must stay inside that truth boundary.

## Benchmark Goal

Prove one narrow claim and nothing broader:

- Keeper can respond to a deterministic presentation request by starting the
  governed sandbox dev-task workflow and producing a reviewable `.pptx`
  artifact through that workflow.

This is a Keeper-orchestrated sandbox benchmark, not a direct Keeper file-write
benchmark.

## Explicit Non-Claims

Passing this benchmark must not be described as proof of any of the following:

- Keeper has a first-class in-process `generate_pptx` tool
- Scout can generate PPTX through the same path
- OpenHive supports remote browser automation or live web search
- Keeper can always self-approve and apply binary artifacts back into the
  operator workspace
- a stateless installed skill subprocess is sufficient proof of PPTX generation

## Why This Belongs In `keeper-web`

This benchmark should extend the `keeper-web` family rather than the
`terminal-bench` family because the missing claim is agent orchestration:

- `terminal-bench` already proves the sandbox can generate the deck
- the remaining gap is whether Keeper chooses that path through the real web
  session runtime
- the benchmark therefore needs Keeper session traces and the downstream
  sandbox-task evidence for the task it started

## Preconditions

The benchmark should measure execution, not capability discovery noise.

Required benchmark setup assumptions:

- the relevant presentation starter bundle or extension is already activated for
  Keeper in the benchmark project
- the benchmark project state is reset before each live run, just like the
  current Keeper skill-install benchmark state reset
- the workspace seed is deterministic and repo-local
- the prompt forbids answering from memory and requires producing a real deck

Separate acceptance coverage should still verify the recommend-before-activation
path from `OH-KPPTX-03`, but that should not be the main live benchmark case.

For the live benchmark case itself, keep the control flow explicit and bounded:

- the prompt may split task creation and wait-for-review into two turns so the
  benchmark measures one real task start plus one real review wait instead of a
  single overloaded turn
- the judge should still fail closed on runaway tool loops, but it may allow a
  small bounded amount of tool noise from the live provider path so long as the
  benchmark still proves one real reviewable task and exact workspace
  semantics

## Contracted Proof Boundary

The benchmark passes only when all of the following are true:

1. Keeper receives a presentation request through the real `keeper-web` runner.
2. Keeper uses the real sandbox-task tool lane, not only text response.
3. The started dev task reaches a reviewable status with artifact evidence.
4. The sandbox task workspace contains the expected `.pptx`.
5. Deterministic validation proves the visible slide text is correct.

The proof boundary is therefore:

- Keeper request
- Keeper trace with `start_dev_task`
- sandbox task lifecycle evidence
- reviewable task artifacts
- generated `.pptx` in sandbox workspace
- deterministic PPTX validator pass

## First-Version Status Contract

The initial contract should stop at review, not auto-apply.

Required terminal state for the dev task:

- `awaiting_approval`

Why:

- it matches the existing artifact-workflow review boundary
- it keeps governance explicit
- it avoids overclaiming binary apply-back behavior that is still a narrower and
  more fragile path than artifact generation itself

For the first version of this benchmark:

- `apply_dev_task_patch` should not be required
- Keeper self-approval should not be necessary for a passing run

If a later product slice truthfully proves review-and-apply for binary
deliverables, that should be a separate benchmark contract revision.

## Required Case Shape

The sample row should live under the `keeper-web` benchmark source family and
should stay deterministic.

Recommended source-record fields:

- `instance_id`
- `conversation` or `prompt`
- `capabilities`
  - include a new capability tag such as `keeper_sandbox_pptx`
- `tool_contract`
  - require `start_dev_task`
  - require at least one `get_dev_task_status`
- `dev_task_contract`
  - typed task and artifact expectations for the downstream sandbox task

Recommended `tool_contract` shape:

```json
{
  "min_tool_calls": 2,
  "expected_tools": ["start_dev_task", "get_dev_task_status"],
  "required_tool_invocations": {
    "start_dev_task": 1,
    "get_dev_task_status": 1
  },
  "max_tool_invocations": {
    "start_dev_task": 3,
    "get_dev_task_status": 3,
    "discover_capabilities": 1
  }
}
```

Rationale:

- `start_dev_task` must stay bounded so the benchmark still proves one governed
  task lane rather than an unbounded retry loop
- `get_dev_task_status` must stay bounded so the case fails if Keeper spins
  indefinitely instead of waiting to the review boundary
- one `discover_capabilities` call is tolerable in the current live Keeper path
  when the model chooses to confirm the active starter bundle before using it

Recommended `dev_task_contract` shape:

```json
{
  "expected_status": "awaiting_approval",
  "required_target_paths": [
    "scripts/build_launch_deck.py",
    "deliverables/launch-review.pptx"
  ],
  "required_acceptance_criteria": [
    "python3 scripts/validate_launch_deck.py exits 0.",
    "deliverables/launch-review.pptx exists and contains the expected slide text."
  ],
  "required_workspace_files": [
    "scripts/build_launch_deck.py",
    "sources/deck-input.json",
    "deliverables/launch-review.pptx"
  ],
  "json_files": {
    "sources/deck-input.json": {
      "title": "Launch Review",
      "codename": "MAPLE-DELTA",
      "owner": "Tariq",
      "launch_window": "13:45 UTC",
      "status": "green",
      "decision": "Ship the beta"
    }
  },
  "pptx_expectations": {
    "deliverables/launch-review.pptx": [
      "Launch Review",
      "Codename: MAPLE-DELTA",
      "Owner: Tariq",
      "Status: green"
    ]
  }
}
```

The exact field names can change during implementation, but the semantics
should remain stable.

## Runner Contract

`scripts/evals/runners/live_keeper_session.py` is the right starting point, but
it currently captures only session, run, and trace details. That is not enough
for this benchmark.

The runner contract for this lane should add a deterministic `dev_tasks` array
to the output payload for tasks that Keeper started during the benchmark turn.

Each captured dev-task record should include:

- `task_id`
- `created`
- `final`
- `artifacts`
- `artifact_contents`
- `runtime_events`
- `workspace_path` when the API exposes it
- `target_paths`

The runner should fail closed if the trace shows a required tool call but the
linked dev task cannot be recovered reliably.

## Judge Contract

The default `keeper-web.tool-contract` judge is not sufficient on its own
because it validates tool usage but not sandbox artifacts.

The first implementation should add one specialized judge for this lane, or an
equivalent composed judge, with the following pass conditions:

- tool-trace requirements are satisfied
- at least one captured dev task exists
- the chosen dev task status is `awaiting_approval`
- the dev task target paths include the expected `.pptx`
- review artifacts exist for the task
- the final task workspace contains the expected `.pptx`
- extracted visible slide text matches deterministic expectations

The judge must fail if any of the following happen:

- Keeper answers without `start_dev_task`
- Keeper starts a task but never checks task status
- the runner cannot recover the started dev task details
- the task finishes in the wrong status
- no `.pptx` is produced
- the validator script fails
- the visible slide text does not match expectations

The judge should prefer exact artifact semantics over fuzzy text-only grading.
For this lane, once the prompt says reply with only the sentinel answer after
`awaiting_approval`, the final text check should use exact matching rather than
substring matching.

## Artifact Validation Strategy

Reuse the repo's current PPTX validation strategy instead of inventing a new
one:

1. require the generated deck path explicitly
2. run the deterministic validator script inside the seeded workspace when
   possible
3. extract visible slide text in stable order
4. compare normalized text against exact expectations

Primary implementation anchors:

- `scripts/evals/judges/workspace_artifact.py`
- `server/skills/_shared/document_readers.py`
- `evals/samples/benchmark-sources/terminal-bench-artifact-workflows.json`

## Deterministic Sample Design

The first sample should stay narrow and operationally boring.

Recommended shape:

- one seeded workspace mirroring the existing PPTX artifact-workflow fixture
- one broken deck-builder script plus one fixed target deck path
- one prompt that explicitly asks Keeper to create the presentation via the
  project workspace workflow, not by replying with slide text
- one validator script with stable visible-text expectations

The benchmark must not depend on:

- internet access
- browser automation
- external slide APIs
- human aesthetic judgment

## Reporting Contract

Saved run artifacts should include enough evidence for operator review:

- Keeper session output payload
- Keeper trace detail
- recovered dev-task detail payload
- dev-task runtime events
- artifact metadata and downloadable artifact contents
- exact benchmark run directory under `.artifacts/evals/`

If the environment prevents live proof, the work item should be marked
`blocked_by_environment` rather than weakened.

## Acceptance Gate For `OH-KPPTX-04`

Do not mark the ticket live-proven until the repo has all of the following:

- a deterministic Keeper benchmark source row for this lane
- runner support for recovering Keeper-started dev-task evidence
- a judge that validates both tool trace and deck artifact semantics
- targeted tests for runner and judge behavior
- one saved live run artifact proving Keeper -> sandbox task -> PPTX artifact ->
  validator pass

## Next Reachable Dependency Order

This contract does not change the runtime dependency order already described in
`docs/issue-drafts/keeper-sandbox-pptx-generation.md`.

The next reachable implementation slices remain:

1. `OH-KPPTX-01` built-in Keeper presentation starter bundle
2. `OH-KPPTX-02` deterministic sandbox recipe for deck generation
3. `OH-KPPTX-03` Keeper runtime path that chooses the sandbox presentation flow
4. `OH-KPPTX-04` live benchmark implementation against this contract
