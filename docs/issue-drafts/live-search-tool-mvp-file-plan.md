# OH-BGAP-05 File-By-File Implementation Plan

Use this plan with:

- `docs/issue-drafts/live-search-contract-spike.md`
- `docs/issue-drafts/live-search-tool-mvp-implementation-spec.md`
- `docs/issue-drafts/live-search-tool-mvp-implementation-checklist.md`

This plan is intentionally narrow. It names the smallest file set that should
be sufficient to ship a truthful live-search MVP benchmark without pretending
workspace search is already web search.

## Implementation stance

- Preferred first pass:
  - a first-class OpenHive-native `search_live` tool
  - a normalized search backend package under `server/hive/search/`
  - one real provider adapter: Tavily direct API
  - one fixture adapter for deterministic tests
- Explicit defer for the first benchmarkable slice:
  - no MCP transport layer
  - no multi-provider federation
  - no dashboard UI work
  - no provider-secret admin UI expansion unless later needed

## Required target modules

### 1. New backend package: `server/hive/search/`

- `server/hive/search/__init__.py`
  - export the stable search service entrypoints and types

- `server/hive/search/types.py`
  - define the typed `search_live` request/response models
  - define the normalized result payload and provenance fields

- `server/hive/search/errors.py`
  - define typed live-search errors and stable failure-code mapping

- `server/hive/search/config.py`
  - load MVP search configuration from environment
  - keep the first slice simple and benchmark-oriented
  - recommended env surface:
    - `HIVE_LIVE_SEARCH_PROVIDER`
    - `TAVILY_API_KEY`

- `server/hive/search/service.py`
  - own backend selection, normalization, and provider-neutral error handling
  - keep it scenario-agnostic and tool-agnostic

- `server/hive/search/backends/__init__.py`
  - expose backend implementations without polluting the service layer

- `server/hive/search/backends/base.py`
  - define the `LiveSearchBackend` protocol or abstract base

- `server/hive/search/backends/fixture.py`
  - provide deterministic no-network responses for contract tests

- `server/hive/search/backends/tavily.py`
  - implement the Tavily direct API mapping into the OpenHive normalized shape

Why this package is required:

- it gives OpenHive a real retrieval surface while keeping provider-specific
  HTTP logic out of the tool layer

### 2. Tool integration: `server/hive/agent/tools/`

- `server/hive/agent/tools/search_tools.py` (new)
  - define `search_live` with `@register_tool`
  - validate input, call the search service, and return concise typed results

- `server/hive/agent/tools/__init__.py`
  - import `search_tools` so the decorator registers the tool

- `server/hive/agent/config.py`
  - add `search_live` to the intended role config
  - recommended first target: Scout first, then Keeper if the benchmark pack
    needs it

- `server/hive/agent/tools/registry.py`
  - wire the search service dependency cleanly if a direct registry dependency
    is needed

Why these files are required:

- they are the actual benchmarked Keeper/Scout entrypoint for live search

### 3. Capability wiring

- `server/hive/capabilities/registry.py`
  - register the live-search capability id:
    - `web.search.live`

- `server/hive/capabilities/bindings.py`
  - map `search_live` to `web.search.live`

- `docs/CAPABILITIES.md`
  - document the stable capability id and its scope

Why these files are required:

- live web retrieval is stronger than the current workspace search surface and
  should be explicit in capability metadata

### 4. Deterministic eval fixture and benchmark plumbing

- `evals/samples/search-fixtures/live-search-fixture.json` (new)
  - deterministic fixture dataset for success and failure-shape tests

- `evals/samples/benchmark-sources/gaia-live-search-tool-use.jsonl` or
  `evals/samples/benchmark-sources/keeper-web-live-search-tool-use.jsonl` (new)
  - define the first live-search benchmark source case
  - keep it separate from existing workspace-search benchmark sources

- `scripts/evals/judges/tool_contract.py`
  - enforce `search_live` trace usage and final-answer/tool-payload alignment

- `scripts/evals/run_live_benchmark.py`
  - preserve the existing live-run flow while allowing the MVP provider-backed
    search lane to run through normal repo-native paths

- `evals/samples/README.md`
  - document the exact truth boundary:
    - local workspace search
    - deterministic fixture-backed `search_live` contract tests
    - real provider-backed live search

Why these files are required:

- they create the first truthful benchmark lane without letting model memory
  stand in for retrieval

## Required test files

### New tests

- `server/tests/test_search/test_service.py`
  - backend selection
  - result normalization
  - failure-code mapping

- `server/tests/test_search/test_tavily_backend.py`
  - Tavily response mapping
  - auth, timeout, and provider-failure handling

- `server/tests/test_search/test_fixture_backend.py`
  - deterministic fixture behavior and shape parity

