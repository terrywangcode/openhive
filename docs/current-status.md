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

## Required Follow-Up

The next hardening slice should cover:

1. enforce installed-skill assignment checks before Scout `run_skill`
2. fix project-local security-scan resolution and add API coverage
3. restore `scripts/validate.py quick` to a green default state
4. add end-to-end acceptance coverage for draft -> evaluate -> promote ->
   install -> execute

See `docs/issue-drafts/skill-governance-and-validation-gaps.md` for
issue-ready versions of those tasks.
