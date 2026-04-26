# Structural Spec: OH-BGAP-05 Typed Live Search Tool MVP

## 1. Summary

- Problem:
  - `OH-BGAP-04` defined the contract direction for truthful live search, but `OH-BGAP-05` still lacks an implementation-ready plan tied to OpenHive runtime boundaries and benchmark proof rules.
  - OpenHive currently proves local workspace search, not live internet retrieval with typed provenance.
  - Benchmark prompts would overclaim if they accepted memory-only or local-corpus answers as "web search."
- Desired outcome:
  - add one first-class `search_live` tool with typed provenance, explicit failure semantics, and a deterministic test adapter
  - preserve a strict distinction between deterministic contract tests and real provider-backed live proof
  - use a real provider only behind an OpenHive-native adapter, not as the benchmark surface itself
- Primary users/roles affected:
  - backend/runtime maintainers
  - eval maintainers
  - operators running Scout or Keeper search benchmarks
- Assumptions:
  - `OH-BGAP-01` remains the repeated-run baseline
  - `OH-BGAP-04` remains the governing design note
  - OpenHive should expose search as a first-class tool, not as a skill subprocess or raw MCP pass-through
  - Tavily is a viable first provider candidate, but not the contract
  - local live proof can use operator-supplied credentials without committing secrets
- Non-goals:
  - turning workspace search into a fake live-search benchmark
  - adding multiple real providers in the first slice
  - exposing Tavily MCP directly as a new runtime substrate
  - benchmark judges that accept uncited or tool-free answers

## 2. Classification

- Goal:
  - close the truthful live-search benchmark gap with a typed OpenHive-native runtime surface
- Initiative:
  - benchmark surface gap closure
- Epic(s):
  - Epic A: live-search runtime contract and provider adapter
  - Epic B: benchmark-safe proof flow for deterministic and live lanes
  - Epic C: docs and truth alignment for live-search claims
- Existing backlog / issue / protocol references:
  - `docs/issue-drafts/benchmark-surface-gap-closure.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-implementation-draft.md`
  - `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`
  - `docs/issue-drafts/live-search-contract-spike.md`
  - `evals/samples/README.md`

Major item types in this spec:

- story:
  - expose a real `search_live` tool to Scout or Keeper
  - prove a benchmark path that fails when the search tool is not used
- enabler:
  - provider adapter, typed provenance schema, capability gating, harness plumbing
- spike:
  - none required before implementation; `OH-BGAP-04` already closed the design spike
- bug:
  - any silent fallback from provider failure to empty success or model-memory answer should be treated as a bug

## 3. OpenHive Surfaces Affected

- Backend/runtime:
  - new search provider abstraction under `server/hive/`
  - new live-search tool under `server/hive/agent/tools/`
  - typed runtime/config surface for provider selection and credential loading
- Dashboard:
  - none required for the first benchmark slice
- Shared contracts:
  - optional if capability exposure or search traces become dashboard-visible
- Kubernetes/deploy:
  - follow-on only; source-local live proof comes first
- Docs/protocol:
  - `docs/CAPABILITIES.md`
  - `evals/samples/README.md`
  - live-search issue-draft references
- Public surfaces:
  - no public expansion from local workspace search to live web search until real provider proof exists
- External dependencies / environment:
  - one real search provider, recommended first choice: Tavily Search API
  - operator-provided search credential material
  - restricted-network environments may keep the live proof lane `blocked_by_environment`

## 4. Scope Breakdown By Epic

### Epic A: Live-search runtime contract and provider adapter

- Type:
  - feature epic
- Current status:
  - `open`
- Why it exists:
  - the benchmark pack needs a real retrieval surface with typed provenance before any live-search claim can be truthful
- In scope:
  - `search_live` tool
  - provider adapter interface
  - typed result schema
  - typed failure semantics
  - capability gating
- Out of scope:
  - multi-provider ranking or federation
  - arbitrary provider-specific features such as extract/crawl/map in the first slice
  - direct MCP client support
- Dependencies:
  - `OH-BGAP-01`
  - `OH-BGAP-04`
- Risks:
  - hidden provider-specific payloads leaking into tool contracts
  - auth/config drift between local proof and future container lanes
  - false green results when the provider fails and the model answers from memory
- Proof level required:
  - `tested` for contract and provider mapping
  - `live_proven` for the real provider lane
