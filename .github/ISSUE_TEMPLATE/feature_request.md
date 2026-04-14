---
name: Feature request
about: Propose a new capability or product improvement for a future release.
title: "feature: "
labels: []
assignees: []
---

## Summary

Describe the requested feature in one or two sentences.

## Problem

What user or operator problem does this solve?

## Proposed solution

Describe the preferred approach at a high level.

## Alternatives considered

What other options were considered, and why are they less suitable?

## Scope

- Target area:
  - [ ] server
  - [ ] web
  - [ ] packages/shared
  - [ ] docs
  - [ ] CI / tooling
- Expected size:
  - [ ] small
  - [ ] medium
  - [ ] large
- Release fit:
  - [ ] candidate for next minor release
  - [ ] needs design discussion first
  - [ ] blocked by another issue

## User impact

- Who benefits from this?
- How often does this problem occur?
- What improves if this lands?

## Acceptance signals

- example workflow or user story
- success criteria
- validation ideas or tests

## Kubernetes scope check

Complete this section only for `area:k8s` proposals.

- Which focus outcome does this improve?
  - [ ] official template usability
  - [ ] internal dogfooding quality
  - [ ] trust and governance foundations
  - [ ] first-run deployment credibility
  - [ ] design-partner adoption
- Which real workflow or operator scenario is blocked until this lands?
- Does this strengthen control-plane credibility, or only infrastructure surface area?
- Does this keep the local preview path intact?
- Is this on the real runtime path, or is it packaging/polish that can wait?
- What architectural boundary must remain unchanged?
  - [ ] `HiveAgent` remains the single runtime model
  - [ ] upper layers still depend on `AgentPool`
  - [ ] gateway remains control-plane oriented
  - [ ] core runtime stays business-agnostic

## Notes

Link related docs, issues, or screenshots here.
