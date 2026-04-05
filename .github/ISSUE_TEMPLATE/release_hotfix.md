---
name: Release hotfix
about: Track a patch-safe bug fix for the shipped v0.1.x release line.
title: "hotfix: "
labels:
  - release:v0.1.x
assignees: []
---

## Summary

Describe the shipped-user problem in one or two sentences.

## Release scope

- Affected released version:
  - [ ] v0.1.0
  - [ ] v0.1.1
  - [ ] other v0.1.x
- Hotfix target:
  - [ ] `release/v0.1`
- Risk level:
  - [ ] low, patch-safe change
  - [ ] medium, needs careful review

## User impact

- Who is affected?
- How severe is it?
- Is there a workaround?

## Steps to reproduce

1.
2.
3.

## Expected behavior

What should happen for released users?

## Actual behavior

What happens today?

## Patch plan

- [ ] reproduce on `release/v0.1`
- [ ] add or update regression coverage
- [ ] keep fix small and release-safe
- [ ] forward-port to `main` with `git cherry-pick -x`

## Evidence

- failing CI run, screenshot, traceback, or customer report
- linked PR / commit / issue

## Notes

- mark `needs-forward-port` if the release fix must also land on `main`
- mark `regression` if this broke after a recent change
