# Structural Spec: Core Runtime Neutrality And Capability-Based Skill Resolution

This document records the structural spec that shaped the core-runtime
neutrality hardening workstream. Historical "current truth" and problem
statements in this spec describe the repository state before the implementation
landed; treat them as baseline planning context rather than the current code
state.

## 1. Summary

- Problem:
  - OpenHive currently has several architecture leaks where generic runtime, core skills, governance helpers, and shared/public contracts still assume sentiment-monitoring defaults or concrete skill names.
  - The most important leaks are: core tools defaulting to a specific business plugin, core routing depending on hardcoded skill names, governance defaults assuming sentiment-classification thresholds, and public dashboard contracts exposing `negative_count`-style semantics as if they were platform primitives.
- Desired outcome:
  - Restore the documented invariant that `server/hive/` stays scenario-agnostic and that business behavior is injected through plugins, skills, config, and install state.
  - Replace hardcoded skill-name defaults with capability-based or explicit-config resolution.
  - Remove business-specific defaults from core runtime, governance, and public contracts where they are currently treated as platform truth.
- Primary users/roles affected:
  - maintainers enforcing architecture boundaries
  - backend contributors working in `server/hive/`
  - dashboard contributors consuming shared contracts
  - PM/Keeper/Scout operators relying on skill assignment and routing behavior
- Assumptions:
  - skill metadata can be extended or reused to express capability roles and routing intent without breaking the subprocess skill execution model.
  - some public/dashboard surfaces may need staged migration rather than one-shot renaming.
  - business-specific alert/report cards can live behind plugin or extension surfaces rather than generic gateway helpers.
- Non-goals:
  - redesign the full plugin system
  - remove channel-specific integrations such as Feishu, Telegram, or DingTalk
  - rewrite all sentiment-related business plugins; only core/business boundary placement matters here
  - ship runtime behavior changes without validation and migration notes

## 2. Classification

- Goal:
  - Re-establish OpenHive core/runtime neutrality so platform behavior is driven by install state, config, and injected business logic rather than scenario-specific defaults.
- Initiative:
  - Core neutrality and structural decoupling hardening
- Epic(s):
  - Epic A: decouple core runtime and tools from business plugin implementations
  - Epic B: replace hardcoded core skill-name defaults with capability-based resolution
  - Epic C: remove scenario-specific proposal/governance defaults from generic change application
  - Epic D: migrate public and dashboard contracts away from sentiment-specific platform metrics
  - Epic E: add mechanical lint/proof to prevent regressions
- Existing backlog / issue / protocol references:
  - repository audit findings from April 19-20, 2026
  - `docs/ARCHITECTURE.md`
  - `docs/runtime-contracts.md`
  - `docs/dashboard-api-contracts.md`
  - `docs/issue-drafts/skill-governance-and-validation-gaps.md`

Major item classification:

- Epic A: enabler
- Epic B: enabler
- Epic C: bug + enabler hybrid, because current behavior violates the intended architecture
- Epic D: enabler
- Epic E: enabler

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - `server/hive/agent/`
  - `server/hive/agent/tools/`
  - `server/hive/governance/`
  - `server/hive/skills/`
  - `server/skills/core/`
- Dashboard:
  - `web/src/lib/api.ts`
  - project overview/detail metrics UI that currently consumes `today_negative_count`
- Shared contracts:
  - `packages/shared/api_types.py`
  - `packages/shared/api_types.ts`
  - `packages/shared/dashboard_openapi.json`
- Kubernetes/deploy:
  - none directly required for source correctness
- Docs/protocol:
  - `docs/ARCHITECTURE.md`
  - `docs/dashboard-api-contracts.md`
  - `docs/EXTENSIONS.md`
  - `docs/CAPABILITIES.md`
  - release and validation docs if public contract migration occurs
- Public surfaces:
  - dashboard terminology and any public docs that currently describe platform-level sentiment metrics
- External dependencies / environment:
  - no live-provider dependency required for source-level decoupling
  - contract migration may require coordinated backend/frontend validation

## 4. Scope Breakdown By Epic

### Epic A: Decouple core runtime and tools from business plugin implementations

- Type:
  - enabler
- Current status:
  - `open`
- Why it exists:
  - core Keeper tooling currently imports and defaults to a concrete business plugin implementation.
- In scope:
  - remove direct default dependency on `SentimentEvolutionPlugin` from generic Keeper tooling
  - require injection or explicit project-level resolution for evolution behavior
  - keep `server/hive/plugins/base.py` as the only generic plugin contract in core
