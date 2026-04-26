# Benchmark Surface Gap Closure Implementation Draft

This draft turns the benchmark-surface gap-closure spec into an implementation
sequence maintainers can execute without drifting from current product truth.

Use it together with:

- `docs/issue-drafts/benchmark-surface-gap-closure.md`
- `docs/issue-drafts/builtin-local-research-skills.md`
- `docs/issue-drafts/browser-execution-model-spike.md`
- `docs/issue-drafts/live-search-contract-spike.md`
- `docs/issue-drafts/pptx-generation-path-decision.md`
- `evals/samples/README.md`

## Current Truth To Preserve

- Already shipped and live-proven:
  - expanded Scout multi-step tool-use benchmark coverage
  - expanded Keeper multi-step tool-use benchmark coverage
  - artifact-workflow benchmark coverage for deterministic file-producing
    sandbox tasks, now including a PPTX-generation case live-proven under:
    - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair`
  - builtin local HTML inspection, local workspace search, and local PPTX
    reading through real Scout and Keeper skill paths
  - a governed first-class local browser tool path for deterministic Keeper
    browser automation
  - a governed first-class `search_live` path for Scout, with both
    deterministic fixture proof and provider-backed Tavily proof
- Still intentionally not shipped:
  - unrestricted remote browser automation beyond the governed local browser
    MVP
  - Scout or Keeper end-to-end PPTX generation
- Core rule:
  - benchmarks must keep trailing product truth, not leading it

## Delivery Strategy

Implement the missing benchmark ideas in product order:

1. runtime stability first
2. browser surface second
3. live search surface third
4. PPTX generation path fourth
5. benchmark-pack expansion after each surface is real

This order prevents the team from spending time on benchmark authoring that
would otherwise depend on fake or partial runtime behavior.

## Phase 0 - Runtime Stability Hardening

Goal:

- make repeated live benchmark execution a durable baseline rather than a
  best-effort local practice

Why first:

- browser, search, and PPTX work will add more stateful runtime pressure
- a flaky lifecycle baseline would hide the real quality of later features

Likely implementation areas:

- `server/hive/agent/`
- `scripts/evals/run_live_benchmark.py`
- `scripts/evals/runners/live_local_chat.py`
- `scripts/evals/runners/live_keeper_session.py`
- `server/tests/test_runtime/test_eval_harness.py`

Implementation notes:

- instrument session and agent cleanup around live benchmark completion
- assert post-run idle health where feasible
- keep state normalization explicit instead of relaxing judges
- preserve the existing auto-materialization behavior for sandbox benchmark
  workspaces

Proof gate:

- repeated GAIA, Keeper, and artifact-workflow runs pass without treating
  backend restarts as the normal execution path

## Phase 1 - Browser Execution Model Spike

Goal:

- decide how OpenHive should expose a truthful browser capability

Preferred direction:

- a governed tool or runtime backend, not a drop-in skill subprocess

Why:

- browser sessions are stateful
- navigation, page interaction, downloads, and session cleanup need stronger
  lifecycle rules than read-only builtin local skills
- audit, credential, and network policy need first-class treatment

Questions to settle:

- should browser execution be local to the runtime, sandbox-backed, or hosted
  behind a service boundary
- which agent roles can access it initially
- what typed actions are allowed in the first slice:
  - navigate
  - inspect DOM
  - click
  - fill
  - wait
  - screenshot or structured extract
- how session lifetime and teardown are represented

Potential reference input:

- upstream browser-oriented skill patterns from `openai/skills/.curated`
- upstream automation patterns from `anthropics/skills`

Required adaptation:

- do not copy upstream skill contracts directly
- convert useful ideas into OpenHive-native governance, audit, and tool-schema
  rules

Deliverable:

- a short architecture record naming the chosen execution boundary and the MVP
  contract
- current repo-local decision note:
  - `docs/issue-drafts/browser-execution-model-spike.md`

## Phase 2 - Browser MVP Implementation

Goal:

- add the smallest real browser surface OpenHive can benchmark honestly

Recommended MVP scope:

- local deterministic navigation against seeded benchmark pages first
- typed structured extraction and bounded interaction
- explicit session cleanup and audit records

Likely implementation areas:

- `server/hive/agent/tools/registry.py`
- `server/hive/agent/config.py`
- new or extended browser-support code under `server/hive/`
- benchmark runner and judge updates only after the surface works

Non-goals for the MVP:

- unrestricted internet automation
- browser benchmark prompts that depend on live external sites
- broad file-download support unless the runtime boundary already handles it

Proof gate:

- deterministic tests pass
- one local browser benchmark slice runs green through the real runtime

## Phase 3 - Search Contract Spike

Goal:

- decide the first truthful live-search path

Preferred direction:

- a first-class tool with typed provenance, not an unguided skill subprocess

Why:

- source attribution must be reliable
- error semantics need to distinguish provider failure, quota failure, and no
  result
- benchmarking requires a stable contract even when live freshness is variable

Questions to settle:

- provider-backed vs internal-search-backed vs adapter-backed design
- canonical response fields:
  - title
  - url or canonical identifier
  - snippet
  - rank
  - retrieval timestamp or provenance token
- deterministic test mode strategy
- network-policy handling for local and CI environments

Deliverable:

- a typed search contract and backend decision record
- current repo-local decision note:
  - `docs/issue-drafts/live-search-contract-spike.md`

## Phase 4 - Search MVP Implementation

Goal:

- ship a real search surface and benchmark it without weakening evaluation

Recommended MVP scope:

- one supported backend
- deterministic contract tests using fixtures or a local fake backend that
  preserves result semantics
- explicit live-proof benchmark cases only where environment support exists

Likely implementation areas:

- `server/hive/agent/tools/`
- provider adapter code under `server/hive/`
- `scripts/evals/judges/tool_contract.py`
- benchmark sample sources and README docs

Proof gate:

- source attribution is present and typed
- model-memory-only answers fail the benchmark contract
- live proof is either saved or explicitly marked `blocked_by_environment`

## Phase 5 - PPTX Generation Path Decision

Goal:

- choose where generated presentation artifacts belong in OpenHive

Preferred direction:

- sandbox-backed artifact workflows first

Why:

- PPTX generation is fundamentally a file-producing workflow
- the current artifact benchmark slice already measures deterministic workspace
  outputs
- this avoids forcing binary file writing into the current skill subprocess
  contract

Questions to settle:

- is sandbox-backed generation sufficient for the first supported product claim
- do Scout or Keeper need a later first-class wrapper around that capability
- what validator proves slide content deterministically:
  - extract slide text
  - inspect archive XML
  - compare normalized manifest metadata

Reference input:

- repo-local PPT skills and PPTX generator workflows
- upstream PPTX examples only as implementation inspiration, not product truth

Deliverable:

- a decision record for sandbox-first PPTX generation and validation, or an
  explicit defer decision with blockers
- current repo-local decision note:
  - `docs/issue-drafts/pptx-generation-path-decision.md`

## Phase 6 - PPTX Generation Implementation

Goal:

- add one real presentation-generation benchmark slice through the approved
  runtime path

Recommended MVP scope:

- sandbox-backed workspace task that generates a small deterministic deck
- deterministic validation by extracted slide text or normalized archive
  contents
- updated benchmark docs that state the scope precisely

Non-goals:

- claiming Scout or Keeper now have first-class PPTX generation if the runtime
  path is still sandbox-only
- browser-to-PPT pipelines unless each runtime surface is separately supported

Proof gate:

- at least one artifact-workflow benchmark passes green with saved evidence
- latest live proof:
  - `.artifacts/evals/terminal-bench-terminal-bench-artifact-workflows/20260424T065303.428843+0000-terminal-bench-terminal-bench-artifact-workflows-bgap07-artifact-pack-isolated-pair`

## Phase 7 - Benchmark Expansion And Reporting

Goal:

- expand benchmark packs only after the underlying runtime surfaces are proven

Implementation notes:

- keep prompts explicit about tool usage and stale-memory avoidance
- extend reset logic before relaxing judges
- update `evals/samples/README.md` and related docs to separate:
  - local HTML vs browser automation
  - local search vs live search
  - PPTX reading vs PPTX generation

Proof gate:

- each new slice names the exact runtime path it measures
- benchmark reports and docs do not overclaim surface coverage

## Proposed File And Boundary Map

- Runtime and tools:
  - `server/hive/agent/config.py`
  - `server/hive/agent/tools/registry.py`
  - `server/hive/agent/tools/`
  - supporting runtime code under `server/hive/`
- Skills:
  - extend only when a capability truly fits the stateless skill contract
  - do not force browser or binary artifact generation into skills just because
    upstream examples exist
- Evals:
  - `scripts/evals/run_live_benchmark.py`
  - `scripts/evals/runners/`
  - `scripts/evals/judges/`
  - `evals/samples/benchmark-sources/`
  - `evals/samples/workspace-seeds/`
- Docs:
  - `evals/samples/README.md`
  - `docs/issue-drafts/`
  - release or public-surface docs if product claims change

## Validation Matrix

- Runtime stability:
  - targeted pytest
  - repeated live benchmark proof
- Browser:
  - contract tests
  - deterministic local browser benchmark run
- Search:
  - typed contract tests
  - deterministic provider-shape tests
  - live proof only when environment support exists
- PPTX generation:
  - deterministic artifact validator tests
  - at least one real sandbox-backed benchmark run
  - preserve reviewability for untracked binary outputs by overlaying declared
    target paths from the final sandbox workspace onto the fresh validation copy

## Main Drift Risks To Guard Against

- using Codex-native browsing or search capability as a substitute for OpenHive
  runtime capability
- copying upstream skill repos without adapting them to OpenHive governance
- writing fuzzy judges instead of fixing stale-state reset
- treating local deterministic fixtures as proof of unrestricted external
  browsing or search
- claiming Scout or Keeper PPTX generation before the runtime surface exists

## Recommended First Ticket Bundle

1. repeated-run runtime cleanup hardening
2. browser execution model spike
3. search contract spike
4. PPTX generation path decision

These four items reduce ambiguity without committing the repo to a misleading
benchmark expansion plan.
