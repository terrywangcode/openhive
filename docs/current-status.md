# OpenHive Current Status

This document is the tracked status snapshot for the current development line.

Use it when the roadmap, sprint plan, or backlog still describe the preview
sprint structure but you need to understand what is actually complete and what
is active now.

Related docs:

- `docs/ROADMAP.md`
- `docs/SPRINT-PLAN.md`
- `docs/IMPLEMENTATION-BACKLOG.md`
- `docs/release-acceptance-test-plan.md`
- `docs/credential-isolation-validation-plan.md`
- `docs/provider-secret-management.md`
- `docs/issue-drafts/credential-isolation-and-relay-hardening.md`
- `docs/issue-drafts/skill-governance-and-validation-gaps.md`

## Status Date

- Snapshot date: May 10, 2026

## Completed Preview Sprint Work

The compressed preview-sprint issue set in `TerryWongCode/openhive` is closed:

- Sprint 1 issue set `#177` through `#191` closed on April 10, 2026
- Sprint 2 issue set `#181` through `#197` closed on April 10-11, 2026
- Sprint 3 issue set `#198` through `#214` closed on April 11, 2026

That means the repository already contains the first implementation pass for:

- governed workspace tasks and bounded workspace file actions
- capability registry and policy decision wiring
- extension manifests, local marketplace APIs, and Extension Hub pages
- provider-neutral channel contracts and a second-provider proof of concept
- project-local skill draft, evaluate, and promote flows

## Current Active Workstreams

The current execution focus has moved beyond the original preview sprint.

Primary themes on the current development line:

- admin-managed provider catalog and secret-binding work
- hook bus and runtime hardening
- provider and channel expansion
- Kubernetes productization and deployment readiness
- trust-boundary proof expansion and release-hardening follow-through

This remains the active engineering focus even though the roadmap and sprint
plan still describe the earlier preview sprint in detail.

## Recently Closed With Coverage

The April 14 review identified several hardening gaps that are now covered in
the current repository state and should no longer be treated as active blockers.

### 1. Skill execution governance deny path

- Scout `run_skill` now refuses execution when the requested skill is not
  installed in the Scout assignment set
- acceptance coverage exists for the deny path and the installed success path

### 2. Project-local skill security-scan resolution

- the dashboard/API skill security scan now prefers project-local draft and
  promoted copies before builtin fallback
- API coverage exists for draft preference, promoted preference, and missing
  skill handling

### 3. Validation profiles and baseline harness are in place

- `python3 scripts/validate.py quick` now passes on the current development
  branch
- architecture lint and API contract sync also have repo-level tests that prove
  the current tree is in sync
- the validation model now has explicit `local`, `ci`, and `release` profiles
  in `scripts/validate.py`, with repo tests covering both the profile mapping
  and the main CI workflow baseline wiring
- the release profile now distinguishes fixture-backed dashboard regression from
  the live backend smoke lane, and backend/all-scope release runs fail closed
  unless `--include-live-backend` is selected explicitly
- repo docs now point at the same profile names and intended usage, while
  backend `pyright` remains a separate advisory hosted-CI job instead of part
  of the profile contract

### 4. Full draft -> evaluate -> promote -> install -> execute acceptance path

- acceptance coverage now proves the privileged lifecycle all the way through a
  Scout executing the promoted project-local skill after installation
- dashboard/API coverage now also exercises the promoted-skill
  `security-scan` path through the realistic draft -> evaluate -> promote API
  lifecycle, so this is no longer an active governance gap

### 5. Keeper-installed skill foundation

- Keeper now supports project-level installed skill assignments in its own
  runtime config
- Keeper can install, upgrade, and execute compatible builtin or promoted
  project-local skills through auditable tool paths
- project detail responses now expose Keeper-installed skill names for
  dashboard visibility

### 6. Actor-aware install grants and Keeper/Scout credential derivation

- project config now supports actor-aware install grants for Keeper and Scout
  assignment changes, including explicit override mode
- install and upgrade flows for Keeper and Scout now enforce the configured
  actor -> target-agent grant policy
- dashboard API now exposes both the filtered installable skill catalog and
  the admin-managed project skill-policy surface for Keeper and Scout grants
- Keeper and Scout credential allowlists are now both derived from installed
  skill metadata rather than a Keeper wildcard fallback
- new project defaults now fail closed for PM install authority until an admin
  updates the project skill policy
- installed-skill mutations are now target-agent-first:
  Keeper and Scout installs, upgrades, and removes resolve a concrete
  `target_agent_id`, preserve install provenance, and materialize a local
  working copy under the project runtime workspace
- runtime execution now prefers the materialized local copy and fails closed if
  that copy is missing instead of silently falling back to a shared template
- the dashboard project skill-governance flow now targets concrete agents,
  shows template/local-copy metadata, and exposes typed conflict handling for
  overwrite/rename decisions
- PM can now read and edit installed agent-local skill copies through the
  project skill-governance API and dashboard, with audit rows and dirty-state
  preservation for the edited local copy
- Keeper can now persist PM-reviewable change proposals that target an
  installed local skill copy directly, and governed change application updates
  that local copy instead of falling back to the promoted template lane
