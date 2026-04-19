# OpenHive Curated Starter Extensions Spec

## Purpose

This spec defines a first closed-loop implementation slice for improving the
out-of-the-box usefulness of Keeper and Scout without turning the core runtime
into a dumping ground for arbitrary third-party skills.

The immediate product goal is:

- operators can enable a small first-party starter set through the existing
  Extension Hub
- assignment of that starter set has a real runtime effect on Keeper or Scout
- agents can surface starter-extension recommendations when they lack a needed
  capability
- the full flow is testable without depending on live external registries

This spec is intentionally narrower than "full marketplace ingestion of all
upstream skills." It focuses on one credible, production-facing module that can
ship as a complete loop.

## Current Shipped Slice

The current implementation ships the first closed-loop starter-extension module
for local document reading:

- built-in manifests:
  - `skill_pack.document.reader`
  - `bundle.document.assistant`
  - `blueprint.document.assistant`
- built-in skills:
  - `document-reader-pdf`
  - `document-reader-docx`
  - `document-reader-xlsx`
- real activation path:
  - project assignment materializes extension-managed installed skills into the
    project Keeper config
  - agent assignment materializes extension-managed installed skills into the
    target Scout config
  - disable or remove revokes the derived runtime activation
- model-facing discovery:
  - capability discovery can recommend the starter extension before activation
  - after activation it prefers the installed skills instead of repeating the
    install recommendation
- operator-facing proof:
  - the Extension Hub lists the starter entries
  - the detail flow supports install, enable, and assignment for the starter
    skill pack and bundle
  - the dashboard E2E flow shows the resulting installed skills for the chosen
    Keeper or Scout target

Related docs:

- `docs/ARCHITECTURE.md`
- `docs/EXTENSIONS.md`
- `docs/MARKETPLACE.md`
- `docs/MARKETPLACE-API.md`
- `docs/release-acceptance-test-plan.md`
- `docs/e2e-test-checklist.md`

## Problem

Keeper and Scout currently feel underpowered on basic operator tasks because:

- the shipped built-in skill set is narrow and scenario-oriented
- the Extension Hub can list, install, enable, and assign extensions, but the
  runtime effect of a `skill_pack` assignment is not yet closed end to end
- capability discovery can find optional tools and installed skills, but it
  does not yet help the model discover installable starter extensions when the
  current surface is insufficient
- OpenHive has extension contracts and marketplace layers, but not yet a
  first-party general-purpose starter module that turns those contracts into a
  visible user win

## Design Goals

- ship one small first-party starter module that materially improves general
  question-answering and workspace reading tasks
- keep the runtime scenario-agnostic and governed
- avoid live runtime dependency on GitHub-hosted upstream skill repositories
- reuse existing Extension Hub, skill registry, and installed-skill governance
  surfaces instead of adding a parallel activation path
- preserve typed APIs, auditable mutations, and deterministic local tests

## Non-Goals

This slice does not require:

- live syncing from `anthropics/skills` or `openai/skills` at runtime
- arbitrary execution of remote skill code inside Keeper or Scout
- a new marketplace source type beyond the current built-in / community /
  private / local-upload model
- broad starter packs for design, deployment, browser automation, or media
  generation

Those remain valid follow-up directions, but they are not needed to close the
first useful loop.

## Product Decision

OpenHive should ship a two-tier answer to the "more general skills" problem:

### Tier 1 - Built-in starter set

Ship a small first-party starter set directly in this repo. This is the only
slice required by this spec.

First module:

- `skill_pack.document.reader`
- `bundle.document.assistant`
- `blueprint.document.assistant`

The built-in starter set should be derived from the same kinds of use cases
covered by upstream generic skill repos, but it must be adapted into OpenHive's
own contracts, manifests, security rules, and test surfaces.

### Tier 2 - Official curated marketplace follow-up

Heavier or more dependency-rich capabilities should eventually live in an
official curated marketplace source. That follow-up is intentionally outside the
first implementation slice because it adds release, sync, and trust-boundary
complexity that is not required to solve the immediate UX problem.

## Supported First Starter Module

The first starter module is a document-assistant path for common operator
questions about local files.

### Extension IDs

- `skill_pack.document.reader`
- `bundle.document.assistant`
- `blueprint.document.assistant`

### Skill names