- `server/tests/test_agent/test_tools/test_search_tools.py`
  - tool schema
  - tool-to-service routing
  - role gating

### Existing tests to update

- `server/tests/test_agent/test_config.py`
  - target-role tool list expectations

- `server/tests/test_capabilities/test_bindings.py`
  - `search_live` capability binding

- `server/tests/test_capabilities/test_registry.py`
  - `web.search.live` metadata

- `server/tests/test_runtime/test_eval_harness.py`
  - deterministic search fixture coverage
  - benchmark source generation
  - trace/judge enforcement

## Files explicitly not required for the first pass

- `server/hive/gateway/provider_secrets.py`
  - avoid widening the MVP into platform-wide non-LLM provider secret storage
  - env-backed `TAVILY_API_KEY` is enough for the first benchmarkable slice

- `server/hive/container/`
  - no container-only work is required before the source-local proof lane works

- `web/`
  - no dashboard work is required to pass the benchmark

- any Tavily MCP integration path
  - the benchmark needs truthful search retrieval, not a second new runtime
    transport surface

## Recommended commit slices

### Slice 1 - Live-search contract and capability skeleton

Suggested files:

- `server/hive/search/__init__.py`
- `server/hive/search/types.py`
- `server/hive/search/errors.py`
- `server/hive/search/config.py`
- `server/hive/search/backends/__init__.py`
- `server/hive/search/backends/base.py`
- `server/hive/capabilities/registry.py`
- `server/hive/capabilities/bindings.py`
- `docs/CAPABILITIES.md`
- `server/tests/test_capabilities/test_bindings.py`
- `server/tests/test_capabilities/test_registry.py`

Suggested commit message:

- `Add live search capability contract skeleton`

Suggested validation:

- `cd server && .venv/bin/python -m pytest tests/test_capabilities/test_bindings.py tests/test_capabilities/test_registry.py -q`
- `cd server && uv run ruff check hive/ tests/`

### Slice 2 - Backend implementations and tool wiring

Suggested files:

- `server/hive/search/service.py`
- `server/hive/search/backends/fixture.py`
- `server/hive/search/backends/tavily.py`
- `server/hive/agent/tools/search_tools.py`
- `server/hive/agent/tools/__init__.py`
- `server/hive/agent/config.py`
- `server/hive/agent/tools/registry.py`
- `server/tests/test_search/test_service.py`
- `server/tests/test_search/test_fixture_backend.py`
- `server/tests/test_search/test_tavily_backend.py`
- `server/tests/test_agent/test_tools/test_search_tools.py`
- `server/tests/test_agent/test_config.py`

Suggested commit message:

- `Implement search_live tool with Tavily backend`

Suggested validation:

- `cd server && .venv/bin/python -m pytest tests/test_search/ tests/test_agent/test_tools/test_search_tools.py tests/test_agent/test_config.py -q`
- `cd server && uv run ruff check hive/ tests/`

### Slice 3 - Deterministic benchmark case and judge enforcement

Suggested files:

- `evals/samples/search-fixtures/live-search-fixture.json`
- `evals/samples/benchmark-sources/gaia-live-search-tool-use.jsonl`
- `scripts/evals/judges/tool_contract.py`
- `server/tests/test_runtime/test_eval_harness.py`

Suggested commit message:

- `Add deterministic live search benchmark contract`

Suggested validation:

- `cd server && .venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
- `cd server && uv run ruff check ../scripts/evals/*.py ../scripts/evals/runners/*.py ../scripts/evals/judges/*.py tests/test_runtime/test_eval_harness.py`

### Slice 4 - Provider-backed proof and docs

Suggested files:

- `scripts/evals/run_live_benchmark.py`
- `evals/samples/README.md`
- `.artifacts/benchmark-gap-closure-ledger.md`

Suggested commit message:

- `Document and prove provider-backed live search benchmark`

Suggested validation:

- `export TAVILY_API_KEY=\"$(cat /tmp/tavily_key)\"`
- `python3 scripts/evals/run_live_benchmark.py ...`
- save the exact artifact path under `.artifacts/evals/`

## Recommended implementation order

1. Finish Slice 1 before adding any provider HTTP code.
2. Finish Slice 2 before authoring the benchmark source.
3. Finish Slice 3 before attempting provider-backed live proof.
4. Finish Slice 4 only after the artifact exists or the environment blocker is
   confirmed.

## Proof warning

- Do not mark `OH-BGAP-05` done if only the fixture backend exists.
- Do not mark it done if the benchmark can pass from model memory.
- Do not mark it done if the trace shows workspace search instead of
  `search_live`.
- The benchmark is truthful only when Keeper or Scout reaches the answer
  through the real runtime tool path.
