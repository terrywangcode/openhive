# Keeper-Invoked Sandbox PPTX Generation

This document turns the remaining gap into a repo-aligned implementation lane:

- make Keeper able to generate PPTX artifacts by invoking the governed sandbox
  dev-task path
- keep the actual file-writing boundary in sandbox execution, not in a stateless
  skill subprocess
- add a truthful live benchmark only after that agent-invoked path exists

Use it together with:

- `docs/EXTENSIONS.md`
- `docs/curated-starter-extensions-spec.md`
- `docs/release-acceptance-test-plan.md`
- `docs/issue-drafts/pptx-generation-path-decision.md`
- `docs/issue-drafts/keeper-sandbox-pptx-benchmark-contract.md`
- `docs/issue-drafts/benchmark-surface-gap-closure.md`
- `docs/dogfooding-test-scenario.md`

## Why This Gap Still Exists

The repo now proves one narrow PPTX-generation claim truthfully:

- sandbox-backed artifact workflows can generate deterministic `.pptx` files

That does not yet prove the more product-facing claim operators will expect:

- Keeper can recognize a presentation request, choose the governed sandbox path,
  create the task, and return a reviewable PPTX artifact as part of its normal
  workflow

The missing part is agent-side orchestration, not binary generation itself.

Current boundaries:

- Keeper already has sandbox-task tools such as `start_dev_task`,
  `get_dev_task_status`, and `apply_dev_task_patch`
- Scout does not yet expose the same sandbox-task tool surface
- built-in installed skills are still stateless subprocesses with JSON
  stdin/stdout and are a poor boundary for writing binary artifacts directly

## Core Decision

Do not fix this gap by turning PPTX generation into a direct skill subprocess.

Instead:

- keep PPTX file generation inside governed sandbox execution
- use the extension system to package discovery, workflow defaults, recipe
  metadata, and operator-facing activation
- make Keeper invoke the existing sandbox dev-task lane intentionally

This keeps the implementation aligned with `docs/EXTENSIONS.md`:

- plugins add capabilities
- skill packs consume capabilities
- governed workspace tasks remain the correct boundary for open-ended artifact
  generation

## Non-Goals

- claiming Scout can already do this through the same path
- adding a first-class in-process `generate_pptx` tool to Keeper in the first
  slice
- adding a stateless skill that writes `.pptx` files directly from the skill
  subprocess
- using an upstream skill repo as proof that OpenHive already ships this
  capability

## Recommended Product Shape

Initial product claim:

- Keeper can generate PPTX artifacts by invoking a governed sandbox-backed
  presentation workflow

Initial non-claims:

- Scout cannot yet do the same unless Scout gains sandbox-task tools later
- Keeper does not yet have an in-process PPTX-generation tool
- the extension is not a direct binary-writing skill pack

Recommended packaging:

- one built-in presentation bundle or blueprint for Keeper-facing activation
- one governed sandbox recipe or execution profile for deterministic deck tasks
- one capability-discovery recommendation path so Keeper can suggest the bundle
  before activation and use the recipe after activation

## Why A Plain Built-In PPTX Skill Is Not Enough

An upstream PPTX skill such as the Anthropic example can still be useful as
implementation inspiration for slide structure, template inputs, or helper
scripts.

It is not sufficient as the OpenHive product fix by itself because:

- it would encourage file writing inside the current stateless skill boundary
- it would not prove Keeper actually invoked the sandbox path
- it would blur the repo's distinction between installed skill execution and
  governed workspace execution
- it would make the later benchmark too easy to overclaim as "Keeper can
  generate PPTX" when the real proof would only be "a skill subprocess wrote a
  file"

A built-in extension is still a good idea, but it should wrap and steer the
sandbox workflow, not replace it.

## Issue-Ready Slices

## OH-KPPTX-01 - Add a built-in Keeper presentation starter bundle

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:extensions`
  - `area:artifacts`
  - `type:feature`
  - `P1`

Summary:

Add a built-in extension entry that represents sandbox-backed presentation
authoring for Keeper.

Problem:

- the current extension model can expose installable starter capabilities, but
  there is no built-in presentation authoring starter that points Keeper toward
  the governed sandbox path

Scope:

- add a built-in extension or bundle manifest for presentation authoring
- keep the metadata explicit that this starter is sandbox-backed
- associate the starter with Keeper, not Scout, in the first slice
- include enough metadata to reference the intended sandbox recipe or execution
  profile

Acceptance criteria:

- the built-in extension catalog exposes one presentation-authoring starter
- the metadata states that it is sandbox-backed and Keeper-oriented
- assignment does not pretend to materialize a direct PPTX-writing installed
  skill
- docs keep the boundary explicit: agent invokes sandbox, sandbox writes files

Depends on:

- none

Blocks:

- OH-KPPTX-02
- OH-KPPTX-03

## OH-KPPTX-02 - Add a deterministic sandbox recipe for deck generation

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:sandbox`
  - `area:artifacts`
  - `type:feature`
  - `P0`

