# OpenHive Review Prompt Templates

Copy and adapt these prompts.

## 1. Diff / PR Review

```text
Use $openhive-review-workflow to review this diff.
Focus on correctness, architecture boundaries, security/trust-boundary risk,
and missing validation. Findings first, ordered by severity, with file refs.
```

## 2. Harness Audit

```text
Use $openhive-review-workflow in harness-check mode.
Audit this repository's agent workflow, docs, CI, and validation path.
Identify the highest-leverage 3 gaps and recommend the smallest fixes.
```

## 3. Release Hardening Review

```text
Use $openhive-review-workflow in release-hardening mode.
Check whether this repo state is aligned with `scripts/validate.py` profiles,
release acceptance docs, and trust-boundary validation.
Separate what is enforced mechanically from what still depends on humans.
```

## 4. Issue Drafting

```text
Use $openhive-review-workflow in issue-shaping mode.
Turn the findings into narrow GitHub issues with title, problem, scope,
acceptance criteria, and target validation.
```

## 5. Review And Follow-Through

```text
Use $openhive-review-workflow in review-and-follow-through mode.
Review this diff or repo state, keep only the durable findings, de-duplicate
them, and turn the surviving ones into small follow-up issues or doc tasks.
Call out whether any existing issue should be updated, superseded, or closed.
```

## 6. AI-First / Harness Direction Check

```text
Use $openhive-review-workflow in harness-check mode.
Compare our current OpenHive development workflow with an AI-first harness model.
Focus on development flow, operating model, quality assurance, iteration speed,
and what should become more legible or enforceable for agents.
```

## 7. GitHub PR Review Comment

```text
Use $openhive-review-workflow to review this diff and format the output as a
GitHub PR review summary comment. Include Summary, Findings, Validation, and
Follow-ups. Mark each finding as blocking or non-blocking.
```

## 8. GitHub Issue Status Comment

```text
Use $openhive-review-workflow in review-and-follow-through mode and format the
result as a GitHub issue status comment. Include Current state, What changed,
What remains, and Suggested next step. Say whether the issue should stay open,
be narrowed, be superseded, or be closed.
```
