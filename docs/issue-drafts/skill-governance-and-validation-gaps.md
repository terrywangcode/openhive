# Skill Governance And Validation Gap Drafts

These issue drafts capture the hardening gaps identified during the repository
review on April 14, 2026.

They are preserved as historical issue-shaping notes. Some of the gaps below
have since been closed in the main repository; check `docs/current-status.md`
before treating any item here as an active blocker.

Use them together with:

- `docs/current-status.md`
- `docs/release-acceptance-test-plan.md`
- `docs/e2e-test-checklist.md`

## OH-GAP-01 - Enforce installed-skill assignments before Scout run_skill execution

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:extensions`
  - `area:policy`
  - `P0`
  - `regression`

Summary:

Prevent Scouts from executing builtin or project-local skills unless the skill
is explicitly installed in the target Scout's `installed_skills` assignment.

Problem:

- `RunSkillTool` currently falls back to registry lookup even when the skill is
  not installed
- this bypasses the intended install -> assign -> execute governance boundary

Scope:

- reject `run_skill` when no installed assignment exists for the requested
  skill
- preserve source and version pinning for installed skills
- update acceptance tests so the success path always installs the skill first

Acceptance criteria:

- an uninstalled skill returns a clear policy-style refusal
- installed builtin skills still execute successfully
- installed project-local promoted skills still execute successfully
- regression tests cover both the deny path and the success path

## OH-GAP-02 - Fix project-local skill security-scan resolution in the dashboard API

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:extensions`
  - `security`
  - `P1`
  - `regression`

Summary:

Resolve skill security scans through the same project-local draft/promoted path
model used by skill evolution instead of broad filesystem guessing.

Problem:

- `/api/projects/{project_id}/skills/{skill_name}/security-scan` does not use
  the same path rules as draft/evaluate/promote
- project-local scans may hit the wrong skill tree or return false 404s

Scope:

- resolve draft and promoted project-local skills under
  `projects/<project_id>/skills/`
- fall back to builtin skills only when no project-local match exists
- stop using string matching for `network_access`; reuse parsed skill metadata

Acceptance criteria:

- draft skills can be scanned through the API
- promoted project-local skills can be scanned through the API
- same-name builtin and project-local skills scan the intended target
- API tests cover draft, promoted, and builtin fallback cases

## OH-GAP-03 - Restore the documented quick validation path to green

- Repo: `openhive`
- Labels:
  - `backend`
  - `chore`
  - `P1`

Summary:

Bring `python3 scripts/validate.py quick` back into a passing default state so
the canonical contributor workflow matches the actual repository behavior.

Problem:

- the development guide documents `scripts/validate.py quick` as the standard
  validation entry point
- the current repo state still fails in the test tree because of Ruff issues

Scope:

- clean up current Ruff violations in backend tests
- keep the validation script and docs aligned with what contributors should run

Acceptance criteria:

- `python3 scripts/validate.py quick` passes on the default development branch
- no temporary skip or allowlist is added just to hide the failing checks

## OH-GAP-04 - Add full acceptance coverage for draft -> evaluate -> promote -> install -> execute

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:extensions`
  - `P1`
  - `regression`

Summary:

Close the acceptance gap between project-local skill promotion and real Scout
execution of the promoted skill.

Problem:

- the current acceptance suite covers draft/evaluate/promote and separate
  install/run flows
- it does not prove the full privileged lifecycle in one end-to-end scenario

Scope:

- create one acceptance path that drafts a project-local skill
- evaluate and promote it
- install it into a Scout with pinned `{name, version, source}`
- execute it through the real Scout `run_skill` path

Acceptance criteria:

- the promoted skill is executed successfully after installation
- the Scout run uses the pinned assignment source and version
- the failure path is covered when execution is attempted before installation
