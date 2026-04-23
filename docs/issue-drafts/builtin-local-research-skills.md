# Structural Spec: Built-in Local Research Skills

## 1. Summary

- Problem: the live Scout and Keeper benchmark suite already covers memory, query, command execution, and project-local skill use, but it still lacks first-party benchmark-safe coverage for local page inspection, workspace search, and PPTX reading.
- Desired outcome: ship a deterministic built-in skill slice that lets OpenHive benchmark real local HTML, workspace search, and PPTX-reading workflows through current Keeper and Scout tool surfaces.
- Primary users/roles affected: Keeper operators, Scout Local Chat flows, benchmark maintainers.
- Assumptions:
  - OpenHive skill scripts remain stateless subprocesses with JSON stdin/stdout.
  - Benchmarks must stay grounded in current `install_keeper_skill`, `run_keeper_skill`, and `run_skill` surfaces.
  - Inspiration can come from upstream skill repos such as `openai/skills` curated Playwright patterns and `anthropics/skills` PPTX patterns, but OpenHive must adapt them to local, deterministic, governed execution.
- Non-goals:
  - remote browser automation against arbitrary websites
  - live web-search benchmarks that depend on internet freshness
  - skill-side file-writing or slide-generation flows that violate the current stateless skill contract

## 2. Classification

- Goal: close real benchmark gaps for browser-adjacent page inspection, search, and PPT within current OpenHive runtime constraints.
- Initiative: built-in skill expansion for benchmark-safe local research workflows.
- Epic(s):
  - add deterministic built-in local research skills
  - extend benchmark fixtures and sample packs to use those skills
  - document proof boundaries so local-page inspection is not overclaimed as full browser automation
- Existing backlog / issue / protocol references:
  - `docs/curated-starter-extensions-spec.md`
  - `evals/samples/README.md`
  - `scripts/evals/materialize_document_skill_fixtures.py`

## 3. OpenHive Surfaces Affected

- Backend/runtime: `server/skills/`, `server/hive/agent/tools/`, `server/hive/skills/`
- Dashboard: none required for the first benchmark slice
- Shared contracts: none
- Kubernetes/deploy: none
- Docs/protocol: `docs/issue-drafts/`, `evals/samples/README.md`
- Public surfaces: benchmark sample docs only
- External dependencies / environment:
  - none for runtime execution
  - optional design inspiration from:
    - `https://github.com/openai/skills/tree/main/skills/.curated`
    - `https://github.com/anthropics/skills/tree/main/skills`

## 4. Scope Breakdown By Epic

### Epic: Built-in Local Research Skills

- Type: enabler
- Current status: `open`
- Why it exists: benchmark prompts need real built-in capabilities for local page inspection, workspace search, and PPTX reading.
- In scope:
  - built-in HTML reader for local `.html` pages
  - built-in workspace search skill for deterministic local corpus lookup
  - built-in PPTX reader for local slide text extraction
- Out of scope:
  - remote browsing
  - live internet search
  - skill-generated PPTX artifacts
- Dependencies:
  - current builtin skill registry
  - Keeper builtin skill installation path
  - Scout installed-skill room sync path
- Risks:
  - overclaiming HTML inspection as full browser automation
  - nondeterministic search ordering
  - malformed PPTX fixtures causing flaky extraction
- Proof level required: `tested`
- Current truth / evidence already available:
  - built-in document-reader skills already prove read-only local skill execution works
  - Keeper can install builtin skills directly
  - Scout benchmarks can sync builtin skills into room config
- Missing proof still required:
  - subprocess tests for new skills
  - live GAIA and Keeper benchmark proof using the new builtin skills

#### Enablers

##### Enabler: Local HTML reader skill

- Purpose: inspect local HTML pages through the skill runtime without network access.
- Why needed: closes the benchmark gap for browser-adjacent page inspection using a truthful local surface.
- Done when:
  - a built-in Keeper/Scout-compatible skill reads local HTML files
  - extraction includes title, headings, links, and visible text
  - deterministic tests cover the output
- Likely files/surfaces: `server/skills/handlers/`, `server/skills/_shared/`
- Proof level required: `tested`
- Status: `open`

##### Enabler: Workspace search skill

- Purpose: search a bounded local workspace corpus with deterministic hit ordering.
- Why needed: closes the search benchmark gap without pretending OpenHive already ships live internet search.
- Done when:
  - a built-in skill reads `workspace_root` and `query`
  - results return stable relative paths, line numbers, and snippets
  - benchmark prompts can require exact tool usage against seeded local corpus files
- Likely files/surfaces: `server/skills/handlers/`, `server/skills/_shared/`
- Proof level required: `tested`
- Status: `open`

##### Enabler: PPTX reader skill

- Purpose: extract visible slide text from local `.pptx` files.
- Why needed: closes the presentation-reading benchmark gap in a real end-to-end way that fits the current skill contract.
- Done when:
  - a built-in skill reads local PPTX slide text
  - fixtures and tests confirm stable slide ordering and extracted text
  - benchmarks can use the skill through Keeper and Scout
- Likely files/surfaces: `server/skills/handlers/`, `server/skills/_shared/`
- Proof level required: `tested`
- Status: `open`

### Epic: Benchmark Fixture And Sample Expansion

- Type: story
- Current status: `open`
- Why it exists: the new built-in skills only matter if the benchmark suite uses them deterministically.
- In scope:
  - fixture materialization for local HTML, PPTX, and search corpus inputs
  - new GAIA Local Chat tool-use cases
  - new Keeper web-session tool-use cases
