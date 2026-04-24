# Live Search Contract Spike

This design note closes `OH-BGAP-04`.

It answers one question:

- what is the first truthful live-search surface OpenHive can expose to Scout
  and Keeper without confusing seeded local search with real web search

## Current Truth

- OpenHive already ships deterministic local workspace search through the
  builtin `workspace-search-basic` skill.
- That skill reads a bounded local corpus via
  `server/skills/_shared/workspace_search.py`.
- OpenHive also ships governed workspace file search for sandbox tasks through
  `server/hive/sandbox/workspace_files.py`.
- Neither Scout nor Keeper currently has a live-search tool in
  `server/hive/agent/tools/registry.py`.
- No current runtime path returns typed source provenance for internet search.

Files inspected for this spike:

- `server/skills/handlers/workspace-search-basic/SKILL.md`
- `server/skills/_shared/workspace_search.py`
- `server/hive/sandbox/workspace_files.py`
- `server/hive/agent/tools/registry.py`
- `docs/CAPABILITIES.md`

## Why Local Search Is Not Live Search

The existing local search surfaces prove:

- bounded lookup inside a seeded local corpus or governed workspace

They do not prove:

- retrieval from a live external source
- source freshness or retrieval timestamps
- provider attribution
- network-policy enforcement for an internet-facing tool

Calling the existing workspace search skill "web search" would overstate the
runtime.

## Decision

The first live-search surface should be a first-class tool with typed
provenance, backed by an adapter interface.

Do not route live search through ad hoc skill subprocesses.

Reasoning:

- result provenance must stay structured and auditable
- network use must be policy-controlled
- benchmark prompts need a deterministic contract even when provider freshness
  varies
- the same contract should support both fixture-backed tests and real provider
  proof

## Proposed Runtime Shape

1. add a search adapter abstraction under `server/hive/`
2. expose one tool in `server/hive/agent/tools/`
3. keep provider-specific HTTP code behind the adapter
4. allow fixture-backed adapters in tests without changing the tool schema

Suggested tool name:

- `search_live`

## Tool Contract

### Input

- `query`: non-empty string
- `max_results`: bounded integer, default 5, hard cap 10
- `search_context`: optional short string for operator intent
- `freshness`: optional hint such as `any`, `recent`, or `news`

### Output

- `provider`
- `query`
- `retrieved_at`
- `results`: ordered list of result objects

Each result object should include:

- `rank`
- `title`
- `url`
- `canonical_id`
- `snippet`
- `source_type`
- `published_at` when available

`canonical_id` is important because some providers may return redirected or
tracking-heavy URLs. The judge should validate against a stable identifier when
possible.

## Failure Semantics

The tool should fail loudly with typed states instead of returning vague empty
lists.

Recommended failure classes:

- `policy_blocked`
- `auth_missing`
- `provider_unavailable`
- `quota_exhausted`
- `timeout`
- `no_results`

The tool output should make it obvious when no search happened, so model memory
cannot silently substitute for retrieval.

## Deterministic Test Strategy

Contract tests should use a fixture-backed adapter that preserves the same
payload shape as the real provider.

That fixture path should validate:

- result ordering
- provenance field presence
- failure states
- no implicit fallback to LLM memory

Live provider proof should remain a separate lane gated by:

- explicit provider configuration
- explicit network policy
- saved benchmark artifacts

## Benchmark Rules

- No benchmark prompt should claim live-search coverage until the tool exists.
- Live-search benchmark prompts must explicitly require source-backed answers.
- Judges should verify that the tool trace includes `search_live` and that the
  final answer cites data that appeared in the tool payload.
- When the live provider is unavailable, mark the slice
  `blocked_by_environment` rather than weakening the contract.

## Implementation Map

- adapters: new search backends under `server/hive/`
- tools: one typed tool under `server/hive/agent/tools/`
- tests: fixture adapter tests plus tool contract tests
- evals: benchmark prompt and judge updates only after the runtime tool exists

## Explicitly Out Of Scope

- treating workspace search as live search
- raw network calls from skill scripts
- fuzzy benchmark judges that accept uncited memory answers
- multiple providers in the first implementation slice

## Exit Decision

- Approve one adapter-backed, provenance-rich `search_live` tool.
- Keep `OH-BGAP-05` blocked on runtime implementation and environment support.
- Keep any future live-proof claim explicit about provider, environment, and
  saved artifacts.