- Out of scope:
  - redesign business plugin internals
  - remove existing sentiment plugin package
- Dependencies:
  - plugin injection wiring in composition roots
  - acceptance coverage for injected evolution behavior
- Risks:
  - breaking proposal-generation flows if no default/injected plugin path is provided
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - `server/hive/agent/tools/keeper_tools.py` imports `SentimentEvolutionPlugin` and instantiates it as the default evolution behavior.
- Missing proof still required:
  - tests proving Keeper tooling works with injected evolution plugins and fails clearly when no compatible plugin is configured

#### Stories

##### Story: Keeper proposal analysis uses injected project behavior instead of a built-in sentiment plugin

- As a maintainer:
- I want:
  - generic Keeper tooling to depend only on plugin abstractions
- So that:
  - `server/hive/` stays scenario-agnostic and new projects can provide different evolution behavior without core edits
- Acceptance criteria:
  - `ProposeFeedbackChangesTool` does not import a business plugin implementation directly
  - the runtime/composition layer decides what evolution behavior is available for a project
  - when no evolution behavior is configured, the user-facing result is explicit and typed rather than silently falling back to sentiment logic
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Define a generic evolution-behavior wiring contract

- Purpose:
  - move plugin selection out of core tools and into composition/config
- Why needed:
  - core cannot stay neutral if it chooses a concrete business plugin itself
- Done when:
  - there is one documented injection/wiring path for evolution behavior
- Likely files/surfaces:
  - `server/hive/agent/tools/keeper_tools.py`
  - `server/hive/agent/runtime.py`
  - pool/bootstrap/composition root files
  - docs for plugin wiring
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Bugs

##### Bug: Generic Keeper tooling currently defaults to sentiment-specific evolution logic

- Expected:
  - generic Keeper tools stay neutral and use injected business logic only
- Actual:
  - Keeper tooling directly imports and defaults to `SentimentEvolutionPlugin`
- Repro / trigger:
  - inspect `ProposeFeedbackChangesTool.__init__`
- Likely root cause:
  - MVP convenience default became an architecture dependency
- Fix direction:
  - remove the concrete import from core tooling and shift selection to composition/config
- Regression test needed:
  - yes
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Inventory all non-plugin files that import business plugin implementations

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - `server/hive/agent/`
  - `server/hive/container/`
  - composition roots
- Depends on:
  - none
- Done when:
  - the repo has an explicit list of core/business plugin dependency edges and only allowed edges remain
- Validation owner / lane:
  - backend architecture lane

##### Task: Add targeted tests for injected evolution behavior and missing-plugin failure path

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - `server/tests/test_agent/test_tools/`
  - `server/tests/test_acceptance/`
- Depends on:
  - removal of concrete default dependency
- Done when:
  - tests cover injected success path and no-plugin refusal path
- Validation owner / lane:
  - backend validation lane

### Epic B: Replace hardcoded core skill-name defaults with capability-based resolution

- Type:
  - enabler
- Current status:
  - `open`
- Why it exists:
  - core router currently assumes specific classifier and handler skill names exist.
- In scope:
  - remove concrete skill-name defaults from `server/skills/core/router/`
  - introduce capability-based or explicit-config resolution semantics
  - ensure installed skills and their metadata are the source of routing truth
- Out of scope:
  - rewriting every existing business skill
  - full marketplace/catalog redesign
- Dependencies:
  - capability naming or resolution contract
  - compatibility plan for current project configs and tests
- Risks:
  - breaking existing message-routing pipelines if migration rules are unclear
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - core router defaults to `intent-classifier-hybrid`, `data-query-basic`, and `feedback-detector-sentiment`.
- Missing proof still required:
  - tests proving the router works with explicit routing config and with capability-based installed-skill lookup

#### Stories

##### Story: Core routing chooses skills from installed capability state instead of hardcoded names

- As a maintainer:
- I want:
  - core routing to be neutral to any specific skill package name
- So that:
  - builtin and project-local skills can be swapped without core edits
- Acceptance criteria:
  - `server/skills/core/router/*` contains no business-specific default skill names
  - routing can be driven by explicit config and/or resolved capabilities from installed skills
  - missing classifier/handler capability produces an explicit error path
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Define capability vocabulary and resolution rules for core message routing

- Purpose:
  - give the runtime a neutral way to ask for “an intent classifier” or “a feedback handler”
- Why needed:
  - capability-based resolution is the cleanest replacement for hardcoded skill-name defaults
- Done when:
  - there is one documented capability vocabulary or routing-role contract for Scout pipelines
