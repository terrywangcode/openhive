# Changelog for Web Properties

## Purpose

Track product changes that may require updates to:
- `openhive-site`
- `openhive-marketplace`
- public docs maintained in this repository

## Entry Template

### YYYY-MM-DD - Short Title

Affected surfaces:
- site
- marketplace
- docs

What changed:
- concise product-facing change

Public-content impact:
- what statements, FAQs, screenshots, or docs may need review

Required follow-up:
- exact pages, shared-context files, or repos to update

Status:
- pending | synced | not needed

## Entries

### 2026-04-16 - Sandbox coding path wording aligned with product truth

Affected surfaces:
- site
- marketplace
- docs

What changed:
- public-safe product context now treats the sandbox dev-task lane as an
  optional operator workflow, not a required preview onboarding step
- docs now distinguish the default governed local coding path from the explicit
  relay-backed proof path for stronger trust-boundary claims

Public-content impact:
- any public copy that mentions sandbox workflows or secret-boundary behavior
  should avoid implying that every runtime path has the same relay-backed trust
  guarantees

Required follow-up:
- review sandbox, trust-boundary, and preview-setup wording in downstream web
  properties before the next sync or release note pass

Status:
- pending

### 2026-04-16 - Shared public context introduced

Affected surfaces:
- site
- marketplace
- docs

What changed:
- a shared public-facing context layer is now defined in `docs/public-context/`

Public-content impact:
- downstream repos can sync terminology, capability framing, and claims rules from one source

Required follow-up:
- add the public-surface automation scripts
- sync context into `openhive-site`
- sync context into `openhive-marketplace`

Status:
- pending
