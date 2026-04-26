# OH-BGAP-05 Implementation Checklist

Use this checklist with:

- `docs/issue-drafts/live-search-contract-spike.md`
- `docs/issue-drafts/live-search-tool-mvp-implementation-spec.md`
- `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`

This checklist is implementation-facing. It does not expand current product
truth by itself.

## Current truth to preserve

- OpenHive already has truthful local workspace search.
- OpenHive does not yet have truthful live web search for Keeper or Scout.
- Benchmark prompts must not allow workspace search or model memory to stand in
  for live retrieval.

## Exit target for this checklist

- Keeper or Scout can call one real `search_live` tool through the OpenHive
  runtime.
- The tool returns typed provenance and typed failures.
- Deterministic contract tests and a provider-backed proof lane both exist.
- Live proof is saved under `.artifacts/evals/`, or the lane is explicitly
  marked `blocked_by_environment`.

## Phase 1 - Backend contract and provider abstraction

- [ ] Create a scenario-agnostic live-search package under `server/hive/` such
  as `server/hive/search/`.
- [ ] Add a provider abstraction such as `LiveSearchBackend`.
- [ ] Add typed request/response models for `search_live`.
- [ ] Normalize output fields:
  - `provider`
  - `query`
  - `retrieved_at`
  - `request_id`
  - `results`
- [ ] Normalize result fields:
  - `rank`
  - `title`
  - `url`
  - `canonical_id`
  - `snippet`
  - `source_type`
  - `published_at`
  - `domain`
- [ ] Add typed failure codes:
  - `search_policy_blocked`
  - `search_auth_missing`
  - `search_provider_unavailable`
  - `search_quota_exhausted`
  - `search_timeout`
  - `search_no_results`

Phase gate:

- [ ] The tool contract is provider-neutral and does not leak raw provider payload
  structure into agent-visible output.

## Phase 2 - Tool layer and capability gating

- [ ] Add a new live-search tool module under `server/hive/agent/tools/`.
- [ ] Register `search_live` in `server/hive/agent/tools/registry.py`.
- [ ] Add a conservative capability ID in `docs/CAPABILITIES.md`, recommended:
  - `web.search.live`
- [ ] Wire the tool-to-capability binding in the capability registry.
- [ ] Expose `search_live` only to the intended benchmarked role/profile.
- [ ] Ensure denied access returns a typed policy error, not a silent fallback.

Phase gate:

- [ ] The tool is only available when explicit capability/profile settings allow
  it.

## Phase 3 - Tavily-backed first provider

- [ ] Implement a Tavily-backed adapter behind the new provider abstraction.
- [ ] Map Tavily response fields into the normalized OpenHive schema.
- [ ] Normalize `canonical_id` deterministically.
- [ ] Handle optional provider freshness fields without making them mandatory
  when absent.
- [ ] Convert provider HTTP/auth/quota/time-limit failures into the typed
  OpenHive failure codes.

Phase gate:

- [ ] A provider-backed request either returns normalized results or a typed
  failure; it never silently degrades into an empty success path.

## Phase 4 - Secret and config handling

- [ ] Load provider credentials from env or gateway-managed secret material.
- [ ] Do not hardcode local secret file paths in runtime code.
- [ ] Keep operator-local convenience flows, such as reading `/tmp/tavily_key`,
  in wrapper instructions or helper scripts only.
- [ ] Ensure secrets do not appear in:
  - prompts
  - logs
  - test fixtures
  - saved artifacts
- [ ] Document the local proof setup using `TAVILY_API_KEY`.

Phase gate:

- [ ] Local proof can use operator-supplied credentials without changing repo
  truth or secret-boundary rules.

## Phase 5 - Deterministic fixture-backed contract lane

- [ ] Add a fixture-backed search adapter that implements the same normalized
  backend interface.
- [ ] Add a deterministic fixture dataset for:
  - ordered success results
  - no-results behavior
  - provider-unavailable behavior
  - timeout/quota/auth error mapping where practical