- Likely files/surfaces:
  - `server/skills/core/router/`
  - `server/hive/skills/registry.py`
  - `server/hive/agent/tools/registry.py`
  - `docs/CAPABILITIES.md`
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Define compatibility path for existing configs and tests

- Purpose:
  - allow staged migration from explicit skill names to capability-based routing
- Why needed:
  - current tests and project configs use concrete names
- Done when:
  - migration behavior is documented and validated
- Likely files/surfaces:
  - config docs
  - tests under `server/tests/test_skills/`
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Bugs

##### Bug: Core router currently leaks business skill names into platform defaults

- Expected:
  - core router should not assume any concrete business skill package names
- Actual:
  - concrete skill names are embedded in the core skill metadata and script
- Repro / trigger:
  - inspect `server/skills/core/router/SKILL.md` and `server/skills/core/router/scripts/run.py`
- Likely root cause:
  - early sample pipeline defaults hardened into core behavior
- Fix direction:
  - move to capability/config-based selection and migration-safe validation
- Regression test needed:
  - yes
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Enumerate current core-router assumptions and their downstream consumers

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - `server/skills/core/router/`
  - `server/tests/test_skills/`
  - sample/mock configs
- Depends on:
  - none
- Done when:
  - all direct users of the current hardcoded defaults are identified for migration
- Validation owner / lane:
  - backend architecture lane

##### Task: Draft capability naming for classifier, handler, and post-processing selection

- Owner type needed:
  - backend/docs
- Files/surfaces likely affected:
  - docs and skill metadata
- Depends on:
  - capability vocabulary decision
- Done when:
  - docs define neutral routing capabilities without leaking project-specific skill names
- Validation owner / lane:
  - docs/architecture lane

### Epic C: Remove scenario-specific governance defaults from generic change application

- Type:
  - bug
- Current status:
  - `open`
- Why it exists:
  - generic proposal application currently assumes sentiment-classification threshold tuning and specific trigger names.
- In scope:
  - stop hardcoding sentiment-specific triggers and config paths in generic governance helpers
  - require explicit application instructions from business-layer proposal producers or project-aware adapters
- Out of scope:
  - redesign the full feedback/change proposal lifecycle
- Dependencies:
  - proposal metadata contract update
  - migration for existing business plugin emitters
- Risks:
  - old proposals may become unappliable unless compatibility behavior is defined
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - `ChangeApplicationEngine` hardcodes `miss_reports`, `false_positives`, `high_severity`, and `business_config.classification.confidence_threshold`.
- Missing proof still required:
  - tests proving generic application works only from explicit instructions and rejects incomplete metadata cleanly

#### Stories

##### Story: Generic change application executes explicit proposal instructions only

- As a maintainer:
- I want:
  - governance helpers to apply neutral instructions rather than infer sentiment logic
- So that:
  - business-specific proposal semantics stay in plugins/business layers
- Acceptance criteria:
  - generic governance code does not hardcode sentiment triggers or classifier threshold paths
  - proposal emitters provide explicit application instructions when needed
  - missing instructions fail loudly and traceably
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Bugs

##### Bug: Change application currently treats sentiment-threshold tuning as a platform primitive

- Expected:
  - generic governance applies typed instructions without assuming scenario-specific config structure
- Actual:
  - generic governance code maps known sentiment triggers to a fixed confidence-threshold path
- Repro / trigger:
  - inspect `_resolve_instruction()` in `server/hive/governance/change_control.py`
- Likely root cause:
  - one business plugin’s current metadata shape became the default global protocol
- Fix direction:
  - move all scenario-specific interpretation into proposal producers or explicit adapters
- Regression test needed:
  - yes
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Define neutral proposal-application metadata contract

- Owner type needed:
  - backend/docs
- Files/surfaces likely affected:
  - governance helpers
  - plugin base docs
  - relevant business plugin emitters
- Depends on:
  - none
- Done when:
  - application metadata format is documented and generic governance no longer infers sentiment-specific behavior
- Validation owner / lane:
  - backend/governance lane

### Epic D: Migrate public and dashboard contracts away from sentiment-specific platform metrics

- Type:
  - enabler
- Current status:
  - `open`
- Why it exists:
  - shared/dashboard contracts currently expose `today_negative_count` and default `negative_count` metrics as if they were generic platform concepts.
- In scope:
  - identify which surfaces are actually product-specific and which should become generic metric/signal contracts
  - define migration path for dashboard API, shared types, and UI copy
- Out of scope:
  - removing sentiment support from business templates or plugins
- Dependencies:
  - product wording decision
  - backend/frontend coordinated contract migration