The first built-in skill pack should provide:

- `document-reader-pdf`
- `document-reader-docx`
- `document-reader-xlsx`

An optional routing helper may be added if the implementation proves that one
shared wrapper is cleaner:

- `document-reader-router`

The core requirement is not the exact file layout; it is that the pack exposes
stable skill names and those skills can run under existing installed-skill
governance.

### Compatible agent roles

The new starter skills should declare:

- `compatible_agent_roles: ["keeper", "scout"]`

This keeps the skill-governance model aligned with the current unified
direction:

- project-level assignment activates Keeper
- agent-level assignment activates a specific Scout

## Runtime Activation Contract

This is the key closure point for the entire module.

### Rule 1 - `skill_pack` assignment must have runtime effect

When an enabled `skill_pack` extension is assigned:

- `assignment_type = "project"` means install the pack's `skill_names` into the
  Keeper config for that project
- `assignment_type = "agent"` means install the pack's `skill_names` into the
  target Scout config

The runtime should not rely on a separate hidden "effective extensions" lookup
at tool execution time for this first slice. Instead, the assignment should
materialize into the same installed-skill config shape that Keeper and Scout
already use.

That keeps the model auditable and avoids a second, harder-to-debug runtime
permission path.

### Rule 2 - `bundle` assignment must resolve included `skill_pack` members

For the first slice, `bundle.document.assistant` may include only
`skill_pack.document.reader`, but the assignment service should already treat
bundle assignment as a recursive resolution of included extensions. If the
included extension is a `skill_pack`, its `skill_names` are materialized using
the same target rules above.

### Rule 3 - disabling or removing an extension must disable its derived
assignments

If an assigned starter extension is disabled or removed:

- extension assignment rows must be disabled as they are today
- derived installed-skill entries created from that assignment must be removed
  or marked inactive through the same auditable mutation path

The runtime must not continue to expose starter skills after the extension is
effectively turned off.

### Rule 4 - extension-managed skill installs need provenance

Materialized skill installs created by extension activation should include
durable provenance metadata in config or audit payloads sufficient to tell:

- the source extension ID
- assigned version
- whether the mutation came from project or agent assignment

The exact storage shape may be minimal in the first slice, but the code should
not make provenance impossible.

## Capability Discovery Contract

The first starter module also needs a model-facing recommendation path.

### Current gap

`discover_capabilities` can currently search optional tools and installed
skills, but it does not help the model when the required ability exists as an
installable starter extension that is visible in the local Extension Hub but not
yet assigned.

### Required behavior

Extend capability discovery so it can return starter-extension recommendations
when:

- the query matches a known capability bundle or starter extension
- the extension is discoverable in the local built-in catalog
- the target role does not already have the needed installed skills

The response should remain structured and conservative. The model should learn:

- what extension or bundle likely solves the problem
- whether it is already installed / enabled / assigned
- which next action is appropriate

Recommended response additions:

- `matched_extensions`
- `recommended_assignment_type`
- `activation_state`

The first slice does not require automatic self-install by the agent. It
requires enough structured guidance for the model or dashboard to suggest the
next step correctly.

## Extension Hub And API Behavior

This slice should reuse the current local marketplace API surface.

### Existing surfaces to reuse

- `GET /api/extensions/catalog`
- `GET /api/extensions/installed`
- `POST /api/extensions/install`
- `POST /api/extensions/{extension_id}/enable`
- `POST /api/extensions/assign`
- `GET /api/projects/{project_id}/skills/catalog`

### Required new behavior

When a starter extension is assigned through `/api/extensions/assign`:

- the API must validate install and enable state as it does today
- the service must materialize derived installed-skill entries into the Keeper
  or Scout config
- the response and audit trail must make it clear that activation succeeded

This should be implemented in backend service code, not as a dashboard-only
multi-call macro.

## Built-In Manifest Layout

Add new built-in manifests under `extensions/builtin/`:

- `extensions/builtin/skill-pack-document-reader/extension.yaml`
- `extensions/builtin/bundle-document-assistant/extension.yaml`
- `extensions/builtin/blueprint-document-assistant/extension.yaml`

Recommended starter capability bundle:

- `bundle.document_reader`

Recommended capability IDs:

- `workspace.file.read`
- `workspace.task.manage`
- `workspace.command.exec`

