# Dashboard UI/UX Refactor Issue Tracker

This document records the GitHub tracking structure for the dashboard UI/UX
refactor program.

Use it together with:

- `design-prototypes/dashboard-concept-v2_1/DESIGN_SYSTEM.md`
- `design-prototypes/dashboard-concept-v2_1/PROTOTYPE_TO_PRODUCTION_MAPPING.md`
- `design-prototypes/dashboard-concept-v2_1/IMPLEMENTATION_TASK_CHECKLIST.md`
- `design-prototypes/dashboard-concept-v2_1/FOUNDATION_SUBTASK_BREAKDOWN.md`
- `web/DASHBOARD_UI_HARNESS.md`

## Milestone

- `Dashboard UI/UX Refactor`
  - `https://github.com/terrywangcode/openhive/milestone/12`
  - Status: completed for the original tracked issue set (`#219`-`#227`)

## Epic

- `#219` Dashboard UI/UX Refactor: Unified Management Console System
  - `https://github.com/terrywangcode/openhive/issues/219`
  - Status: `CLOSED`

## Child Issues

- `#220` Dashboard UI/UX Refactor: Tokens And Base Theme
  - `https://github.com/terrywangcode/openhive/issues/220`
  - Status: `CLOSED`
- `#221` Dashboard UI/UX Refactor: Authenticated Shell And Navigation
  - `https://github.com/terrywangcode/openhive/issues/221`
  - Status: `CLOSED`
- `#222` Dashboard UI/UX Refactor: Shared Dashboard UI Primitives
  - `https://github.com/terrywangcode/openhive/issues/222`
  - Status: `CLOSED`
- `#223` Dashboard UI/UX Refactor: Shared Data Table And List System
  - `https://github.com/terrywangcode/openhive/issues/223`
  - Status: `CLOSED`
- `#224` Dashboard UI/UX Refactor: Projects Page Migration
  - `https://github.com/terrywangcode/openhive/issues/224`
  - Status: `CLOSED`
- `#225` Dashboard UI/UX Refactor: Project Workspace Migration
  - `https://github.com/terrywangcode/openhive/issues/225`
  - Status: `CLOSED`
- `#226` Dashboard UI/UX Refactor: Usage And Audit Migration
  - `https://github.com/terrywangcode/openhive/issues/226`
  - Status: `CLOSED`
- `#227` Dashboard UI/UX Refactor: Settings And Admin Normalization
  - `https://github.com/terrywangcode/openhive/issues/227`
  - Status: `CLOSED`

## Current State

The original dashboard UI/UX refactor tracking set has already been completed
and closed on GitHub.

Use this tracker now as:

- a historical record of the completed refactor program
- a reference point for future dashboard follow-up work
- a place to add new dashboard issues only if a new rollout phase starts

## Usage Guidance

- Treat `#219` as the parent tracking issue.
- Link implementation PRs to the relevant child issue instead of only to the
  epic.
- Use the milestone to view aggregate progress for the dashboard rollout.
- For engineering-claimable work slices under `#220` to `#223`, use
  `design-prototypes/dashboard-concept-v2_1/FOUNDATION_SUBTASK_BREAKDOWN.md`.
- Issues `#220` to `#223` now mirror those suggested PR slices in their GitHub
  bodies, so engineers can claim work directly from GitHub as well.
- If a new dashboard module or shared primitive becomes necessary, add a new
  child issue under the same milestone and update this tracker.
