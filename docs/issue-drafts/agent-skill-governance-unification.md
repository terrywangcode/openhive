# Agent Skill Governance Unification

This design note captures the next durable direction for OpenHive skill
governance after the current Scout-focused baseline.

It is intentionally written as both:

- a repo-grounded design record for maintainers
- an issue-shaping source for narrow implementation slices

Status:

- Core implementation for OH-GAP-05, OH-GAP-06, and OH-GAP-07 is now present
  on the current development branch as of April 16, 2026.
- The follow-up grant-first and agent-local materialization baseline is also
  now implemented on the current development branch as of April 21, 2026:
  PM install grants fail closed by default, install/upgrade/remove resolve a
  concrete target agent, materialize a local runtime copy, and the dashboard
  exposes typed conflict handling for overwrite and rename decisions.
- Keep this document as the architecture record and issue-shaping source for
  follow-up refinements, not as a statement that those baseline slices are
  still missing.

Use it together with:

- `docs/ARCHITECTURE.md`
- `docs/agent-local-skill-materialization-spec.md`
- `docs/current-status.md`
- `docs/release-acceptance-test-plan.md`
- `docs/issue-drafts/skill-governance-and-validation-gaps.md`

## Problem

OpenHive currently has a strong baseline for Scout skill governance:

- Scout skill execution is gated by explicit installed-skill assignments
- source and version pinning are preserved for Scout skill runs
- project-local draft -> evaluate -> promote -> install -> execute is covered

But the underlying model is still Scout-centric:

- installed skill assignments are modeled as Scout-only runtime config
- Keeper can install skills for Scouts, but cannot hold or execute installed
  skills as a first-class runtime surface
- governance decisions are expressed mostly as role-specific tool whitelists
  instead of a unified actor -> target-agent -> skill policy model

This makes the next product direction awkward:

- admin-managed skill grants for PMs
- Keeper and Scout sharing one installed-skill assignment model
- catalog-based install permissions plus auditable override installs
- future least-privilege execution envelopes for Keeper skill runs

## Design Goal

Move from "Scout skills with some Keeper management tools" to one unified
agent-skill governance model:

- any agent role may have installed skill assignments when policy allows it
- install and upgrade are assignment mutations against a target agent
- execution is allowed only from the target agent's installed assignment set
- actor permissions and runtime permissions are distinct decisions
- every privileged mutation stays auditable

## Core Model

Treat these concepts separately:

1. `actor`
   - who requests or approves the action
   - examples: `pm`, `admin`, `system`
2. `target agent`
   - which agent receives the assignment or executes the skill
   - examples: `keeper:<project_id>`, `scout:<project_id>:<group_id>`
3. `skill`
   - the builtin or project-local skill artifact
4. `policy`
   - whether the actor may assign the skill
   - whether the target agent may execute the skill

This separation prevents a dangerous shortcut where "someone could install it"
accidentally implies "the skill should run with full target-agent privileges."

## Data Model Direction

OpenHive should converge on one agent-scoped installed-skill assignment model.

Short-term storage can stay split across existing config files:

- Keeper assignments in `projects/<project_id>/config.yaml`
- Scout assignments in `projects/<project_id>/groups/<group_id>/config.yaml`

But the normalized runtime shape should be role-neutral:

```yaml
name: data-cleaner
version: 3.0.0
source: project-local
config:
  mode: safe
```

Longer-term metadata can grow to include governance provenance:

- `installed_by`
- `approved_by`
- `install_mode` (`catalog` or `override`)
- timestamps and audit references

That provenance is not required for the first implementation slice, but the
runtime model should not block it.

## Skill Metadata Direction

Skill metadata must describe both compatibility and execution needs.

The next minimal metadata addition is:

- `compatible_agent_roles`

This allows the registry and install flows to reject assignments that do not
make sense for the target agent role.

Recommended default for backward compatibility:

- missing `compatible_agent_roles` => `["scout"]`

That preserves the current baseline and prevents existing group-message skills
from silently becoming Keeper-installable without an explicit maintainer choice.

## Policy Direction

OpenHive should separate two decisions:

### 1. Assignment authority

Can actor `X` assign skill `Y` to target agent `Z`?

Examples:

- PM may install allowlisted skills for Scouts
- PM may install a smaller allowlist for Keeper
- admin may install any skill in auditable override mode

### 2. Execution authority

Can target agent `Z` execute installed skill `Y` right now?

This must depend on:

- installed assignment presence
- target-agent role compatibility
- runtime policy
- declared required credentials / tools / network behavior

## Execution Order

The most durable execution order is:

### Slice 1 - Keeper installed-skill foundation

Ship the smallest backend slice that proves the unified model is real:

