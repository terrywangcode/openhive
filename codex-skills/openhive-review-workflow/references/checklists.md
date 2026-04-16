# OpenHive Review Checklists

Use these condensed checklists to keep review output consistent.

## PR Review

Check in this order:

1. Does the diff solve one clear problem?
2. Does any code cross the wrong boundary or layer?
3. Does it weaken scope isolation, auth, sandbox, relay, or secret handling?
4. Is there a regression test for the real bug or contract?
5. Does validation match the touched area and claimed risk?
6. Did docs change if behavior, workflow, or release claims changed?

## Harness Check

Check whether the repo is teaching the agent correctly:

1. Is there one obvious repo-root validation path?
2. Do CI and local validation reuse the same baseline?
3. Are release-only checks represented explicitly instead of implied in prose?
4. Are architecture rules documented and mechanically enforced where practical?
5. Are current-status and release docs aligned with actual code and tests?

## Release Hardening

Check whether the release story is real, not implied:

1. Which checks are mechanical now?
2. Which checks still require human execution?
3. Which trust-boundary claims are proven by tests?
4. Which claims are still only architectural intent?
5. Which remaining gaps should become the next small hardening issues?

## Issue Shaping

For every follow-up issue, include:

- current problem
- why it matters now
- minimal scope
- acceptance criteria
- target validation path
- explicit non-goals when scope could sprawl

## Review And Follow-Through

After the initial review:

1. Remove duplicate findings.
2. Remove findings that are only style or local preference.
3. Map each remaining finding to one outcome:
   - fix now
   - doc correction
   - validation hardening
   - issue draft
4. Reuse existing issue framing when a matching issue already exists.
5. Open new issues only when the remaining gap is real, durable, and scoped.

## GitHub Comment Output

If the result is meant to be pasted into GitHub:

1. Keep the top section scannable in under one screen.
2. Put the decision signal early.
3. Distinguish blocking vs non-blocking review items.
4. Reference concrete files or checks where possible.
5. End with the smallest clear next step.
