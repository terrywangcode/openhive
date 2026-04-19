# Curated Starter Extensions Implementation Prompt

This file provides a copy-paste prompt for implementing the first closed-loop
starter extension module described in
`docs/curated-starter-extensions-spec.md`.

## Copy-Paste Prompt

```text
Read `AGENTS.md`, `LESSONS.md`, and the nearest scoped `AGENTS.md` files before
changing anything. Then implement the curated starter extension module defined
in `docs/curated-starter-extensions-spec.md` and shaped into issues by
`docs/issue-drafts/curated-starter-extensions.md`.

Goal:

Deliver one production-credible, closed-loop feature module that makes Keeper
and Scout more useful on general local document-reading tasks. The feature is
not complete until operators can install, enable, assign, use, disable, and
remove the starter extension through existing OpenHive surfaces, with green
tests at smoke, integration, E2E, and acceptance levels.

Do not stop at docs. Implement the real code and tests.

Required feature scope:

1. Add a built-in starter extension set:
   - `skill_pack.document.reader`
   - `bundle.document.assistant`
   - `blueprint.document.assistant`
2. Add built-in document reader skills for:
   - PDF
   - DOCX
   - XLSX
3. Make enabled+assigned `skill_pack` and `bundle` extensions materially update
   Keeper or Scout installed-skill config so the runtime can actually use them.
4. Extend capability discovery so it can recommend the document starter when
   the relevant skills are absent but the built-in extension exists.
5. Complete dashboard/API/operator validation for the full loop.

Implementation requirements:

- Keep the runtime scenario-agnostic.
- Reuse the existing Extension Hub and installed-skill governance model.
- Do not introduce a parallel hidden runtime activation system.
- Do not depend on live GitHub/network access at runtime or in tests.
- Use typed models and explicit failure paths.
- Keep public-repo docs in English.
- Put temporary debug artifacts under `.artifacts/`.

Suggested code areas to inspect and update:

- `server/hive/extensions/`
- `server/hive/gateway/api/extensions.py`
- `server/hive/agent/tools/system_tools.py`
- `server/hive/agent/tools/registry.py`
- `server/hive/skills/registry.py`
- `server/hive/governance/change_control.py`
- `server/hive/gateway/api/projects.py`
- `server/skills/`
- `extensions/builtin/`
- `packages/shared/`
- `web/src/`
- `web/e2e/`

Expected public-doc updates:

- keep `docs/curated-starter-extensions-spec.md` aligned with the actual code
- update `docs/release-acceptance-test-plan.md` if new durable validation rows
  are needed
- update `docs/e2e-test-checklist.md` if the operator manual flow changes

Minimum test work to add or update:

Backend integration:

- extension assignment -> Keeper installed skills
- extension assignment -> Scout installed skills
- bundle resolution into included skill packs
- disable/remove cleanup of derived skill activation
- capability discovery recommends starter extension before activation
- capability discovery prefers installed skills after activation
- document reader skill execution paths
- deny paths before activation and after disable/remove

API smoke:

- built-in starter catalog visibility
- install -> enable -> assign of the starter extension
- verification that Keeper config or Scout config changed as expected

Acceptance:

- one deterministic scenario covering:
  - catalog visible
  - install succeeds
  - enable succeeds
  - assign succeeds
  - derived skill assignment exists
  - target agent can use the skill
  - disable/remove revokes the runtime capability

Dashboard E2E:

- Extension Hub can show the starter extension
- operator can install/enable/assign it through supported flows
- the flow does not regress current Extension Hub coverage

If new Python document dependencies are required, add them in
`server/pyproject.toml`, keep the dependency set minimal, and validate through
real tests instead of stub-only coverage.

Validation gates you must run before finishing:

1. `cd server && .venv/bin/python -m pytest tests/test_gateway/test_api_extensions.py -q`
2. `cd server && .venv/bin/python -m pytest tests/test_agent/test_tools/test_capability_discovery.py -q`
3. `cd server && .venv/bin/python -m pytest tests/test_skills -q`
4. `cd server && .venv/bin/python -m pytest tests/test_acceptance -q`
5. `cd server && .venv/bin/python -m pytest tests/test_e2e/test_api_smoke.py -q -m integration`
6. `python3 scripts/validate.py quick`
7. `cd web && npm run test`
8. `cd web && npm run test:e2e`

If any command fails because the exact test target names need adjustment after
implementation, choose the narrowest equivalent command that still proves the
required layer and mention the exact command you ran.

Definition of done:

- feature code is implemented
- docs are aligned
- tests are added at the required levels
- the full activation loop is green
- final report lists files changed, tests run, and any residual follow-up work
  that is explicitly out of scope

Do not leave the feature half-wired. The output should be a usable, reviewable,
production-facing module, not only scaffolding.
```