- Current truth / evidence already available:
  - workspace search already exists and is benchmarked as a local surface
  - `OH-BGAP-04` already defined the need for typed provenance and failure classes
  - the eval harness already captures traces and can record live artifacts under `.artifacts/evals/`
- Missing proof still required:
  - real `search_live` tool implementation
  - deterministic adapter-backed tests
  - provider-backed saved live run

#### Stories

##### Story: Query one real live-search provider through a typed OpenHive tool

- As a benchmarked Scout or Keeper runtime:
  - I want a first-class `search_live` tool
  - So that I can retrieve fresh source-backed search results instead of relying on memory or local corpus search
- Acceptance criteria:
  - `search_live` is registered as a real tool in `server/hive/agent/tools/`
  - the tool returns a typed response with provider metadata, retrieval timestamp, and ordered results
  - provider-specific response fields are normalized before they reach the agent
  - the tool never silently returns success when the provider was not queried
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: Preserve provenance strongly enough for benchmark judges

- As an eval maintainer:
  - I want the search payload to contain stable provenance fields
  - So that judges can verify the final answer actually came from the live tool payload
- Acceptance criteria:
  - each result contains `rank`, `title`, `url`, `canonical_id`, `snippet`, and `source_type`
  - provider retrieval metadata includes `provider`, `retrieved_at`, and provider request id when available
  - optional freshness fields such as `published_at` are exposed when the provider returns them
  - the tool contract is explicit about when `published_at` is unavailable
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Enablers

##### Enabler: Search provider abstraction

- Purpose:
  - keep provider-specific HTTP logic out of the tool layer
- Why needed:
  - OpenHive needs fixture-backed tests and future provider swaps without changing tool semantics
- Done when:
  - a provider interface such as `LiveSearchBackend` exists under `server/hive/`
  - both fixture and Tavily-backed implementations can satisfy that interface
  - provider failures map to typed runtime errors
- Likely files/surfaces:
  - `server/hive/search/` or equivalent new package
  - `server/hive/agent/tools/`
  - config and secret-loading helpers under `server/hive/`
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Capability gating

- Purpose:
  - expose the live-search surface intentionally
- Why needed:
  - live network retrieval is stronger than the current local workspace-search skill
- Done when:
  - a new capability id is documented and mapped to `search_live`
  - benchmark profiles enable the tool explicitly
  - runtime policy can deny the tool with a typed policy error when not enabled
