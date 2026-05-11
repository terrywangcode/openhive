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

### 2026-05-11 - Pre-public repository hardening checklist added

Affected surfaces:
- site
- marketplace
- docs

What changed:
- public repo onboarding now points at the real GitHub repository URL and owner
- `SECURITY.md`, `CODE_OF_CONDUCT.md`, and `docs/pre-public-checklist.md`
  define the public-preview security, conduct, and visibility-flip gates
- preview release gates now require the pre-public checklist before changing
  repository visibility or announcing a public preview
- Kubernetes preview docs and manifests now point at the GHCR owner that the
  image publishing workflow derives from the GitHub repository owner

Public-content impact:
- downstream public pages should link security reports to the private
  vulnerability path instead of public issues
- launch copy should avoid implying the repository is ready to flip public
  until full-history secret scanning, Actions artifact review, and GitHub
  settings checks are complete

Required follow-up:
- review website and marketplace footer/community links for `SECURITY.md`,
  `CODE_OF_CONDUCT.md`, and the public preview checklist
- after the repository is public, confirm branch protection, required checks,
  secret scanning alerts, and private vulnerability reporting in GitHub settings

Status:
- pending

### 2026-05-10 - Preview and production-grade claims tightened

Affected surfaces:
- site
- marketplace
- docs

What changed:
- README and positioning copy now describe the current public line as a
  self-hosted preview with a path toward production-facing operations instead
  of implying GA-level production readiness
- Business Operations readiness wording now distinguishes default release proof
  lanes from explicitly requested expansion ecosystem lanes

Public-content impact:
- downstream public pages should avoid saying OpenHive is fully production-grade
  or GA-ready until the documented release, trust-boundary, and live proof gates
  are clean for the claimed runtime path and integrations

Required follow-up:
- review website hero, feature, security, and marketplace trust copy before
  publishing product-grade claims

Status:
- pending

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

### 2026-04-16 - Preview onboarding docs now distinguish optional sandbox setup

Affected surfaces:
- site
- marketplace
- docs

What changed:
- onboarding and positioning docs now spell out that sandbox-backed dev-task
  review is optional in the preview local path
- public wording now reinforces that stronger secret-boundary claims belong to
  explicitly relay-backed runtime paths, not every local sandbox mode

Public-content impact:
- getting-started, feature, and trust-language copy should avoid implying that
  the sandbox is required for first-run setup or that all sandbox modes share
  the same trust guarantees

Required follow-up:
- review any downstream setup guides or feature summaries that mention sandbox
  workflows, preview setup, or relay-backed trust boundaries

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