- legacy Keeper and Scout installed-skill assignments now lazy-backfill into
  agent-local materialized copies the first time the runtime or operator read
  path touches them, while preserving legacy template-first fallback when the
  exact historical template can no longer be materialized safely
- the remaining governance gap is now narrower:
  longer-lived local-copy lifecycle proof and broader release evidence still
  need more hardening

### 7. Governed post-run review closure

- project-scoped post-run review candidates now ship through typed dashboard
  API routes for queue listing, detail inspection, lifecycle summary, and
  review actions
- durable-fact approvals now use explicit governed `memory_promotion`
  semantics instead of vague prompt-update wording
- installed-skill patch approvals now apply through the governed
  installed-local-copy change lane in one operator action while remaining
  explicit that promoted templates are never mutated
- the project dashboard now exposes a real post-run review queue with candidate
  detail, evidence, lifecycle fields, honest empty/expired/unavailable states,
  and operator review actions
- the project API caller path now refreshes candidate expiration before queue
  list/detail/summary/review responses, so stale runtime continuity state can
  age out without ad hoc manual scripts
- `docs/runtime-contracts.md` now documents the shipped post-run review
  exposure, governance semantics, and lifecycle behavior

### 5. Release-oriented trust-boundary gate is executable

- `scripts/verify/trust_boundary.py` now gives the release flow one concrete
  trust-boundary entrypoint instead of relying on intent-only doc claims
- the targeted subset covers relay bootstrap, secret-env scrubbing,
  vendor-egress fail-closed checks, and optional leak scans over supplied
  logs/artifacts
- `python3 scripts/validate.py full --profile release --scope frontend`
  covers the fixture-backed frontend release harness, while
  `python3 scripts/validate.py full --profile release --include-live-backend`
  is the required live-server companion for backend/all-scope release proof
- `make validate-release-scan` provides the repo-shipped clean fixture override
  path for the trust-boundary scan helper

## Publicly Relevant Hardening Gaps

The remaining public follow-up is now narrower and should be treated as
release and trust-boundary hardening, not as missing baseline functionality.

### 1. Secret-isolation topology gap

- public docs and repo-facing copy now need to keep distinguishing default
  preview topology from explicitly relay-backed runtime paths so they do not
  imply that real provider secrets never reach agents in every mode
- Keeper and Scout model calls now go through gateway-managed relay paths rather
  than receiving reusable provider keys in constructor args or the isolated
  runtime env
- the separated `local_subprocess` runtime now scrubs inherited secret env
  before launching the agent process, so the supported isolated path no longer
  inherits gateway vendor keys by default
- the isolated runtime relay wiring now goes through a shared task relay client
  and the sandbox has an explicit opt-in `relay_helper` proof mode that reuses
  that relay contract
- the current `preview_local` implementation still defaults to the in-process
  `LocalAgentPool`, so its trust boundary is still process-local rather than a
  hard runtime boundary
- the sandbox lane now rejects unsupported backends plus shell-style command
  entrypoints at the public API boundary, and the default `codex_cli`
  dev-task backend now scrubs inherited secret env before launching the local
  CLI; operators can now opt in to a narrow provider-env allowlist for the
  sandbox `codex` child when they need real provider-backed execution, but it
  still runs `codex exec` directly rather than through the gateway relay
- this means the strict gateway-only vendor-secret residency rule is now true
  for explicitly relay-backed isolated runtimes, but not yet for the default
  `preview_local` in-process topology or any direct-env `codex_cli` sandbox path

### 2. Broader end-to-end trust-boundary proof gap

- `CredentialProxy` has per-agent permission registration and single-use token
  primitives, but the default runtime path still relies on direct synchronous
  resolution for provider keys
- Scout credential permissions are now derived from installed
  skill-declared `required_credentials`
- auxiliary helper paths such as `memory_search` now use injected or
  deterministic embedding behavior instead of reading provider API keys
- the remaining gap is broader end-to-end and deployment proof for the
  documented trust boundary, especially where human-run release checks or
  environment-specific smoke paths still supplement the executable harness

## Public Follow-Up Themes

The next public hardening themes are:

1. keep preview-topology claims narrow so repo-facing docs stay precise about
   which runtime lanes are truly relay-backed today
2. expand end-to-end and deployment proof for the secret boundary beyond the
   current targeted release helper and acceptance slice
3. remove any remaining direct agent-side secret reads and prove the runtime
   secret boundary with integration, e2e, and smoke coverage
4. finish the remaining skill-governance follow-up so longer-lived lifecycle
   proof and rollout evidence operate on installed agent-local copies with the
   same closed-loop rigor as install/upgrade/remove/edit

See `docs/issue-drafts/skill-governance-and-validation-gaps.md` for more
concrete draft scopes for the skill/runtime governance gaps.
See `docs/issue-drafts/credential-isolation-and-relay-hardening.md` for the
secret-boundary and relay-hardening draft scopes.
See `docs/agent-local-skill-materialization-spec.md` for the execution-ready
spec for the next installed-skill ownership model.