If the implementation can support bounded document parsing without shell
execution, it may omit `workspace.command.exec`; otherwise the capability list
should reflect the true runtime path.

## Skill Implementation Contract

The starter skills should live under `server/skills/` and remain compliant with
the current skill engine rules:

- stateless subprocess execution
- stdin/stdout JSON protocol
- no direct DB access
- no direct credential handling

The shipped implementation keeps the first slice dependency-light and uses
focused built-in parsers from the Python standard library for the deterministic
PDF, DOCX, and XLSX coverage in this repo. Future revisions may swap in
specialized libraries such as `pypdf`, `python-docx`, or `openpyxl` if the
added fidelity is worth the dependency cost.

The current implementation remains read-only. Editing or generating document
formats is out of scope.

## Dashboard Expectations

The dashboard needs only a focused first slice:

- the existing Extension Hub must show the new starter entries
- extension detail or list cards should clearly label them as built-in starter
  extensions
- project or agent assignment should be visible through existing Extension Hub
  flows
- optional: show a "recommended for general file questions" badge

This spec does not require a new dedicated "starter packs" page.

## Audit And Observability

The module is not closed-loop unless operators can observe what happened.

Minimum required audit behavior:

- extension install event
- extension enable event
- extension assignment event
- derived skill-install mutation event or included assignment payload

Minimum operator-visible evidence:

- installed starter extension appears in `GET /api/extensions/installed`
- assignment row appears in extension assignment storage
- Keeper or Scout config shows the derived installed-skill entry
- runtime execution succeeds only after activation

## Validation Matrix

The implementation is not complete until all of these test levels exist.

### Smoke

- API smoke covers starter extension catalog visibility
- API smoke covers install -> enable -> assign for the document starter
- API smoke confirms project assignment updates Keeper config
- API smoke confirms disabling the starter extension removes the derived Keeper
  activation

### Integration

- extension service tests cover bundle-to-skill-pack resolution
- project assignment installs starter skills into Keeper config
- agent assignment installs starter skills into Scout config
- disabling or removing the extension removes derived runtime activation
- capability discovery returns starter extension recommendations when the
  relevant skills are absent
- document reader skills run successfully after installation
- uninstalled or disabled starter skills remain blocked

### E2E

- dashboard Extension Hub can install, enable, and assign the starter
  extension to a project or Scout
- the dashboard detail flow shows the resulting installed document-reader
  skills for the selected target
- Keeper or Scout can then answer a document-reading task through the activated
  skill path

### Acceptance

- one deterministic acceptance scenario proves:
  - catalog entry is visible
  - install, enable, and assign succeed
  - derived skill assignment exists
  - the target agent can execute the skill
  - the same request is denied before activation and after disable/remove

## Suggested Test Surfaces

Backend:

- `server/tests/test_gateway/test_api_extensions.py`
- `server/tests/test_gateway/test_api_projects.py`
- `server/tests/test_agent/test_tools/test_capability_discovery.py`
- new `server/tests/test_extensions/test_starter_activation.py`
- new `server/tests/test_skills/test_document_reader_skills.py`
- `server/tests/test_acceptance/test_scenario_skill_lifecycle.py` or a new
  dedicated starter-extension acceptance test
- `server/tests/test_e2e/test_api_smoke.py`

Frontend:

- `web/e2e/extensions.spec.ts`
- relevant unit tests under `web/src/lib/` or `web/src/app/`

Repo-level:

- `python3 scripts/validate.py quick`

## Implementation Constraints

- keep all public docs in `docs/`
- keep screenshots, captured payloads, and temporary investigation notes under
  `.artifacts/`
- do not introduce a separate extension-runtime model just for starter packs
- do not make the feature depend on live network access to GitHub during normal
  runtime or automated tests
- do not bypass existing installed-skill governance to make starter skills
  appear "magically" available

## Success Definition

This feature is successful only when a maintainer can:

1. open the Extension Hub
2. install the document starter extension
3. enable it
4. assign it to a project or Scout
5. verify that Keeper or Scout received the derived installed skills
6. ask the target agent to read a local PDF, DOCX, or XLSX file
7. observe a real skill-backed answer
8. disable or remove the extension and verify the runtime capability goes away

That is the minimum "closed loop" this spec requires.
