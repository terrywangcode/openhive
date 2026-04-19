# OpenHive Structural Spec Template

Use this template when converting rough requirements into an OpenHive-ready
implementation spec.

```markdown
# Structural Spec: <short title>

## 1. Summary

- Problem:
- Desired outcome:
- Primary users/roles affected:
- Assumptions:
- Non-goals:

## 2. Classification

- Goal:
- Initiative:
- Epic(s):
- Existing backlog / issue / protocol references:

For each major item, classify as one of:

- story
- enabler
- bug
- spike

## 3. OpenHive Surfaces Affected

- Backend/runtime:
- Dashboard:
- Shared contracts:
- Kubernetes/deploy:
- Docs/protocol:
- Public surfaces:
- External dependencies / environment:

## 4. Scope Breakdown By Epic

### Epic: <name>

- Type:
- Current status: `open` | `partially_done` | `blocked` | `done` | `duplicate` | `superseded` | `not_reproducible`
- Why it exists:
- In scope:
- Out of scope:
- Dependencies:
- Risks:
- Proof level required: `source_only` | `tested` | `live_proven` | `blocked_by_environment`
- Current truth / evidence already available:
- Missing proof still required:

#### Stories

##### Story: <title>

- As a <user/operator/maintainer>:
- I want:
- So that:
- Acceptance criteria:
  -
- Proof level required:
- Status:

#### Enablers

##### Enabler: <title>

- Purpose:
- Why needed:
- Done when:
- Likely files/surfaces:
- Proof level required:
- Status:

#### Bugs

##### Bug: <title>

- Expected:
- Actual:
- Repro / trigger:
- Likely root cause:
- Fix direction:
- Regression test needed:
- Proof level required:
- Status:

#### Spikes

##### Spike: <title>

- Unknown:
- Question to answer:
- Timebox:
- Output expected:
- Follow-up decision:
- Exit criteria:

#### Tasks

##### Task: <title>

- Owner type needed: backend | frontend | fullstack | devops | docs
- Files/surfaces likely affected:
- Depends on:
- Done when:
- Validation owner / lane:

## 5. Validation Plan

### Unit / Contract

- Verify:
- Minimum pass condition:
- Required for done: yes/no

### Integration

- Verify:
- Minimum pass condition:
- Required for done: yes/no

### E2E / Operator Workflow

- Verify:
- Minimum pass condition:
- Required for done: yes/no

### Smoke / Deployment / Live Proof

- Verify:
- Minimum pass condition:
- Required for done: yes/no
- Environment-gated items:

## 6. Definition Of Done

- Source done means:
- Tested done means:
- Live proven means:
- Still blocked if:

## 7. Recommended Delivery Order

1.
2.
3.

Parallel-safe items:

- 

Must stay serial:

- 

Do not start until:

- 

Protocol / backlog updates required after each completed phase:

- `.artifacts/codex-run-state.md`
- `.artifacts/codex-verification-log.md`
- `.artifacts/codex-backlog-reconciliation.md`

## 8. Ticketization

- Initiative: <title>
  - Epic: <title>
    - Story / Enabler / Bug / Spike: <title>
      - Task: <title>

## 9. OpenHive-Specific Risks And Proof Caveats

- Trust boundaries:
- Secret handling:
- Workspace / filesystem boundaries:
- Provider or network assumptions:
- Places people may overclaim completion:
- Docs that must change if behavior changes:
```
