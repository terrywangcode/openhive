# OpenHive Dashboard Concept v2.3 IA Notes

This document describes the latest information-architecture pass applied to
`design-prototypes/dashboard-concept-v2_2`.

The prototype folder remains `v2_2` for continuity, but the current structure
reflects a `v2.3` console-IA refinement on top of the original `v2.2` screens.

## Intent

This prototype is not production UI. It is a management-console reference for
the authenticated OpenHive dashboard.

The goal of the `v2.3` pass is to answer three recurring UX problems:

- where project configuration should live
- where monitoring and investigation should begin
- how admin-level governance should be discoverable without long-page hunting

## Core IA Principles

### 1. One console, not many tools

All authenticated surfaces should feel like one console system:

- one sidebar
- one top app bar
- one content canvas
- one surface grammar

New modules should extend the same shell instead of inventing page-specific
layouts.

### 2. First-class modules belong in first-class navigation

Top-level modules should be visible in the sidebar if they are meaningful
dashboard destinations:

- `Projects`
- `Usage`
- `Audit`
- `Extensions`
- `Settings`
- `Admin`

This avoids hiding important destinations behind generic settings buckets or
deep contextual links.

### 3. Project config belongs in the project workspace

Project-specific configuration should not live in global settings.

Project-scoped items such as:

- Keeper route
- Scout bindings
- project AI defaults
- extension assignments
- project usage

should stay inside the project workspace.

### 4. Settings stays intentionally narrow

`Settings` is for the signed-in user only:

- password
- language preference

It should also redirect users clearly to the correct surfaces for anything that
is not account-scoped.

### 5. Monitoring pages should start with anomalies, not reports

Global monitoring surfaces should begin by answering:

- what changed
- what needs attention
- where the operator should go next

That is why `Usage` now leads with anomaly cards and drill-down routes instead
of only charts or totals.

### 6. Admin should read like a control plane

`Admin` should expose distinct modules, not a single long kitchen-sink page.

The `v2.3` pass groups admin work into:

- runtime
- maintenance
- AI and providers
- users and access

## Console Map

### Global navigation

- `projects.html` - resource-oriented landing page for all project workspaces
- `usage.html` - global usage monitoring and anomaly triage
- `audit.html` - governed review queue for project and platform changes
- `extensions.html` - catalog, source health, and extension governance
- `settings.html` - account-only preferences and security
- `admin.html` - platform control plane

### Project workspace model

`project-detail.html` is intentionally a workspace, not a random detail page.

Its secondary navigation is grouped by operator intent:

- `Home`
  - `Overview`
- `Operate`
  - `Local Chat`
  - `Sessions`
  - `Runs`
- `Govern`
  - `Prompt Review`
  - `Dev Tasks`
  - `Audit` link
- `Configure`
  - `Project Settings`
  - `Extensions` link
- `Observe`
  - `Usage`

This is the main difference from the earlier flat tab strip.

## Page Responsibilities

### `projects.html`

Primary responsibility:

- help users find or create a project quickly

What belongs here:

- project list
- setup status
- activity summary
- explicit open/audit actions

What does not belong here:

- deep project configuration forms
- dense global admin operations

### `project-detail.html`

Primary responsibility:

- provide one stable place for project-scoped operation, governance,
  configuration, and observation

Important design move in `v2.3`:

- a shortcut row appears directly under grouped workspace navigation so the
  user can jump into the most common tasks without interpreting all tabs first

### `usage.html`

Primary responsibility:

- begin monitoring from anomalies and drill-down routes

Page order:

1. anomaly monitor
2. drill-down routes
3. top project breakdown
4. trend and model confirmation
5. guardrails

This keeps the page operational instead of report-like.

### `audit.html`

Primary responsibility:

- make governed changes reviewable fast

What belongs here:

- filters
- record list
- selected inspector
- explicit approve/reject path

### `extensions.html`

Primary responsibility:

- make extension discovery and governance readable in the same place

Important design moves in `v2.3`:

- sticky section nav
- priority cards before the catalog
- blast-radius chips on catalog cards
- clearer separation between install actions and assignment actions

### `extension-detail.html`

Primary responsibility:

- own sensitive extension actions

What belongs here:

- install state
- assignment workflow
- source lineage
- trust and review posture
- rollout guidance

### `settings.html`

Primary responsibility:

- keep account settings intentionally narrow

Important design moves in `v2.3`:

- shortcut cards explain both what belongs here and what explicitly does not
- direct links send users to project or admin surfaces instead of forcing them
  to infer the correct destination

### `admin.html`

Primary responsibility:

- function as a platform control plane

Important design moves in `v2.3`:

- sticky section nav
- overview cards for major admin modules
- clearer grouping of runtime, maintenance, AI/provider policy, and access

## Where Things Should Be Found

Use this as the placement rule of thumb.

- Project channels or Keeper designation -> `project-detail.html` / `Project Settings`
- Project prompt approval -> `project-detail.html` / `Prompt Review` or `audit.html`
- Project runtime investigation -> `project-detail.html` / `Runs` or `Sessions`
- Global cost spike -> `usage.html`
- Platform change review -> `audit.html`
- Extension trust or source health -> `extensions.html`
- Extension assignment -> `extension-detail.html` or project settings
- Password or language -> `settings.html`
- Provider secrets, invite codes, Queen monitor -> `admin.html`

## Files In This Prototype

- `index.html` - redirects to `projects.html`
- `projects.html` - project index and mock create-project flow
- `project-detail.html` - grouped project workspace
- `usage.html` - anomaly-first global usage console
- `audit.html` - review queue and inspector
- `extensions.html` - catalog plus governance
- `extension-detail.html` - detailed extension management
- `settings.html` - account-only settings
- `admin.html` - platform control plane
- `styles.css` - shared prototype visual system
- `app.js` - sidebar state, project tab switching, and mock project modal

## How To Review

Run a static server from the repo root:

```bash
python3 -m http.server 9000
```

Then open:

- `http://localhost:9000/design-prototypes/dashboard-concept-v2_2/`
- `http://localhost:9000/design-prototypes/dashboard-concept-v2_2/projects.html`
- `http://localhost:9000/design-prototypes/dashboard-concept-v2_2/project-detail.html`
- `http://localhost:9000/design-prototypes/dashboard-concept-v2_2/usage.html`
- `http://localhost:9000/design-prototypes/dashboard-concept-v2_2/extensions.html`
- `http://localhost:9000/design-prototypes/dashboard-concept-v2_2/admin.html`

## Review Checklist

- Can a new user find project configuration without guessing?
- Does global monitoring start from anomalies instead of static reporting?
- Does `Admin` feel like a control plane with modules, not one long misc page?
- Does `Settings` stay narrow and redirect correctly?
- Are `Extensions` discoverable as both a catalog and a governance surface?
- Does the whole prototype still read as one calm management console?
