# OH-BGAP-03 Implementation Checklist

Use this checklist with:

- `docs/issue-drafts/browser-execution-model-spike.md`
- `docs/issue-drafts/browser-tool-mvp-implementation-spec.md`
- `docs/issue-drafts/benchmark-surface-gap-closure-tickets.md`

This checklist is implementation-facing. It does not expand current product
truth by itself.

## Current truth to preserve

- OpenHive already has truthful local HTML inspection.
- OpenHive does not yet have truthful end-to-end browser automation for Keeper
  or Scout.
- Benchmark prompts must not imply unrestricted browsing or arbitrary external
  site automation before real runtime proof exists.

## Exit target for this checklist

- Keeper or Scout can complete one deterministic local browser-automation task
  through a real OpenHive-native tool path.
- The tool path is governed, typed, audited, and cleanup-safe.
- A live benchmark artifact under `.artifacts/evals/` proves the deterministic
  browser slice without overclaiming external browsing support.

## Phase 1 - Backend contract and runtime boundary

- [ ] Create a scenario-agnostic browser package under `server/hive/` such as
  `server/hive/browser/`.
- [ ] Add typed request/response models for:
  - `browser_open_session`
  - `browser_navigate`
  - `browser_wait_for`
  - `browser_snapshot`
  - `browser_interact`
  - `browser_close_session`
- [ ] Add typed failure codes:
  - `browser_policy_blocked`
  - `browser_session_not_found`
  - `browser_origin_not_allowed`
  - `browser_timeout`
  - `browser_element_ref_stale`
  - `browser_element_not_interactable`
  - `browser_runtime_unavailable`
- [ ] Implement a browser service boundary that keeps browser execution outside
  the long-running gateway/runtime process.
- [ ] Ensure the service boundary is fixture-testable without depending on live
  external websites.

Phase gate:

- [ ] Browser runtime code is scenario-agnostic and does not depend on Keeper- or
  Scout-specific prompt logic.

## Phase 2 - Tool layer and capability gating

- [ ] Add a new browser tool module under `server/hive/agent/tools/`.
- [ ] Register the browser tool family in `server/hive/agent/tools/registry.py`.
- [ ] Add conservative capability IDs in `docs/CAPABILITIES.md`, recommended:
  - `web.browser.session.manage`
  - `web.browser.page.read`
  - `web.browser.page.interact`
- [ ] Wire tool-to-capability bindings under the capability registry.
- [ ] Expose the browser surface only to the intended benchmarked role/profile.
- [ ] Ensure policy-blocked access fails with a typed error instead of silent
  omission or fallback.

Phase gate:

- [ ] The new browser tools are only available when the explicit capability/profile
  is enabled.

## Phase 3 - Snapshot-driven interaction model

- [ ] Implement `browser_snapshot` to return compact structured page state.
- [ ] Include stable `element_ref` values for actionable elements.
- [ ] Include enough metadata per element to support deterministic interaction:
  - role
  - name
  - text
  - enabled state
  - current form value when applicable
- [ ] Implement `browser_interact` so the benchmark path prefers `element_ref`
  over raw selectors.
- [ ] Require a fresh snapshot after navigation or meaningful DOM changes.
- [ ] Make stale element references fail loudly with a typed error.
- [ ] Keep selector fallback, if any, clearly documented as non-preferred.

Phase gate:

- [ ] A multi-step local fixture flow can be expressed as snapshot -> interact ->
  wait -> snapshot without relying on brittle selectors.

## Phase 4 - Audit, TTL, and cleanup

- [ ] Emit an audit/runtime event for every browser action.
- [ ] Include session id, action name, origin, and redacted target metadata in
  the audit record.
- [ ] Add explicit TTL handling for browser sessions.
- [ ] Close sessions on:
  - explicit `browser_close_session`
  - run failure
  - TTL expiry
- [ ] Ensure repeated runs do not leak browser sessions or keep agents active
  past idle recovery.

Phase gate:

- [ ] Repeated contract/integration tests prove browser sessions do not leak.

## Phase 5 - Deterministic fixture app

- [ ] Add a deterministic local fixture app under a repo-native eval path.
- [ ] Include at least:
  - one start page
  - one interactive form or button flow
  - one DOM-changing state transition
  - one second route or post-action page
- [ ] Keep fixture content impossible to prove with the existing local HTML
  reader alone.
- [ ] Add a helper to serve the fixture app locally for proof runs.
- [ ] Keep fixture startup and teardown compatible with existing eval flows.

Phase gate:

- [ ] The fixture app is deterministic and does not require external network
  access.

## Phase 6 - Tests

- [ ] Add unit/contract tests for browser request/response models.
- [ ] Add unit tests for failure-code mapping.
- [ ] Add integration tests for:
  - tool registration
  - capability gating
  - browser action audit events
  - session cleanup
- [ ] Extend `server/tests/test_runtime/test_eval_harness.py` only where needed
  to cover the browser benchmark plumbing.
- [ ] Add regression tests for repeated-run cleanup and idle-state recovery if
  browser work changes those paths.

Minimum validation commands for this phase:

- [ ] `cd server && .venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
- [ ] `cd server && .venv/bin/python -m pytest tests/test_agent/ -q`
- [ ] `cd server && uv run ruff check hive/ tests/`

Phase gate:

- [ ] Contract and integration coverage proves the browser tool family is typed,
  governed, and cleanup-safe.

## Phase 7 - Benchmark authoring

- [ ] Add one deterministic browser benchmark case under
  `evals/samples/benchmark-sources/`.
- [ ] Require the browser tool trace explicitly in the case contract.
- [ ] Ensure the case requires at least:
  - `browser_open_session`
  - `browser_snapshot`
  - `browser_interact`
  - one wait or navigation step
- [ ] Extend `scripts/evals/judges/tool_contract.py` only as needed to enforce
  the browser-tool trace.
- [ ] Update `evals/samples/README.md` to distinguish:
  - local HTML inspection
  - deterministic local browser automation
  - unrestricted or external browsing, still deferred

Phase gate:

- [ ] The benchmark fails when the browser tool trace is missing, even if the
  text answer looks plausible.

## Phase 8 - Live proof

- [ ] Run the deterministic browser benchmark through the normal repo-native
  live eval flow.
- [ ] Save artifacts under `.artifacts/evals/`.
- [ ] Confirm the run captures:
  - case output
  - trace detail with browser tools
  - `platform-health.json`
  - idle-state recovery evidence
- [ ] Record the exact artifact path in `.artifacts/benchmark-gap-closure-ledger.md`.
- [ ] Keep the proof claim narrow: deterministic local browser automation only.

Suggested proof command lane:

- [ ] `python3 scripts/evals/run_live_benchmark.py ...`

Phase gate:

- [ ] Mark `OH-BGAP-03` `live_proven` only after the saved artifact exists and
  the trace proves real browser-tool use.

## Docs and backlog wrap-up

- [ ] Update `docs/CAPABILITIES.md` with the final browser capability ids.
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

- [ ] Do not benchmark the existing HTML reader as if it were browser
  automation.
- [ ] Do not use Codex-native browsing as proof.
- [ ] Do not route browser automation through a generic skill subprocess.
- [ ] Do not claim unrestricted external browsing from a deterministic local
  fixture proof.

## Done checklist

- [ ] Source complete
- [ ] Targeted tests green
- [ ] Deterministic browser benchmark green
- [ ] Live proof artifact saved
- [ ] Docs updated without overclaiming
- [ ] Ledger updated with exact evidence
