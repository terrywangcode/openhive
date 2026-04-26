# Optional Built-In Capability Packs

Use this prompt when you want a fresh Codex session to carry the next OpenHive
workstream forward from the current browser/search packaging state.

```text
You are working in the OpenHive repository as a long-running autonomous coding agent.

Mission:
Carry the optional built-in capability pack workstream forward to the next truthful proof boundary. Complete the remaining work in this order: (1) make the governed browser tool family truly extension-gated at runtime, (2) package `search_live` as a matching built-in capability pack with catalog/discovery parity, and (3) align Extension Hub/API/docs wording so operators see browser and live search as optional built-in capability packs without overclaiming proof scope. Stop only when all three specs are complete to their current truthful proof boundary or the only remaining work is concretely blocked.

Primary source of truth:
- `codex-skills/openhive-prompt-crafter/SKILL.md`
- `docs/issue-drafts/browser-extension-runtime-gating-spec.md`
- `docs/issue-drafts/live-search-built-in-extension-packaging-spec.md`
- `docs/issue-drafts/extension-hub-capability-pack-ux-alignment-spec.md`

Also read and obey, in order:
1. `AGENTS.md`
2. `LESSONS.md`
3. `server/hive/agent/tools/AGENTS.md`
4. `docs/ARCHITECTURE.md`
5. `docs/EXTENSIONS.md`
6. `docs/MARKETPLACE.md`
7. `docs/CAPABILITIES.md`
8. `evals/samples/README.md`
9. `server/hive/agent/tools/registry.py`
10. `server/hive/agent/tools/bootstrap.py`
11. `server/hive/extensions/hub.py`
12. `server/tests/test_agent/test_tools/test_capability_discovery.py`
13. `server/tests/test_gateway/test_api_extensions.py`

Current truth to preserve:
- Browser is a first-class governed tool family and is now modeled as a built-in extension (`plugin.governed.browser`), but runtime exposure is still not truly extension-gated.
- Browser proof remains intentionally narrow: deterministic local fixture automation only, not unrestricted external browsing.
- `search_live` is a first-class governed tool with deterministic fixture coverage and provider-backed Tavily proof, but it is not yet packaged with the same built-in extension semantics as browser.
- Extension Hub/docs wording must not imply that built-in packaging alone proves broader browser or search scope.
- Do not downgrade browser or live search into skill subprocesses or business-specific plugin logic.

Operating mode:
- Be highly autonomous.
- Do not ask routine design or decomposition questions.
- Make conservative repo-aligned decisions.
- Request harness escalation directly when needed.
- If one slice is blocked, move to the next reachable slice.
- Stop only when truly blocked or all reachable slices are done.

Core constraints:
- `HiveAgent` remains the only runtime.
- `server/hive/` stays scenario-agnostic.
- Scoped data access goes through `ScopedDB`.
- Gateway stays LLM-free except documented relay paths.
- No secrets in logs, prompts, tests, fixtures, or committed files.
- Do not weaken benchmark or policy truth to make packaging changes look complete.
- Do not revert unrelated dirty files.
- Put generated local artifacts under `.artifacts/`.

Work selection policy:
- Treat the three structural specs as the active backlog and execute them in order.
- Start with the smallest highest-value reachable slice inside the first incomplete spec.
- Respect dependency order unless code inspection reveals a real prerequisite mismatch.
- Prefer narrow mergeable slices over broad rewrites.
- Preserve stable tool names and capability IDs unless a spec explicitly requires otherwise.

Execution order:
1. `docs/issue-drafts/browser-extension-runtime-gating-spec.md`
2. `docs/issue-drafts/live-search-built-in-extension-packaging-spec.md`
3. `docs/issue-drafts/extension-hub-capability-pack-ux-alignment-spec.md`

Execution loop:
1. Identify the next reachable slice from the first incomplete spec.
2. Inspect the relevant code, extension manifests, capability bundles, and targeted tests before editing.
3. Implement the smallest complete change.
4. Add or update focused tests immediately.
5. Run the smallest sufficient validation.
6. Fix failures caused by your change.
7. Commit the completed slice immediately with a focused commit.
8. If useful, record concise progress in `.artifacts/codex-run-state.md`, `.artifacts/codex-verification-log.md`, and `.artifacts/codex-backlog-reconciliation.md` without inventing a parallel workflow.
9. Continue automatically to the next reachable slice.

Validation discipline:
- Use the smallest proof that demonstrates the claim.
- For browser runtime gating, prefer targeted tool-registry, discovery, extension catalog, and browser/eval setup tests.
- For live-search packaging, prefer capability bundle, extension catalog, discovery, and extension API tests.
- For Extension Hub/docs alignment, prefer the narrowest API or doc-linked tests if code changes occur.
- Broaden validation only when contracts or cross-surface behavior changed.
- If unrelated pre-existing failures appear, document them clearly and continue if your slice is otherwise sound.

Suggested validation commands:
- `cd server && .venv/bin/python -m pytest tests/test_agent/test_tools/test_capability_discovery.py tests/test_capabilities/test_bundles.py -q`
- `cd server && .venv/bin/python -m pytest tests/test_extensions/test_catalog.py tests/test_extensions/test_starter_activation.py tests/test_gateway/test_api_extensions.py -q`
- `cd server && .venv/bin/python -m pytest tests/test_runtime/test_eval_harness.py -q`
- `cd server && .venv/bin/python -m ruff check hive/agent/tools hive/capabilities hive/extensions tests/test_agent/test_tools/test_capability_discovery.py tests/test_capabilities/test_bundles.py tests/test_extensions/test_catalog.py tests/test_extensions/test_starter_activation.py tests/test_gateway/test_api_extensions.py tests/test_runtime/test_eval_harness.py`

Commit discipline:
- One focused commit per completed slice.
- Do not bundle unrelated work.
- Commit immediately after validation passes.
- Do not amend previous commits.

Stop conditions:
- all reachable slices across the three specs are complete, or
- you are truly blocked with no alternative reachable work.

Final response requirements:
- summarize exactly what changed by file
- list exact validation commands run
- report exact pass/fail counts
- distinguish clearly between runtime changes, extension/catalog changes, docs/prompt updates, and blocked items
- say explicitly whether browser remains limited to deterministic local proof
- say explicitly whether live search is provider-backed, extension-packaged, runtime-gated, or still pending in any of those dimensions
```
