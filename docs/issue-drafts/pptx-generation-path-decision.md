# PPTX Generation Path Decision

This decision note closes `OH-BGAP-06`.

It answers one question:

- where should the first truthful PPTX-generation capability live in OpenHive

## Current Truth

- OpenHive already ships read-only PPTX extraction through the builtin
  `document-reader-pptx` skill.
- That extraction is implemented in
  `server/skills/_shared/document_readers.py`.
- OpenHive already ships sandbox-backed artifact workflows that can create and
  validate deterministic workspace files through the Terminal-Bench path.
- The current artifact judge in `scripts/evals/judges/workspace_artifact.py`
  validates patched workspace contents after sandbox execution.
- Scout and Keeper do not currently expose a first-class PPTX-generation tool.

Files inspected for this decision:

- `server/skills/handlers/document-reader-pptx/SKILL.md`
- `server/skills/_shared/document_readers.py`
- `scripts/evals/judges/workspace_artifact.py`
- `scripts/evals/materialize_document_skill_fixtures.py`
- `evals/samples/workspace-seeds/`

## Why PPTX Reading Does Not Close The Gap

The existing PPTX reader proves:

- OpenHive can read visible slide text from a local `.pptx`

It does not prove:

- OpenHive can create a new `.pptx`
- OpenHive can write deterministic presentation artifacts through a governed
  runtime path
- OpenHive can validate generated deck contents in benchmark workflows

Calling the read-only skill "presentation generation" would overclaim current
product truth.

## Decision

The first truthful PPTX-generation surface should be sandbox-backed artifact
execution, not a Scout or Keeper tool and not a skill subprocess.

Reasoning:

- PPTX generation is fundamentally a file-producing workflow
- the sandbox path already governs writable workspace behavior
- the artifact-workflow benchmark already knows how to validate deterministic
  workspace outputs
- forcing binary file writes into the current skill contract would violate the
  current read-only builtin-skill pattern

## Chosen Scope

Initial product claim:

- OpenHive can generate PPTX artifacts through sandbox-backed dev-task and
  artifact-workflow execution
- latest live proof:
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair`

Explicit non-claim:

- Scout and Keeper do not yet have a first-class PPTX-generation tool

## Validator Strategy

Use visible slide text extraction as the primary validator.

Recommended validation path:

1. generate a deterministic `.pptx` in the sandbox workspace
2. extract slide text in stable slide order
3. compare that normalized text to exact expectations

The existing helper in `server/skills/_shared/document_readers.py` is the best
starting point because it already:

- reads slide XML in stable order
- ignores unrelated PPTX metadata noise
- validates the user-visible content instead of binary byte-for-byte output

If a second check is needed, add a normalized archive manifest assertion for
required PPTX parts, but keep visible slide text as the main semantic proof.

## Workspace Boundary

- generated `.pptx` files must live inside the sandbox task workspace
- benchmark cases should keep using the existing artifact-workflow review path;
  when target outputs include untracked binary files such as `.pptx`, the judge
  should overlay the declared target paths from the final sandbox workspace onto
  the fresh validation copy after applying the reviewable patch text
- no direct Keeper or Scout filesystem writes are introduced in this slice

## Reachable Next Implementation

`OH-BGAP-07` is genuinely reachable after this decision because the sandbox
artifact lane already exists.

The implementation lane should:

- add one sample workspace seed for a deterministic deck request
- generate the deck with a minimal in-workspace script or a sandbox-available
  library
- extend the artifact judge so it can validate expected PPTX text even when the
  generated deck is an untracked binary deliverable
- keep the benchmark claim scoped to the sandbox artifact path

## Explicitly Deferred

- Scout or Keeper wrappers around PPTX generation
- browser-to-slide automation
- claiming general-purpose slide design support outside the artifact lane

Follow-up issue-shaping doc for the next gap:

- `docs/issue-drafts/keeper-sandbox-pptx-generation.md`

## Exit Decision

- Approve sandbox-backed PPTX generation as the first supported runtime path.
- Treat `OH-BGAP-07` as reachable through the existing artifact-workflow lane;
  it is now live-proven through the saved artifact-workflow run above.
- Keep Scout and Keeper PPTX-generation claims deferred until a separate runtime
  surface exists.