- Risks:
  - backward compatibility and UI churn
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - project summaries and metrics API default to `today_negative_count` and `negative_count`.
- Missing proof still required:
  - contract tests and frontend validation for renamed or generalized fields

#### Stories

##### Story: Dashboard and shared contracts represent generic project signals instead of sentiment-specific platform fields

- As a maintainer:
- I want:
  - shared contracts to reflect platform-neutral concepts
- So that:
  - the platform does not overclaim sentiment-monitoring as the core product shape
- Acceptance criteria:
  - platform-level shared contracts avoid hardcoded negative/sentiment metric fields unless explicitly scoped as template/business data
  - frontend consumers and mocks use the updated contract shape
  - docs explain what remains business-template-specific
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Spikes

##### Spike: Decide the generic dashboard signal model

- Unknown:
  - whether project summary should expose a generic `signals` bundle, a templated metric map, or a named plugin-provided summary surface
- Question to answer:
  - what is the smallest neutral contract that still supports current dashboard use cases?
- Timebox:
  - 1 design slice
- Output expected:
  - a recommended contract shape and migration notes
- Follow-up decision:
  - choose one migration path before touching shared contracts broadly
- Exit criteria:
  - there is a documented recommended replacement for `today_negative_count` and default `negative_count`

#### Tasks

##### Task: Inventory sentiment-specific public/shared/dashboard fields and mocks

- Owner type needed:
  - fullstack
- Files/surfaces likely affected:
  - `packages/shared/`
  - `server/hive/gateway/api/projects.py`
  - `web/src/lib/api.ts`
  - dashboard UI and mocks
- Depends on:
  - none
- Done when:
  - all currently shipped sentiment-specific platform fields are documented with proposed disposition: keep as business-specific, generalize, or deprecate
- Validation owner / lane:
  - fullstack contract lane

### Epic E: Add mechanical lint and proof to prevent regressions

- Type:
  - enabler
- Current status:
  - `open`
- Why it exists:
  - current architecture lint does not detect core/business plugin imports, hardcoded core skill names, or governance-level business trigger leakage.
- In scope:
  - extend lint/tests to detect architecture regressions in these areas
  - add repo-proof that the new neutrality rules are enforced mechanically
- Out of scope:
  - general-purpose static analysis for every future boundary type
- Dependencies:
  - final boundary rules from Epics A-D
- Risks:
  - over-broad lint causing noise if rules are not carefully scoped
- Proof level required:
  - `tested`
- Current truth / evidence already available:
  - `server/scripts/lint_architecture.py` does not include checks for these neutrality violations.
- Missing proof still required:
  - lint tests and passing repo validation for the new rules

#### Stories

##### Story: Architecture lint catches core/business neutrality regressions

- As a maintainer:
- I want:
  - mechanical checks that fail when core imports business implementations or core skills hardcode business identifiers
- So that:
  - repo policy stops depending on reviewer memory alone
- Acceptance criteria:
  - architecture lint has explicit checks for forbidden core->business implementation imports
  - architecture lint or targeted tests catch hardcoded concrete skill names in `server/skills/core/`
  - governance/business-trigger leakage is covered by tests or lint
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Define architecture-lint rules for neutrality boundaries

- Owner type needed:
  - backend/docs
- Files/surfaces likely affected:
  - `server/scripts/lint_architecture.py`
  - lint tests
  - architecture docs
- Depends on:
  - finalized neutrality rules
- Done when:
  - rules are documented, implemented, and tested
- Validation owner / lane:
  - backend quality lane

## 5. Validation Plan

### Unit / Contract

- Verify:
  - core router no longer hardcodes concrete skill names
  - governance no longer infers sentiment-specific trigger behavior
  - injected evolution behavior uses abstractions only
- Minimum pass condition:
  - targeted backend tests cover the new neutral behavior and refusal paths
- Required for done:
  - yes

### Integration

- Verify:
  - Keeper proposal analysis works with injected project behavior
  - Scout routing works from explicit config/capabilities rather than hardcoded names
  - shared/dashboard contracts remain synchronized across backend and frontend
- Minimum pass condition:
  - targeted pytest plus shared-contract regeneration/tests pass
- Required for done:
  - yes

### E2E / Operator Workflow

- Verify:
  - one representative project can still assign skills and run message handling after the routing/config migration
  - dashboard still renders project summary/detail after any contract migration
- Minimum pass condition:
  - fixture-backed or deterministic E2E path passes
- Required for done:
  - yes

### Smoke / Deployment / Live Proof