- Likely files/surfaces:
  - `docs/CAPABILITIES.md`
  - capability registry wiring
  - `server/hive/agent/tools/registry.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Search secret and config bootstrap

- Purpose:
  - make the first provider reachable without leaking secrets into prompts or committed files
- Why needed:
  - live proof depends on a real provider credential
- Done when:
  - the provider key can come from env or gateway-managed secret material
  - local operator proof can bootstrap from a wrapper that exports a value sourced from a local file such as `/tmp/tavily_key`
  - runtime code never hardcodes local secret-file paths
- Likely files/surfaces:
  - provider config helpers
  - eval wrapper docs or scripts
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Add the `search_live` tool contract

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - `server/hive/agent/tools/base.py`
  - `server/hive/agent/tools/registry.py`
  - new search tool module
- Depends on:
  - search provider abstraction
- Done when:
  - a typed `search_live` tool exists with normalized input/output models and explicit failure mapping
- Validation owner / lane:
  - backend contract tests

##### Task: Add Tavily-backed provider adapter

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - new search provider package under `server/hive/`
  - env/config helpers
- Depends on:
  - search provider abstraction
- Done when:
  - Tavily Search API responses map into the OpenHive `search_live` schema without leaking provider-only structure into tool output
- Validation owner / lane:
  - provider contract tests and live proof lane

### Epic B: Benchmark-safe proof flow for deterministic and live lanes

- Type:
  - feature epic
- Current status:
  - `open`
- Why it exists:
  - OpenHive needs both deterministic contract proof and environment-gated live-provider proof without mixing the two.
- In scope:
  - fixture provider adapter
  - benchmark case/judge updates
  - live proof capture
- Out of scope:
  - weakening judges when the provider is unavailable
  - benchmarking Tavily MCP directly
- Dependencies:
  - Epic A
- Risks:
  - deterministic tests diverging from the real tool payload
  - live benchmarks passing on memory-only answers
- Proof level required:
  - `tested` for fixture-backed lane
  - `live_proven` or `blocked_by_environment` for provider-backed lane
- Current truth / evidence already available:
  - tool-contract judge infrastructure already exists
  - live benchmark harness already records artifacts and post-run health
- Missing proof still required:
  - fixture adapter
  - search benchmark cases
  - live search artifacts

#### Stories

##### Story: Fail the benchmark when the model answers without live-search traces

- As an eval maintainer:
  - I want the benchmark to require the `search_live` trace
  - So that model memory cannot substitute for retrieval
- Acceptance criteria:
  - search benchmark cases declare `search_live` as a required tool
  - judges verify the trace includes the tool and that the final answer cites data present in the tool payload
  - missing-tool runs fail even when the text answer happens to be plausible
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Story: Capture one real provider-backed proof run

- As a maintainer:
  - I want one saved live run against a real provider
  - So that the repo can truthfully claim live-search support for the specific benchmarked scope
- Acceptance criteria:
  - at least one benchmark run under `.artifacts/evals/` shows a passing provider-backed `search_live` case
  - the artifact set captures trace detail and platform-health idle recovery
  - if provider/network access is not available, the work item is marked `blocked_by_environment` instead of changing the judge
- Proof level required:
  - `live_proven` or `blocked_by_environment`
- Status:
  - `open`

#### Enablers

##### Enabler: Fixture-backed search adapter

- Purpose:
  - preserve deterministic contract tests without relying on live provider freshness
- Why needed:
  - provider results and ranking can change over time
- Done when:
  - a fixture adapter returns the same normalized payload shape as the live provider
  - tests cover result ordering, provenance fields, and failure codes
  - benchmark authoring can use the same trace/judge logic for both fixture and live lanes
- Likely files/surfaces:
  - `server/tests/`
  - new search provider package
  - `scripts/evals/judges/tool_contract.py`
- Proof level required:
  - `tested`
- Status:
  - `open`

##### Enabler: Benchmark harness plumbing for live-search proof

- Purpose:
  - standardize how the benchmark runner records provider-backed search evidence
- Why needed:
  - implementers should not invent a parallel live-search workflow
- Done when:
  - existing live runner paths can capture the `search_live` trace without custom one-off scripts
  - benchmark pack metadata records whether the proof lane was fixture-backed or live-provider-backed
- Likely files/surfaces:
  - `scripts/evals/run_live_benchmark.py`
  - `scripts/evals/runners/live_local_chat.py`
  - `scripts/evals/runners/live_keeper_session.py`
  - sample benchmark sources
- Proof level required:
  - `tested`
- Status:
  - `open`

#### Tasks

##### Task: Add the first deterministic search case

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - `evals/samples/benchmark-sources/`
  - `evals/samples/README.md`
  - `scripts/evals/judges/tool_contract.py`
- Depends on:
  - fixture-backed search adapter
- Done when:
  - one case requires `search_live` and validates result-derived answer content against the normalized payload
- Validation owner / lane:
  - fixture-backed benchmark lane

##### Task: Add provider-backed local proof recipe

- Owner type needed:
  - backend
- Files/surfaces likely affected:
  - live benchmark docs or wrapper helper
  - `.artifacts/` for saved proof
- Depends on:
  - Tavily-backed provider adapter
  - benchmark harness plumbing
- Done when:
  - operators can run a documented local proof flow by exporting `TAVILY_API_KEY` from a local secret source such as `/tmp/tavily_key` and invoking the normal live benchmark script
- Validation owner / lane:
  - live proof lane

### Epic C: Docs and truth alignment for live-search claims

- Type:
  - enabler epic
- Current status:
  - `open`
- Why it exists:
  - OpenHive must keep local workspace search and live web search distinct in docs, samples, and benchmark claims.
- In scope:
  - capability docs
  - benchmark docs
  - issue-draft references
- Out of scope:
  - public marketing claims beyond the proofed benchmark scope
- Dependencies:
  - Epic A for exact tool schema
  - Epic B for exact proof lane wording
- Risks:
  - calling a fixture adapter "live search"
  - implying Tavily MCP support when the runtime actually implements direct provider HTTP
- Proof level required:
  - `source_only`
- Current truth / evidence already available:
  - existing docs already distinguish workspace search from live search in principle
- Missing proof still required:
  - docs updates naming the actual runtime surface once it lands

#### Enablers

##### Enabler: Capability and benchmark truth docs

- Purpose:
  - update repo truth precisely after the live-search MVP exists
- Why needed:
  - later implementation should not drift into fuzzy "research" language
- Done when:
  - `docs/CAPABILITIES.md` includes the new live-search capability id
  - `evals/samples/README.md` distinguishes fixture-backed contract tests from real provider-backed proof
  - the live-search spike doc links to this implementation spec or follow-on issue
- Likely files/surfaces:
  - `docs/CAPABILITIES.md`
  - `evals/samples/README.md`
  - `docs/issue-drafts/live-search-contract-spike.md`
- Proof level required:
  - `source_only`
- Status:
  - `open`

## 5. Stories / Enablers / Bugs / Spikes

### Stories

- Story: expose one first-class `search_live` tool
- Story: preserve provenance strongly enough for benchmark judging
- Story: prove deterministic contract behavior and one real provider-backed lane

### Enablers

- Enabler: search provider abstraction and normalized schema
- Enabler: capability gating
- Enabler: secret/config bootstrap for local proof
- Enabler: fixture-backed adapter and benchmark harness plumbing
- Enabler: docs and truth alignment

### Bugs

- Bug bucket: provider failure incorrectly reported as success
- Bug bucket: benchmark acceptance without `search_live` trace
- Bug bucket: credential lookup that leaks local file paths or secrets into prompts, logs, or artifacts

### Spikes

- No new spike is required before implementation.
- If future work wants Tavily MCP or another MCP-backed route, treat that as a separate spike because OpenHive does not currently expose MCP as a first-class agent tool substrate.

## 6. Validation Plan

### Unit / Contract

- Verify:
  - request validation, normalized response shape, canonical id generation, and typed failure mapping
  - Tavily response mapping into the normalized contract
- Minimum pass condition:
  - targeted backend tests pass for the provider abstraction, tool schema, and failure semantics
- Required for done:
  - yes
- Likely commands:
  - `cd server && .venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
  - `cd server && .venv/bin/python -m pytest tests/test_agent/ -q`
  - `cd server && uv run ruff check hive/ tests/`