- Out of scope:
  - replacing existing green baseline cases
  - weak judges based on fuzzy text similarity
- Dependencies:
  - built-in skill implementation
  - existing live benchmark harness
- Risks:
  - stale fixture state between runs
  - prompts under-specifying tool contracts
- Proof level required: `live_proven`
- Current truth / evidence already available:
  - current live GAIA and Keeper tool-use suites already pass with deterministic state reset
  - fixture materialization already exists for document-reader and project-local benchmark skills
- Missing proof still required:
  - fresh live GAIA run with builtin HTML/PPTX/search cases
  - fresh live Keeper run with builtin install-and-run cases

#### Stories

##### Story: Benchmark local page inspection honestly

- As a benchmark maintainer:
- I want: Scout and Keeper cases that use real built-in HTML-reading skills
- So that: local page-inspection behavior is measured without pretending the runtime already exposes remote browser automation
- Acceptance criteria:
  - GAIA sample includes a deterministic HTML-reading chain
  - Keeper sample includes a deterministic builtin install-and-run HTML chain
  - prompts explicitly forbid stale memory and require real tool usage
- Proof level required: `live_proven`
- Status: `open`

##### Story: Benchmark deterministic workspace search

- As a benchmark maintainer:
- I want: Scout and Keeper cases that search a seeded local corpus
- So that: search behavior is benchmarked without internet variance
- Acceptance criteria:
  - seeded search corpus is recreated deterministically
  - Scout or Keeper samples require real search skill execution
  - expected answers depend only on seeded local files
- Proof level required: `live_proven`
- Status: `open`

##### Story: Benchmark PPTX reading

- As a benchmark maintainer:
- I want: Scout and Keeper cases that read local PPTX files
- So that: presentation-reading capability is proven through the current runtime instead of implied
- Acceptance criteria:
  - a fixture PPTX is materialized locally
  - at least one live benchmark path uses the PPTX reader skill
  - expected answer is exact and deterministic
- Proof level required: `live_proven`
- Status: `open`

## 5. Validation Plan

### Unit / Contract

- Verify:
  - new skill scripts extract deterministic HTML, workspace search, and PPTX results
  - benchmark fixture materializer writes all required local inputs
  - benchmark-pack generation preserves the new case contracts
- Minimum pass condition:
  - targeted pytest suites pass
- Required for done: yes

### Integration

- Verify:
  - Keeper builtin install path resolves and runs the new skills
  - Scout room skill sync can seed builtin skills for Local Chat cases
- Minimum pass condition:
  - eval harness tests cover new case generation and fixture outputs
- Required for done: yes

### E2E / Operator Workflow

- Verify:
  - live GAIA Local Chat tool-use run passes with new builtin-skill cases
  - live Keeper web-session tool-use run passes with new builtin-skill cases
- Minimum pass condition:
  - both live packs finish green with saved artifacts
- Required for done: yes

### Smoke / Deployment / Live Proof

- Verify:
  - benchmark docs clearly state that the shipped slice is local HTML inspection and local search, not remote browser or live web-search automation
- Minimum pass condition:
  - README and/or issue draft updated
- Required for done: yes
- Environment-gated items:
  - none if local backend and sandbox are available

## 6. Definition Of Done

- Source done means:
  - built-in skill code, fixtures, benchmarks, and docs are updated
- Tested done means:
  - targeted pytest and Ruff checks pass
- Live proven means:
  - fresh GAIA and Keeper live tool-use runs pass with the new cases and saved artifact paths
- Still blocked if:
  - the implementation depends on remote browser automation, live web search, or skill-side file writes

## 7. Recommended Delivery Order

1. Add the new built-in skill implementations and subprocess tests.
2. Extend fixture materialization and benchmark source packs.
3. Run targeted tests and fresh live GAIA / Keeper proof runs.

Parallel-safe items:

- fixture generation and benchmark doc updates after the skill interfaces settle

Must stay serial:

- skill interface definition before sample prompt authoring
- sample prompt authoring before live benchmark proof

Do not start until:

- skill names and exact fixture paths are fixed

Protocol / backlog updates required after each completed phase:

- `.artifacts/codex-run-state.md`
- `.artifacts/codex-verification-log.md`
- `.artifacts/codex-backlog-reconciliation.md`

## 8. Ticketization

- Initiative: Built-in Local Research Skills
  - Epic: Built-in Local Research Skills
    - Enabler: Local HTML reader skill
    - Enabler: Workspace search skill
    - Enabler: PPTX reader skill
  - Epic: Benchmark Fixture And Sample Expansion
    - Story: Benchmark local page inspection honestly
    - Story: Benchmark deterministic workspace search
    - Story: Benchmark PPTX reading

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - skill execution stays inside the current local skill subprocess contract
  - benchmark prompts must not imply remote internet or browser privileges that do not exist
- Secret handling:
  - these skills should not read credentials or require network access
- Workspace / filesystem boundaries:
  - skills remain read-only
  - benchmark inputs must come from seeded local fixture paths
- Provider or network assumptions:
  - none for the new skill flows
- Places people may overclaim completion:
  - calling local HTML inspection "browser automation"
  - calling local seeded corpus search "web search"
  - calling PPTX reading "presentation generation"
- Docs that must change if behavior changes:
  - `evals/samples/README.md`
  - relevant benchmark or starter-extension docs if these skills later become extension-managed
