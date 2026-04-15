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

- Snapshot date: April 14, 2026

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

This is the active execution focus even though the roadmap and sprint plan
still describe the earlier preview sprint in detail.

## Gap Snapshot From Repository Review

The repo review on April 14, 2026 found several follow-up gaps that should be
treated as hardening work, not as roadmap theory.

### 1. Skill execution governance gap

- `RunSkillTool` currently resolves executable skills from the registry even
  when a Scout does not have that skill installed in `installed_skills`
- this weakens the intended install -> assign -> execute governance path

### 2. Project-local skill security-scan gap

- the dashboard API for skill security scanning does not resolve project-local
  draft and promoted skills through the same path model used by skill
  evolution
- this creates a risk of scanning the wrong skill tree or returning a false
  not-found response

### 3. Validation drift

- `python3 scripts/validate.py quick` is documented as the canonical entry
  point
- the current repo state still fails that validation path because of test-tree
  Ruff violations

### 4. Incomplete acceptance coverage for the full skill lifecycle

- the current acceptance coverage proves draft, evaluate, promote, and install
- it does not yet prove the full privileged path all the way to a Scout
  successfully executing the newly promoted project-local skill after
  installation

### 5. Secret-isolation contract gap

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

### 6. Least-privilege credential enforcement gap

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

1. enforce installed-skill assignment checks before Scout `run_skill`
2. fix project-local security-scan resolution and add API coverage
3. restore `scripts/validate.py quick` to a green default state
4. add end-to-end acceptance coverage for draft -> evaluate -> promote ->
   install -> execute
5. add release-grade secret-boundary validation for isolated runtimes, leak
   scans, and the remaining preview-local/sandbox trust-boundary gaps
6. remove direct agent-side secret reads and prove the runtime secret boundary
   with integration, e2e, and smoke coverage

See `docs/issue-drafts/skill-governance-and-validation-gaps.md` for
issue-ready versions of the skill/runtime governance gaps.
See `docs/issue-drafts/credential-isolation-and-relay-hardening.md` for the
secret-boundary and relay hardening follow-up set.
