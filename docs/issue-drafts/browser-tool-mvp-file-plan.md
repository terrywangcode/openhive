# OH-BGAP-03 File-By-File Implementation Plan

Use this plan with:

- `docs/issue-drafts/browser-execution-model-spike.md`
- `docs/issue-drafts/browser-tool-mvp-implementation-spec.md`
- `docs/issue-drafts/browser-tool-mvp-implementation-checklist.md`

This plan is intentionally narrow. It names the smallest file set that should
be sufficient to ship a truthful deterministic browser MVP benchmark without
pretending OpenHive already supports unrestricted external browsing.

## Implementation stance

- Preferred first pass:
  - a governed OpenHive-native browser service under `server/hive/browser/`
  - a real Playwright-backed browser subprocess/runtime behind that service
  - browser tools exposed directly to Keeper or Scout through the existing tool
    registry
- Explicit defer for the first benchmarkable slice:
  - no dashboard UI work
  - no K8s-only browser runtime work
  - no generic sandbox dev-task wrapper for browser use
  - no external-site benchmark claims

## Required target modules

### 1. New backend package: `server/hive/browser/`

- `server/hive/browser/__init__.py`
  - export the stable browser service entrypoints and types
  - keep imports shallow so tests can patch specific internals

- `server/hive/browser/types.py`
  - define typed request/response models for:
    - `browser_open_session`
    - `browser_navigate`
    - `browser_wait_for`
    - `browser_snapshot`
    - `browser_interact`
    - `browser_close_session`
  - define the structured snapshot payload and `element_ref` shape

- `server/hive/browser/errors.py`
  - define typed browser runtime errors and stable failure-code mapping

- `server/hive/browser/service.py`
  - own session lifecycle, TTL, cleanup, and audit-friendly action routing
  - keep it scenario-agnostic and tool-agnostic
  - expose the API the tool layer will call

- `server/hive/browser/playwright_backend.py`
  - implement the concrete browser backend using Playwright
  - translate Playwright/browser events into OpenHive browser types
  - keep raw Playwright details out of the tool layer

Why this package is required:

- it gives OpenHive a real runtime surface instead of hiding browser execution
  inside skill scripts or eval-only helpers

### 2. Tool integration: `server/hive/agent/tools/`

- `server/hive/agent/tools/browser_tools.py` (new)
  - define the six browser tools with `@register_tool`
  - parse typed input and route to `hive.browser.service`
  - return concise serializable outputs suitable for the model loop

- `server/hive/agent/tools/__init__.py`
  - import `browser_tools` so decorators register the new tools

- `server/hive/agent/config.py`
  - add browser tool names to the intended role config
  - recommended first target: Keeper only for the first deterministic proof
  - optionally gate Scout later once the first proof is stable

- `server/hive/agent/tools/registry.py`
  - add the browser tools to the role-visible core tool set if they are not
    kept purely config-driven
  - ensure the service dependency is injected cleanly
  - keep browser audit behavior aligned with existing tool registry patterns

Why these files are required:

- they are the real Keeper/Scout entrypoint for benchmarkable tool use

### 3. Capability wiring

- `server/hive/capabilities/registry.py`
  - register the browser capability ids:
    - `web.browser.session.manage`
    - `web.browser.page.read`
    - `web.browser.page.interact`

- `server/hive/capabilities/bindings.py`
  - map the browser tool names to those capability ids

- `docs/CAPABILITIES.md`
  - document the stable capability ids and their scope

Why these files are required:

- the browser surface is a stronger governed capability than existing local
  HTML inspection and should be explicit in capability metadata

### 4. Deterministic eval fixture and benchmark plumbing

- `evals/samples/browser-fixtures/app/index.html` (new)
  - start page for the deterministic browser flow

- `evals/samples/browser-fixtures/app/review.html` (new)
  - second route or post-interaction target page

- `evals/samples/browser-fixtures/app/app.js` (new)
  - deterministic DOM-changing behavior used by the benchmark

- `scripts/evals/materialize_browser_fixtures.py` (new)
  - copy versioned browser fixtures into `.artifacts/` or another runtime-safe
    location for live proof

- `scripts/evals/serve_browser_fixtures.py` (new)
  - run a repo-native local HTTP host for the deterministic fixture app

- `evals/samples/benchmark-sources/keeper-web-browser-tool-use.jsonl` (new)
  - define the first browser benchmark source case
  - keep it separate from the existing local-HTML benchmark sources

- `scripts/evals/judges/tool_contract.py`
  - extend required-tool validation for the browser tool family
  - do not weaken existing contracts

- `scripts/evals/run_live_benchmark.py`
  - materialize and/or point to the browser fixture host when the browser pack
    is run
  - preserve the existing idle-state proof flow

- `evals/samples/README.md`
  - document the exact truth boundary:
    - local HTML inspection
    - deterministic local browser automation
    - unrestricted external browsing still deferred

Why these files are required:

- they create the first truthful browser proof lane without relying on arbitrary
  internet targets

