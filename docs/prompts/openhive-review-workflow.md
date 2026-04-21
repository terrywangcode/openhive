# OpenHive Review Workflow Prompts

This file provides copy-paste prompts for repeatable OpenHive checks and reviews.

If you are using Codex in this repository, prefer the repo-local workflow file:

- `codex-skills/openhive-review-workflow/SKILL.md`

Note: this is a checked-in repo workflow file, not a current Codex CLI
`$openhive-review-workflow` shortcut. Open the file directly and ask Codex to
follow it.

## Quick Prompts

### Review a diff or PR

```text
Open codex-skills/openhive-review-workflow/SKILL.md and use it to review this diff.
Focus on bugs, regressions, architecture drift, security/trust-boundary risk,
and missing validation. Findings first, ordered by severity, with file refs.
```

### Check harness and workflow alignment

```text
Open codex-skills/openhive-review-workflow/SKILL.md and use it in harness-check mode.
Audit OpenHive's development workflow, docs, CI, and validation path.
Show the top gaps, what is already enforced mechanically, and the next small
hardening slices.
```

### Check release readiness

```text
Open codex-skills/openhive-review-workflow/SKILL.md and use it in release-hardening mode.
Compare the current repo state against validation profiles, release acceptance
criteria, and trust-boundary proof. Separate automated gates from remaining
manual checks.
```

### Turn findings into issues

```text
Open codex-skills/openhive-review-workflow/SKILL.md and use it in issue-shaping mode.
Turn the findings into narrow GitHub issues with problem, scope, acceptance
criteria, and target validation paths.
```

### Review and generate follow-through actions

```text
Open codex-skills/openhive-review-workflow/SKILL.md and use it in review-and-follow-through mode.
Review this diff or repo state, keep only the durable findings, and sort them
into fix-now, doc-update, validation-follow-up, or issue-draft. Reuse or close
existing issues when appropriate instead of creating duplicates.
```

### Format as a GitHub PR review comment

```text
Open codex-skills/openhive-review-workflow/SKILL.md and use it to review this diff, then format the output as a
GitHub PR review summary comment. Include Summary, Findings, Validation, and
Follow-ups. Mark each finding as blocking or non-blocking.
```

### Format as a GitHub issue status comment

```text
Open codex-skills/openhive-review-workflow/SKILL.md and use it in review-and-follow-through mode, then format the
result as a GitHub issue status comment. Include Current state, What changed,
What remains, and Suggested next step. Say whether the issue should stay open,
be narrowed, be superseded, or be closed.
```

## When To Use It

Use this workflow when you want review output that is:

- grounded in `AGENTS.md`, `LESSONS.md`, and scoped repo rules
- aligned with OpenHive architecture boundaries
- aware of `scripts/validate.py` local, CI, and release profiles
- aware of release and credential-isolation hardening plans
- expressed as actionable follow-ups instead of generic commentary
