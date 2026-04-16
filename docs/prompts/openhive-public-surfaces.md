# OpenHive Public Surfaces Prompts

This file provides copy-paste prompts for repeatable OpenHive public-doc and
public-site maintenance.

If you are using Codex in this repository, prefer the repo-local skill:

- `codex-skills/openhive-public-surfaces/SKILL.md`

## Quick Prompts

### Scan a diff for public-surface impact

```text
Use $openhive-public-surfaces in impact-scan mode.
Scan this diff or repo state for website, marketplace, and public-doc impact.
Show the shared-context files that must update, the docs that should review,
and which downstream repos need syncing.
```

### Refresh shared public context after a feature change

```text
Use $openhive-public-surfaces in shared-context-update mode.
Update docs/public-context first, keep claims conservative, and explain any
downstream site or marketplace follow-up after the shared layer is fixed.
```

### Run the one-click public-surface workflow

```text
Use $openhive-public-surfaces in follow-through mode.
Run the public-surface workflow end to end: scan changes, update shared
context, validate it, sync downstream repos when present, and summarize what
still needs human review.
```

### Audit public-doc drift

```text
Use $openhive-public-surfaces in drift-audit mode.
Check whether public docs, public-context files, and downstream website or
marketplace claims still match current OpenHive architecture and positioning.
Call out stale or risky claims first.
```

### Sync only

```text
Use $openhive-public-surfaces in sync-and-validate mode.
Assume docs/public-context is already correct, run validation, sync downstream
repos if they exist, and report what was synced versus skipped.
```

### Produce a concise maintainer handoff

```text
Use $openhive-public-surfaces in follow-through mode and format the result as a
maintainer handoff note. Include Current state, Shared-context updates,
Validation and sync status, and Remaining downstream follow-ups.
```

## When To Use It

Use this workflow when you want public-surface work that is:

- grounded in `AGENTS.md`, `LESSONS.md`, and `docs/public-context/`
- aligned with OpenHive architecture and terminology rules
- driven by `scripts/update_public_surfaces.py` instead of prompt memory
- explicit about what changed in shared context versus downstream repos
- expressed as actionable follow-up work instead of vague content suggestions