- Keeper config can carry installed skill assignments
- Keeper can install, upgrade, and execute its own assigned skills
- skill metadata can declare compatible agent roles
- audit and runtime events remain intact

This slice keeps the current Scout API intact while adding Keeper support.

### Slice 2 - Unified policy and catalog grants

Introduce actor-aware governance:

- admin-managed skill grant surfaces
- catalog allowlists by actor role and target agent role
- auditable override install path for high-privilege installs

### Slice 3 - Least-privilege Keeper skill execution

Reduce Keeper skill execution from broad project-level privilege toward a
declared execution envelope derived from installed-skill metadata.

This is the security hardening slice that should follow once Keeper execution
exists as a first-class surface.

### Slice 4 - Grant-first policy and agent-local materialization

This baseline slice is now implemented.

Delivered behavior:

- PM install rights fail closed by default until admin grants them
- PM and admin install flows resolve a concrete `target_agent_id`
- builtin and promoted project-local skills remain templates
- install materializes a working copy into the target agent runtime workspace
- runtime execution uses the local copy first and fails closed on missing local
  state
- the dashboard exposes typed conflict handling for reinstall/upgrade flows

The remaining follow-up direction is narrower:

- PM edits and agent self-evolution should mutate the installed local copy, not
  only the promoted template lane
- governed change-control flows should preserve local-copy provenance and dirty
  state when applying edits
- rollout/backfill and release proof should continue to harden around that
  local-copy editing model

The detailed execution-ready spec for that next slice lives in:

- `docs/agent-local-skill-materialization-spec.md`

Treat that spec as the primary source for the post-baseline implementation
package rather than reopening OH-GAP-05 through OH-GAP-07.

## Issue Drafts

## OH-GAP-05 - Add Keeper installed-skill assignments and Keeper skill execution

Status: Implemented on the current branch.

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:extensions`
  - `area:policy`
  - `type:feature`
  - `P1`

Summary:

Add the first unified agent-skill governance slice by making Keeper a
first-class installed-skill target with explicit install, upgrade, and execute
paths.

Problem:

- skill assignments are modeled only as Scout runtime state
- Keeper can manage Scout assignments but cannot hold or execute installed
  skills itself
- this blocks a unified actor -> target-agent -> skill governance model

Scope:

- add Keeper-installed skill assignments to Keeper runtime config
- add Keeper install / upgrade / execute tool paths
- add `compatible_agent_roles` parsing and install-time enforcement
- preserve source and version pinning for Keeper skill execution
- keep current Scout behavior unchanged

Acceptance criteria:

- Keeper config loads installed skill assignments into `AgentConfig.skills`
- Keeper can install a compatible builtin or project-local promoted skill into
  its own project config
- Keeper can execute only installed compatible skills
- incompatible skills are rejected before installation
- Keeper skill runs emit the normal skill runtime event chain
- regression tests cover config loading, install, execute, and deny paths

## OH-GAP-06 - Add actor-aware skill grant policy and override installs

Status: Implemented on the current branch.

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:extensions`
  - `area:policy`
  - `type:feature`
  - `P1`
  - `needs design`

Summary:

Add actor-aware skill grant policy so admin can control which skills PMs may
install for Keeper and Scout, with an auditable override mode for exceptional
installs.

Problem:

- current policy is expressed as role-based tool access only
- it does not model actor -> target-agent -> skill assignment permissions
- it cannot express admin-managed allowlists or high-privilege override mode

Scope:

- define grant policy storage and resolution
- support allowlists by actor role and target agent role
- add explicit override installs with elevated audit detail
- expose the effective installable skill catalog per actor and target

Acceptance criteria:

- admin can define PM-installable skill sets separately for Keeper and Scout
- PM catalog responses reflect the effective grant set
- override installs are recorded distinctly from normal catalog installs
- policy tests cover allow, deny, and override paths

## OH-GAP-07 - Derive Keeper skill execution privileges from installed skill metadata

Status: Implemented on the current branch.

- Repo: `openhive`
- Labels:
  - `backend`
  - `area:extensions`
  - `security`
  - `type:hardening`
  - `P1`

Summary:

Reduce Keeper skill execution privilege to the minimum execution envelope
declared by installed skill metadata instead of assuming broad project-level
access.

Problem:

- Keeper currently operates with broad project-level credential access
- once Keeper can execute installed skills, subprocess skill execution should
  not inherit more privilege than the declared skill contract requires

Scope:

- derive Keeper skill credential access from installed skill metadata
- align network/tool/runtime gates with declared skill metadata
- add regression tests for least-privilege Keeper skill runs

Acceptance criteria:

- Keeper skill execution can access only declared required credentials
- undeclared credential access fails closed
- builtin and project-local Keeper-installed skills follow the same rule
- release-hardening docs and tests reflect the new boundary
