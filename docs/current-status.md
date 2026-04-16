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

- Snapshot date: April 15, 2026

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

The open issue stream has moved beyond the original preview sprint.

Primary current themes:

- admin-managed provider catalog and secret-binding work (`#250` through `#257`)
- hook bus and runtime hardening (`#283`)
- provider and channel expansion (`#268`, `#276` through `#280`)
- Kubernetes productization and deployment readiness (`#285` through `#294`)
- harness alignment and release-grade validation hardening (`#309` through `#312`)

This is the active execution focus even though the roadmap and sprint plan
still describe the earlier preview sprint in detail.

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

### 3. Canonical quick validation is green again

- `python3 scripts/validate.py quick` now passes on the current development
  branch
- architecture lint and API contract sync also have repo-level tests that prove
  the current tree is in sync
- the validation model now has explicit `local`, `ci`, and `release` profiles
  in `scripts/validate.py`, with repo tests covering both the profile mapping
  and the main CI workflow baseline wiring

### 4. Full draft -> evaluate -> promote -> install -> execute acceptance path

- acceptance coverage now proves the privileged lifecycle all the way through a
  Scout executing the promoted project-local skill after installation
- dashboard/API coverage now also exercises the promoted-skill
  `security-scan` path through the realistic draft -> evaluate -> promote API
  lifecycle, so this is no longer an active governance gap

## Remaining Active Hardening Gaps

The active follow-up work is now narrower and should be treated as release and
trust-boundary hardening, not as missing baseline functionality.

### 1. Validation profile follow-through

- the repo now has explicit `local`, `ci`, and `release` validation profiles,
  and GitHub Actions reuses `python3 scripts/validate.py quick` as the shared
  baseline
- the hosted CI workflow now covers the credential-boundary acceptance slice
  from the intended `--profile ci` contract
- the remaining mismatch is narrower: backend `pyright` is still part of the
  intended `--profile ci` contract, but the hosted CI workflow runs that job in
  advisory mode while existing type debt is being burned down
- release-oriented checks are now represented in the harness, but some release
  checklist items remain environment-dependent and still need human execution
  or future automation
### 2. Secret-isolation contract gap

- public docs and repo-facing copy still imply that real provider secrets never
  reach agents
- Keeper and Scout model calls now go through gateway-managed relay paths rather
  than receiving reusable provider keys in constructor args or the isolated
  runtime env
- the separated `local_subprocess` runtime now scrubs inherited secret env
  before launching the agent process, so the supported isolated path no longer
  inherits gateway vendor keys by default
- the isolated runtime relay wiring now goes through a shared task relay client
  that can be reused by a future relay-backed sandbox backend, but that sandbox
  adapter is not implemented yet
- the current `preview_local` implementation still defaults to the in-process
  `LocalAgentPool`, so its trust boundary is still process-local rather than a
  hard runtime boundary
- the sandbox lane now rejects unsupported backends plus shell-style command
  entrypoints at the public API boundary, and the current `codex` dev-task
  backend now scrubs inherited secret env before launching the local CLI, but
  it still runs `codex exec` directly rather than through the gateway relay
- this means the strict gateway-only vendor-secret residency rule is now true
  for explicitly relay-backed isolated runtimes, but not yet for the default
  `preview_local` in-process topology or the current `codex` sandbox CLI

### 3. Least-privilege credential enforcement proof gap

- `CredentialProxy` has per-agent permission registration and single-use token
  primitives, but the default runtime path still relies on direct synchronous
  resolution for provider keys
- Scout credential permissions are now derived from installed
  skill-declared `required_credentials`
- auxiliary helper paths such as `memory_search` now use injected or
  deterministic embedding behavior instead of reading provider API keys
- the remaining gap is release-grade proof: leak scans, relay-bypass tests, and
  end-to-end coverage still need to demonstrate the policy instead of relying on
  implementation intent alone

## Required Follow-Up

The next hardening slice should cover:

1. unify the repo-root validation path with GitHub Actions and define explicit
   CI and release validation profiles
2. add API-backed governance coverage for the promoted project-local skill scan
   path
3. add release-grade secret-boundary validation for isolated runtimes, leak
   scans, and the remaining preview-local/sandbox trust-boundary gaps
4. remove any remaining direct agent-side secret reads and prove the runtime
   secret boundary with integration, e2e, and smoke coverage

See `docs/issue-drafts/skill-governance-and-validation-gaps.md` for
issue-ready versions of the skill/runtime governance gaps.
See `docs/issue-drafts/credential-isolation-and-relay-hardening.md` for the
secret-boundary and relay hardening follow-up set.