Summary:

Create the narrowest governed sandbox recipe and validation contract for deck
creation.

Problem:

- Keeper can already start dev tasks, but there is no first-class presentation
  recipe that makes the workflow easy to discover, constrain, and benchmark

Scope:

- add one presentation-authoring recipe or execution profile for sandbox tasks
- define deterministic input shape, target paths, and validator expectations
- reuse sandbox workspace generation and artifact collection patterns already in
  the repo
- preserve reviewable output for untracked binary files such as `.pptx`

Acceptance criteria:

- the recipe can generate a deterministic `.pptx` from structured inputs
- validator expectations cover visible slide text and required output paths
- task previews and audit data make the presentation workflow understandable
- targeted tests cover recipe metadata and artifact validation behavior

Depends on:

- OH-KPPTX-01

Blocks:

- OH-KPPTX-03
- OH-KPPTX-04

## OH-KPPTX-03 - Teach Keeper to choose the sandbox presentation path

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:agent-runtime`
  - `area:extensions`
  - `type:feature`
  - `P0`

Summary:

Make Keeper discover and invoke the presentation sandbox workflow as part of its
normal tool-use behavior.

Problem:

- even with a recipe present, the runtime still needs a model-facing path that
  nudges Keeper toward `start_dev_task` instead of answering from memory or
  trying to misuse installed skills

Scope:

- extend capability discovery or equivalent model-facing guidance so Keeper can
  recommend the presentation starter when it is absent
- after activation, make Keeper prefer the sandbox recipe for deck-generation
  requests
- keep the first slice on the existing `start_dev_task`,
  `get_dev_task_status`, and `apply_dev_task_patch` tools rather than adding a
  brand-new top-level PPTX tool
- add acceptance coverage for a real Keeper request that results in a sandbox
  task

Acceptance criteria:

- before activation, Keeper can surface the presentation starter as the missing
  capability
- after activation, Keeper chooses the sandbox dev-task lane for a presentation
  request
- traces show real Keeper tool usage through the existing sandbox-task tools
- tests cover both recommend-before-activation and invoke-after-activation

Depends on:

- OH-KPPTX-02

Blocks:

- OH-KPPTX-04

## OH-KPPTX-04 - Add a truthful Keeper PPTX live benchmark

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:evals`
  - `area:artifacts`
  - `area:agent-runtime`
  - `type:feature`
  - `P1`

Summary:

Benchmark the new claim only after Keeper truly invokes the sandbox-backed
presentation workflow.

Problem:

- the current benchmark only proves sandbox PPTX generation in isolation, not
  Keeper choosing that path autonomously

Scope:

- add one deterministic Keeper benchmark case requesting a small presentation
- require real Keeper tool use through the sandbox-task lane
- judge both the tool trace and the resulting deck contents
- keep exact proof paths under `.artifacts/`

Acceptance criteria:

- the benchmark fails if Keeper answers without starting a sandbox task
- the benchmark fails if the sandbox task does not produce the expected `.pptx`
- the benchmark passes only when Keeper uses the real runtime path and the deck
  validates deterministically
- docs state clearly that the proven surface is Keeper-invoked sandbox
  generation, not a direct in-process PPTX tool
- current repo-local benchmark contract:
  - `docs/issue-drafts/keeper-sandbox-pptx-benchmark-contract.md`

Depends on:

- OH-KPPTX-03

Blocks:

- none

## Recommended Order

1. OH-KPPTX-01
2. OH-KPPTX-02
3. OH-KPPTX-03
4. OH-KPPTX-04

## Validation Outline

Minimum validation for the runtime slices:

- targeted backend pytest for extension activation and discovery behavior
- targeted backend pytest for sandbox recipe metadata and artifact validation
- one acceptance test showing Keeper starts a dev task for a deck request

Required live proof before the benchmark claim changes:

- one saved live benchmark artifact showing Keeper -> sandbox-task tool use ->
  `.pptx` artifact -> deterministic validator pass

## Explicit Future Follow-Ups

Possible later work, but not required for the first truthful fix:

- add Scout-facing sandbox-task tools and then evaluate Scout parity
- add a higher-level first-class presentation task tool if the generic
  `start_dev_task` contract proves too awkward for repeated use
- add richer deck templates, charts, or multi-slide layouts after the narrow
  deterministic flow is stable
