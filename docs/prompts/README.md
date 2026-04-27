# OpenHive Prompt Index

This directory stores copy-paste prompts for repeatable OpenHive workflows.

Prefer the matching repo-local workflow file when you are using Codex inside this
repository:

- `codex-skills/openhive-codex-workflow/SKILL.md`
- `codex-skills/openhive-implementation-workflow/SKILL.md`
- `codex-skills/openhive-structural-spec/SKILL.md`
- `codex-skills/openhive-review-workflow/SKILL.md`
- `codex-skills/openhive-public-surfaces/SKILL.md`

These `codex-skills/` files are repo-local workflow guides, not auto-registered
Codex CLI `$skill-name` shortcuts. Open the matching `SKILL.md` file directly
and tell Codex to follow it.

## Available Prompt Packs

- `docs/prompts/openhive-codex-workflow.md` — master orchestration prompts for
  large, ambiguous, or multi-lane OpenHive work
- `docs/prompts/openhive-structural-spec.md` — turn rough requirements into
  structured implementation specs and delivery slices
- `docs/prompts/openhive-review-workflow.md` — review, audit, release-hardening,
  and issue-shaping prompts
- `docs/prompts/openhive-public-surfaces.md` — public docs, website,
  marketplace, and shared-context maintenance prompts
- `docs/prompts/curated-starter-extensions-implementation.md` — implement the
  first closed-loop starter extension module for Keeper and Scout
- `docs/prompts/extension-first-project-authorization-and-local-customization.md`
  — implement the extension-first PM authorization and project-local
  customization workstream

## When To Use Which

- Choose `openhive-codex-workflow` when the task is large, cross-cutting, or
  ambiguous and you want Codex to route the work, break it into dependency-aware
  slices, and orchestrate fresh-session sub-agents in serial and parallel waves.
- Choose `openhive-structural-spec` when the task is primarily about shaping
  rough requirements, backlog notes, or bugs into issue-ready specs and delivery
  slices before implementation starts.
- Choose `openhive-review-workflow` when the task is primarily about findings,
  regressions, architecture checks, release gates, or issue follow-through.
- Choose `openhive-public-surfaces` when the task is primarily about updating
  `docs/public-context/`, validating public claims, syncing downstream repos,
  or auditing public-surface drift.
- Choose `extension-first-project-authorization-and-local-customization` when
  the task is primarily about making extensions the PM-facing project
  operations model, adding extension authorization, or moving PM customization
  off raw skill-governance flows.

## Usage Pattern

1. Start with `AGENTS.md`.
2. Read `LESSONS.md`.
3. Open the matching skill under `codex-skills/` if one applies.
4. Use the matching prompt pack here if you want a ready-made prompt instead of
   writing one from scratch.