### Integration

- Verify:
  - runtime policy exposes `search_live` only when enabled
  - tool traces preserve normalized provenance fields through the agent run/result layers
- Minimum pass condition:
  - targeted integration tests prove trace capture and policy behavior
- Required for done:
  - yes

### E2E / Operator Workflow

- Verify:
  - one deterministic benchmark case fails without `search_live` and passes when the tool is available
  - one provider-backed run works with operator-supplied credentials
- Minimum pass condition:
  - deterministic fixture lane passes locally
  - live provider lane either passes with saved artifacts or is explicitly marked `blocked_by_environment`
- Required for done:
  - yes

### Smoke / Deployment / Live Proof

- Verify:
  - the live benchmark runner captures a provider-backed passing case and idle-state recovery evidence
- Minimum pass condition:
  - saved run directory under `.artifacts/evals/` contains the benchmark output, history report, and `platform-health.json`
- Required for done:
  - yes
- Environment-gated items:
  - network/provider access
  - source-local credential availability
  - future container/K8s proof can remain deferred after source-local live proof

## 7. Definition Of Done

- Source done means:
  - `search_live`, provider abstraction, fixture adapter, and benchmark cases exist in repo-native locations
- Tested done means:
  - contract tests pass for success and failure cases
  - deterministic benchmark lane proves tool-trace enforcement
- Live proven means:
  - a real provider-backed run passes and its artifacts are saved under `.artifacts/evals/`
- Still blocked if:
  - the only passing path relies on workspace search, model memory, or direct external tooling outside the OpenHive runtime

## 8. Recommended Delivery Order

1. Add normalized live-search types, backend abstraction, and typed tool surface.
2. Add Tavily-backed provider adapter and explicit auth/config handling.
3. Add fixture-backed adapter and contract tests that mirror the live schema.
4. Add deterministic benchmark cases and judge assertions that require `search_live`.
5. Capture a provider-backed local proof run or record `blocked_by_environment`.
6. Update capability and benchmark truth docs after proof status is known.

Parallel-safe items:

- fixture-adapter authoring can run in parallel with provider-response normalization
- doc drafting can run in parallel once tool fields stabilize

Must stay serial:

- benchmark-case authoring should wait for the normalized tool payload
- live proof should wait for deterministic contract tests so failures are easier to diagnose

Do not start until:

- the tool contract explicitly distinguishes provider failure from `no_results`
- the provider adapter boundary is separate from the tool module

Protocol / backlog updates required after each completed phase:

