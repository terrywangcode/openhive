# Claims Policy

## Purpose

This file defines how public-facing content may describe OpenHive.

## Allowed

- precise capability statements
- qualified descriptions with explicit conditions
- wording that maps to documented platform behavior
- simplified explanations that preserve real boundaries
- conservative architecture explanations based on current public docs

## Not Allowed

- roadmap features presented as current behavior
- internal experiments presented as supported product capability
- broad compatibility claims without evidence
- scale, security, or reliability claims without a published basis
- GA or fully production-grade claims for the current preview line without the
  matching release-gate evidence
- autonomy claims such as "fully autonomous" without hard constraints and explanation
- wording that turns configured agent roles into separate runtime architectures
- wording that conflates an optional preview workflow with the baseline preview
  onboarding path
- gateway-only secret-residency claims applied to runtime paths that are not
  explicitly relay-backed
- public-launch or open-source-readiness claims before `docs/pre-public-checklist.md`
  has been completed for the target GitHub commit

## Required Writer Behavior

- prefer narrower claims when uncertain
- preserve conditions and boundaries
- distinguish platform capability from extension capability
- distinguish marketplace discovery from platform support
- keep Keeper, Scout, and Queen consistent with the unified `HiveAgent` model
- keep gateway wording consistent with documented boundary rules
- qualify sandbox and trust-boundary claims by runtime path when that
  distinction matters
- route vulnerability reports to private security channels instead of public
  issues or discussions

## Claim Escalation Rule

If a phrase feels stronger than the evidence supporting it:
- rewrite it more narrowly
- add a qualification
- or do not publish it

## Preferred Examples

- "OpenHive uses a unified `HiveAgent` runtime model."
- "OpenHive supports extension through plugins and skills."
- "The marketplace helps users discover extensions and skills."
- "OpenHive keeps business-specific behavior out of the core runtime."
- "OpenHive includes an optional governed dev-task workflow for project review."
- "OpenHive's stronger gateway-only secret-boundary claims apply to explicitly relay-backed runtime paths."
- "OpenHive's current public line is a self-hosted preview with production-facing
  design goals and explicit release gates."
- "Before changing repository visibility, OpenHive maintainers run the
  pre-public checklist for the target commit."

## Avoid

- "OpenHive supports any workflow instantly."
- "Keeper, Scout, and Queen are separate agent engines."
- "All marketplace items are verified and compatible."
- "OpenHive is fully autonomous."
- "Every OpenHive runtime path keeps vendor secrets only in the gateway."
- "OpenHive is GA-ready for production."
- "Security issues can be reported in public issues."
- "The repository is ready for public launch" without naming the completed
  validation, secret-scan, artifact-audit, and GitHub-settings evidence.