- [ ] Ensure the fixture lane preserves the exact normalized payload shape used
  by the live provider lane.
- [ ] Keep deterministic tests separate from provider-backed live proof claims.

Phase gate:

- [ ] Contract tests can run without network and still prove the exact `search_live`
  shape and failure semantics.

## Phase 6 - Tests

- [ ] Add unit/contract tests for request validation and normalized response
  fields.
- [ ] Add unit tests for Tavily response mapping.
- [ ] Add unit tests for all typed failure mappings.
- [ ] Add integration tests for:
  - tool registration
  - capability gating
  - trace persistence of normalized search results
- [ ] Extend `server/tests/test_runtime/test_eval_harness.py` only where needed
  for live-search benchmark plumbing.

Minimum validation commands for this phase:

- [ ] `cd server && .venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
- [ ] `cd server && .venv/bin/python -m pytest tests/test_agent/ -q`
- [ ] `cd server && uv run ruff check hive/ tests/`

Phase gate:

- [ ] Deterministic tests prove the tool contract and failure semantics without
  network access.

## Phase 7 - Benchmark authoring and judge enforcement

- [ ] Add one deterministic search benchmark case under
  `evals/samples/benchmark-sources/`.
- [ ] Require `search_live` explicitly in the case tool contract.
- [ ] Extend `scripts/evals/judges/tool_contract.py` only as needed so the case
  fails when `search_live` is absent.
- [ ] Ensure the final-answer check uses data that must appear in the tool
  payload.
- [ ] Update `evals/samples/README.md` to distinguish:
  - local workspace search
  - deterministic fixture-backed live-search contract tests
  - real provider-backed live search

Phase gate:

- [ ] A plausible answer with no `search_live` trace fails the benchmark.

## Phase 8 - Provider-backed local proof

- [ ] Run the provider-backed benchmark through the normal repo-native live eval
  flow.
- [ ] Export `TAVILY_API_KEY` from an operator-local source before the run.
- [ ] Save artifacts under `.artifacts/evals/`.
- [ ] Confirm the saved run captures:
  - benchmark output
  - trace detail showing `search_live`
  - `platform-health.json`
  - idle-state recovery evidence
- [ ] Record the exact artifact path in `.artifacts/benchmark-gap-closure-ledger.md`.
- [ ] If provider/network access is unavailable, mark the item
  `blocked_by_environment` instead of weakening the benchmark or switching to
  workspace search.

Suggested local proof pattern:

- [ ] `export TAVILY_API_KEY=\"$(cat /tmp/tavily_key)\"`
- [ ] `python3 scripts/evals/run_live_benchmark.py ...`

Phase gate:

- [ ] Mark `OH-BGAP-05` `live_proven` only if the saved artifact contains a real
  provider-backed `search_live` trace.

## Docs and backlog wrap-up

- [ ] Update `docs/CAPABILITIES.md` with the final live-search capability id.
- [ ] Update `evals/samples/README.md` with the exact benchmark truth wording.
- [ ] Update `.artifacts/benchmark-gap-closure-ledger.md` with:
  - ticket id
  - status
  - proof level
  - commands run
  - artifact paths
  - next reachable slice
- [ ] Update `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md` if
  scope or acceptance wording changed during implementation.

## Do not do

- [ ] Do not benchmark `workspace-search-basic` as if it were live web search.
- [ ] Do not let model memory satisfy the benchmark contract.
- [ ] Do not expose Tavily MCP itself as the benchmark surface.
- [ ] Do not claim live proof from a fixture-backed adapter.

## Done checklist

- [ ] Source complete
- [ ] Deterministic contract tests green
- [ ] Benchmark trace enforcement green
- [ ] Provider-backed proof saved or explicitly environment-blocked
- [ ] Docs updated without overclaiming
- [ ] Ledger updated with exact evidence
