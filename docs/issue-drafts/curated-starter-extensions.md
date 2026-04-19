# Curated Starter Extensions

This document turns the curated-starter design into issue-ready implementation
slices for the main `openhive` repository.

Use it together with:

- `docs/curated-starter-extensions-spec.md`
- `docs/EXTENSIONS.md`
- `docs/MARKETPLACE.md`
- `docs/release-acceptance-test-plan.md`

## OH-CS-01 - Add built-in document starter manifests and skills

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:extensions`
  - `area:skills`
  - `type:feature`
  - `P1`

Summary:

Add the first built-in starter extension set for common local document-reading
tasks.

Problem:

- OpenHive ships scenario-oriented starter extensions but not a broadly useful
  general-purpose file-reading starter path
- Keeper and Scout therefore feel weak on basic file-question tasks even though
  OpenHive already has an extension and skill model that should support this

Scope:

- add built-in manifests for:
  - `skill_pack.document.reader`
  - `bundle.document.assistant`
  - `blueprint.document.assistant`
- add built-in skill implementations for PDF, DOCX, and XLSX reading
- add any needed metadata such as `compatible_agent_roles`
- add or update capability bundle metadata for document-reader recommendation

Acceptance criteria:

- the new starter entries appear in the built-in extension catalog
- the skill pack declares stable `skill_names`
- the document reader skills run successfully through the normal skill runtime
- Keeper and Scout compatibility is enforced through metadata
- integration tests cover manifest parsing and skill execution

Depends on:

- none

Blocks:

- OH-CS-02
- OH-CS-03

## OH-CS-02 - Materialize assigned starter extensions into installed skills

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:extensions`
  - `area:policy`
  - `type:feature`
  - `P0`

Summary:

Make `skill_pack` and `bundle` assignment in the Extension Hub produce a real
runtime activation effect for Keeper and Scout.

Problem:

- extension install / enable / assign exists, but `skill_pack` assignment is
  not yet a full runtime activation path
- without derived installed-skill entries, the Extension Hub looks functional
  while the target agent still cannot actually use the skill pack

Scope:

- implement assignment-time resolution of `skill_pack` and `bundle` manifests
- for `assignment_type = "project"`, materialize derived installed skills into
  Keeper config
- for `assignment_type = "agent"`, materialize derived installed skills into
  the target Scout config
- disable or remove derived installed skills when the parent extension is
  disabled or removed
- preserve enough provenance to identify extension-managed skill installs

Acceptance criteria:

- assigning `skill_pack.document.reader` to a project adds its skills to Keeper
- assigning the same pack to an agent adds its skills to the target Scout
- assigning `bundle.document.assistant` resolves included extensions correctly
- disabling or removing the extension removes the derived runtime activation
- API, config, and audit behavior are covered by backend tests

Depends on:

- OH-CS-01

Blocks:

- OH-CS-03
- OH-CS-04

## OH-CS-03 - Extend capability discovery with starter-extension recommendations

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:agent-runtime`
  - `area:extensions`
  - `type:feature`
  - `P1`

Summary:

Teach the runtime to recommend installable starter extensions when current
tools and installed skills are insufficient.

Problem:

- `discover_capabilities` can find optional tools and installed skills, but it
  cannot point the model toward a built-in starter extension that would solve
  the task
- this makes the agent fail "silently dumb" instead of steering the operator
  toward activation

Scope:

- extend discovery ranking to consider starter capability bundles and built-in
  starter extensions
- return structured extension recommendations with activation state
- keep tool output conservative and typed
- add ranking keywords for document-reader starter cases

Acceptance criteria:

- a file-question query returns the document starter extension when the target
  skills are absent
- once the starter is assigned, discovery prefers installed skills instead of
  install recommendations
- tests cover both recommend-before-activation and run-after-activation paths

Depends on:

- OH-CS-01
- OH-CS-02

Blocks:

- OH-CS-04

## OH-CS-04 - Ship dashboard flow and full validation for starter activation

- Repo: `openhive`
- Labels:
  - `frontend`
  - `backend`
  - `area:extensions`
  - `area:dashboard`
  - `type:feature`
  - `P1`

Summary:

Complete the first operator-facing closed loop for starter extension install,
assignment, and agent usage.

Problem:

- without dashboard proof and full validation, the starter module is still a
  partial backend feature

Scope:

- expose starter-extension metadata cleanly in the existing Extension Hub UI
- ensure assignment flows remain understandable for project vs agent targets
- add API smoke coverage
- add backend integration coverage
- add web E2E coverage
- add one acceptance scenario that proves install -> enable -> assign -> use ->
  disable/remove
- update `docs/release-acceptance-test-plan.md` and `docs/e2e-test-checklist.md`
  if needed

Acceptance criteria:

- dashboard E2E can install, enable, and assign the document starter
- the target agent can use the starter skill after activation
- the same request is denied before activation and after disable/remove
- repo-level quick validation remains green
- docs describe the supported operator workflow

Depends on:

- OH-CS-02
- OH-CS-03

Blocks:

- none

## Recommended Implementation Order

1. OH-CS-01
2. OH-CS-02
3. OH-CS-03
4. OH-CS-04

This order preserves a simple rule:

- add the starter artifacts first
- make assignment real second
- make recommendation smarter third
- prove the whole loop through dashboard and acceptance tests last