- Verify:
  - no live environment proof is required to establish source-level neutrality
- Minimum pass condition:
  - repo-local validation passes for touched areas
- Required for done:
  - no, unless a dashboard/API migration is validated against a live deployment process
- Environment-gated items:
  - any release/dogfooding proof for renamed public contracts

Recommended narrow validation targets by epic:

- Epic A/C/E:
  - `cd server && .venv/bin/python -m pytest tests/test_agent/test_tools tests/test_governance tests/test_runtime/test_lint_architecture.py -q`
- Epic B:
  - `cd server && .venv/bin/python -m pytest tests/test_skills/test_skill_scripts.py tests/test_skills/test_skill_scripts_extra.py -q`
- Epic D:
  - `python3 scripts/validate.py quick`
  - plus targeted dashboard build/tests if shared contracts change

## 6. Definition Of Done

- Source done means:
  - the targeted core/business leaks are removed from source and the docs reflect the new boundary rules
- Tested done means:
  - targeted backend/frontend/shared-contract validation passes and new neutrality regressions are mechanically checked
- Live proven means:
  - only required if public/dashboard contract migration needs real deployment/user-flow confirmation
- Still blocked if:
  - capability resolution rules remain undefined
  - contract migration scope is unresolved
  - changes rely on reviewer memory instead of lint/tests

## 7. Recommended Delivery Order

1. Epic A - remove default core dependency on business plugin implementations
2. Epic C - stop generic governance from inferring sentiment-specific application behavior
3. Epic B - redesign core routing around capability/config-based resolution
4. Epic E - lock the new boundaries in with architecture lint/tests
5. Epic D - migrate public/shared/dashboard contract semantics with coordinated backend/frontend work

Parallel-safe items:

- Epic A and Epic D discovery/inventory work
- Epic B capability vocabulary drafting and Epic E lint-rule design, if one lane stays docs/spec-only

Must stay serial:

- final router implementation should wait until capability vocabulary is agreed
- public contract migration should wait until the desired generic signal model is chosen

Do not start until:

- the team agrees whether capability-based routing is the target design versus explicit-config-only routing
- the team agrees whether dashboard metrics remain template-specific or become generic platform signals

Protocol / backlog updates required after each completed phase:

- `.artifacts/codex-run-state.md`
- `.artifacts/codex-verification-log.md`
- `.artifacts/codex-backlog-reconciliation.md`

## 8. Ticketization

- Initiative: Core neutrality and structural decoupling hardening
  - Epic: Decouple core runtime and tools from business plugin implementations
    - Bug: Generic Keeper tooling currently defaults to sentiment-specific evolution logic
      - Task: Inventory non-plugin imports of business implementations
      - Task: Add injected-plugin and missing-plugin validation coverage
  - Epic: Replace hardcoded core skill-name defaults with capability-based resolution
    - Story: Core routing chooses skills from installed capability state instead of hardcoded names
      - Task: Enumerate current router assumptions and consumers
      - Task: Draft capability naming and compatibility plan
  - Epic: Remove scenario-specific governance defaults from generic change application
    - Bug: Change application currently treats sentiment-threshold tuning as a platform primitive
      - Task: Define neutral proposal-application metadata contract
  - Epic: Migrate public and dashboard contracts away from sentiment-specific platform metrics
    - Spike: Decide the generic dashboard signal model
      - Task: Inventory sentiment-specific public/shared/dashboard fields and mocks
  - Epic: Add mechanical lint and proof to prevent regressions
    - Story: Architecture lint catches core/business neutrality regressions
      - Task: Define and test neutrality lint rules

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - this work is primarily structural and does not directly alter provider secret handling, but composition-root plugin injection must not bypass existing gateway/runtime trust boundaries.
- Secret handling:
  - no new secret surfaces should be introduced while moving plugin wiring or routing resolution.
- Workspace / filesystem boundaries:
  - capability/config resolution must continue to respect runtime workspace rules and installed-skill source/version pinning.
- Provider or network assumptions:
  - capability-based routing should not assume networked skill discovery; it must work from local installed skill metadata.
- Places people may overclaim completion:
  - removing hardcoded router defaults alone is not enough if governance and public contracts still leak scenario assumptions.
  - moving one plugin import is not enough if composition defaults still hardcode business behavior elsewhere.
- Docs that must change if behavior changes:
  - `docs/ARCHITECTURE.md`
  - `docs/CAPABILITIES.md`
  - `docs/dashboard-api-contracts.md`
  - `docs/EXTENSIONS.md`
  - any release notes or current-status docs that describe dashboard metrics or default routing behavior