## Required test files

### New tests

- `server/tests/test_browser/test_service.py`
  - session lifecycle
  - TTL cleanup
  - stale session failures

- `server/tests/test_browser/test_playwright_backend.py`
  - backend mapping from Playwright state into OpenHive browser types
  - stale element ref behavior
  - timeout and origin-blocked behavior

- `server/tests/test_agent/test_tools/test_browser_tools.py`
  - tool schema
  - tool-to-service routing
  - role gating at the tool layer

### Existing tests to update

- `server/tests/test_agent/test_config.py`
  - tool lists for the target role

- `server/tests/test_agent/test_tools/test_tool_registry_audit.py`
  - browser action audit coverage

- `server/tests/test_capabilities/test_bindings.py`
  - browser tool capability bindings

- `server/tests/test_capabilities/test_registry.py`
  - browser capability metadata

- `server/tests/test_runtime/test_eval_harness.py`
  - fixture materialization
  - browser benchmark source generation
  - tool-contract enforcement for the browser case

## Files explicitly not required for the first pass

- `server/hive/container/`
  - do not widen the MVP into K8s/runtime image work before the local
    deterministic proof exists

- `server/hive/sandbox/`
  - do not force browser automation through the dev-task sandbox path just to
    reuse an existing execution lane

- `web/`
  - no dashboard work is required to pass the benchmark

## Recommended commit slices

### Slice 1 - Browser contract and capability skeleton

Suggested files:

- `server/hive/browser/__init__.py`
- `server/hive/browser/types.py`
- `server/hive/browser/errors.py`
- `server/hive/capabilities/registry.py`
- `server/hive/capabilities/bindings.py`
- `docs/CAPABILITIES.md`
- `server/tests/test_capabilities/test_bindings.py`
- `server/tests/test_capabilities/test_registry.py`

Suggested commit message:

- `Add browser capability contract skeleton`

Suggested validation:

- `cd server && .venv/bin/python -m pytest tests/test_capabilities/test_bindings.py tests/test_capabilities/test_registry.py -q`
- `cd server && uv run ruff check hive/ tests/`

### Slice 2 - Browser service and tool wiring

Suggested files:

- `server/hive/browser/service.py`
- `server/hive/browser/playwright_backend.py`
- `server/hive/agent/tools/browser_tools.py`
- `server/hive/agent/tools/__init__.py`
- `server/hive/agent/config.py`
- `server/hive/agent/tools/registry.py`
- `server/tests/test_browser/test_service.py`
- `server/tests/test_browser/test_playwright_backend.py`
- `server/tests/test_agent/test_tools/test_browser_tools.py`
- `server/tests/test_agent/test_config.py`
- `server/tests/test_agent/test_tools/test_tool_registry_audit.py`

Suggested commit message:

- `Implement governed browser tools for Keeper`

Suggested validation:

- `cd server && .venv/bin/python -m pytest tests/test_browser/ tests/test_agent/test_tools/test_browser_tools.py tests/test_agent/test_config.py tests/test_agent/test_tools/test_tool_registry_audit.py -q`
- `cd server && uv run ruff check hive/ tests/`

### Slice 3 - Deterministic fixture app and benchmark case

Suggested files:

- `evals/samples/browser-fixtures/app/index.html`
- `evals/samples/browser-fixtures/app/review.html`
- `evals/samples/browser-fixtures/app/app.js`
- `scripts/evals/materialize_browser_fixtures.py`
- `scripts/evals/serve_browser_fixtures.py`
- `evals/samples/benchmark-sources/keeper-web-browser-tool-use.jsonl`
- `scripts/evals/judges/tool_contract.py`
- `server/tests/test_runtime/test_eval_harness.py`

Suggested commit message:

- `Add deterministic browser benchmark fixture and judge`

Suggested validation:

- `cd server && .venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
- `cd server && uv run ruff check ../scripts/evals/*.py ../scripts/evals/runners/*.py ../scripts/evals/judges/*.py tests/test_runtime/test_eval_harness.py`

### Slice 4 - Live-proof plumbing and docs

Suggested files:

- `scripts/evals/run_live_benchmark.py`
- `evals/samples/README.md`
- `.artifacts/benchmark-gap-closure-ledger.md`

Suggested commit message:

- `Document and prove deterministic browser benchmark`

Suggested validation:

- `python3 scripts/evals/run_live_benchmark.py ...`
- save the exact artifact path under `.artifacts/evals/`

## Recommended implementation order

1. Finish Slice 1 before any Playwright/browser process code.
2. Finish Slice 2 before adding any benchmark source file.
3. Finish Slice 3 before attempting live proof.
4. Finish Slice 4 only after the live artifact exists.

## Proof warning

- Do not mark `OH-BGAP-03` done if only the fixture host and judge exist.
- Do not mark it done if the browser behavior runs only in Codex or only in a
  one-off script.
- The benchmark is truthful only when Keeper or Scout reaches the result
  through the real runtime tool path.