- `.artifacts/benchmark-gap-closure-ledger.md`
- `.artifacts/codex-verification-log.md` when live proof or environment blockers are recorded
- relevant issue-draft ticket references if proof status changes

## 9. Ticketization

- Initiative: Benchmark surface gap closure
  - Epic: Live-search runtime contract and provider adapter
    - Story: expose one first-class `search_live` tool
      - Task: add normalized search request/response models
      - Task: add provider interface and Tavily-backed implementation
      - Task: add capability id and runtime policy gating
      - Task: add typed failure mapping
    - Story: preserve provenance strongly enough for benchmark judging
      - Task: normalize result provenance fields
      - Task: add canonical id generation rules
      - Task: add trace persistence tests
  - Epic: Benchmark-safe proof flow
    - Enabler: fixture-backed search adapter
      - Task: add deterministic fixture dataset and adapter
      - Task: add unit tests for ordering and failure semantics
    - Story: fail the benchmark when the tool is not used
      - Task: extend tool-contract judge assertions for `search_live`
      - Task: author deterministic benchmark cases
    - Story: capture one real provider-backed proof run
      - Task: document operator proof wrapper using `TAVILY_API_KEY`
      - Task: save live artifacts or mark environment-gated blocker
  - Epic: Docs and truth alignment
    - Enabler: capability and benchmark truth docs
      - Task: update `docs/CAPABILITIES.md`
      - Task: update `evals/samples/README.md`
      - Task: link this spec from the live-search spike or ticket draft

## 10. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
  - `search_live` should be an OpenHive-native tool contract, not a raw pass-through to an MCP server or a skill script
  - the agent should receive only normalized search results and typed failures
- Secret handling:
  - the provider key must not be embedded in benchmark prompts, checked-in configs, or artifacts
  - local proof wrappers may read a key from a local path such as `/tmp/tavily_key`, but runtime code should consume env or gateway-managed secret material instead of reading that path directly
- Workspace / filesystem boundaries:
  - deterministic datasets belong in versioned fixture locations
  - live benchmark artifacts belong in `.artifacts/evals/`
- Provider or network assumptions:
  - the first provider-backed proof lane depends on external network access and valid credentials
  - if either is unavailable, the proof level must stay `blocked_by_environment`
- Places people may overclaim completion:
  - equating `workspace-search-basic` with live web search
  - claiming Tavily MCP integration when the implementation is a direct Tavily API adapter
  - treating a fixture adapter pass as live-provider proof
- Docs that must change if behavior changes:
  - `docs/CAPABILITIES.md`
  - `evals/samples/README.md`
  - live-search issue-draft docs referencing current truth

## Recommended Contract Details

### Tool contract

- tool name:
  - `search_live`
- input:
  - `query`: non-empty string
  - `max_results`: default 5, hard cap 10
  - `search_context`: optional short hint for operator intent
  - `freshness`: enum `any | recent | news`
  - optional `include_domains`: bounded list for future-safe filtering
- output:
  - `provider`
  - `query`
  - `retrieved_at`
  - `request_id`
  - `results`
- normalized result object:
  - `rank`
  - `title`
  - `url`
  - `canonical_id`
  - `snippet`
  - `source_type`
  - `published_at`
  - `domain`

### Typed failure codes

- `search_policy_blocked`
- `search_auth_missing`
- `search_provider_unavailable`
- `search_quota_exhausted`
- `search_timeout`
- `search_no_results`

### Capability recommendation

- recommended new capability id:
  - `web.search.live`
- map the tool conservatively:
  - `search_live` -> `web.search.live`

### Provider recommendation

- Recommended first provider:
  - Tavily Search API through a direct OpenHive backend adapter
- Why:
  - it already returns provider-side search ranking plus source fields such as title, URL, content snippet, score, and optional published date
  - it supports result-count, domain filtering, and freshness/topic controls that can map cleanly into the OpenHive tool schema
- Why not Tavily MCP for the MVP:
  - Tavily MCP is useful inspiration for a remote search backend, but it is still an MCP server contract, not an OpenHive-native agent tool
  - adopting MCP first would add a second new runtime surface at the same time as live search
  - the benchmark only needs truthful search retrieval, not the broader MCP transport surface

### Local live-proof note

- For local operator proof, the documented workflow should export `TAVILY_API_KEY` from a local secret source before invoking the normal benchmark command.
- A concrete developer example can use a local secret file such as `/tmp/tavily_key`, but that path should stay in operator instructions or wrapper scripts, not in committed runtime code.
