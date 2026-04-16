# OpenHive Private Docs Boundary

This document explains how OpenHive splits public documentation from the
private maintainer-only companion docs repo.

Use this guide when deciding whether a design note, roadmap draft, or KB output
belongs in the public repository or should stay private.

## Repository Model

OpenHive uses two documentation surfaces:

- `docs/` in this repository for public, contributor-facing, and operator-facing
  documentation
- a private companion docs repo that is typically checked out locally at
  `../openhive-internal-docs/`

The public repository must stay understandable without the private companion
repo being present.

## What Must Stay Public

Keep material in `docs/` when outside contributors need it to develop, review,
operate, or extend OpenHive correctly.

Typical public material:

- architecture invariants and supported boundaries
- contributor workflows and maintainer process
- public roadmap, release semantics, and compatibility policy
- operator-facing setup, deployment, and runtime contracts
- public extension, marketplace, and channel concepts

## What Can Stay Private

Keep material in the companion repo when it is high-churn, sensitive, or not
required for external contributors to participate safely.

Typical private material:

- product strategy, founder planning, and internal operating notes
- partner-specific or customer-specific context
- unpublished security and deployment detail
- pre-commit planning drafts and internal checklists
- the LLM-maintained knowledge base under `../openhive-internal-docs/kb`

## KB Policy

`../openhive-internal-docs/kb` should stay private by default.

Reasons:

- it is a derivative, LLM-authored working corpus rather than a stable public
  contract
- it can restate unpublished strategy, roadmap, or security notes from the
  companion repo
- it contains high-churn source notes, audits, and prompt workflows that are
  useful for maintainers but noisy for public contributors

Keep the KB if it is helping maintainers reason about the codebase, but do not
treat it as the public documentation surface.

When a KB page produces a stable conclusion that contributors need, promote it
manually into `docs/` as a curated public document instead of publishing the
entire corpus.

## Promotion Rule

If a private note changes any of the following, update public docs in the same
working session:

- architecture boundaries
- contributor expectations
- operator-visible behavior
- public roadmap or release meaning
- extension or API contracts

Private notes may lead the thinking, but `docs/` must carry the public result.

## Local Path Conventions

The recommended local layout is:

```text
parent/
  openhive/
  openhive-internal-docs/
  openhive-maintainer.code-workspace
```

KB tooling also supports overrides through:

- `OPENHIVE_INTERNAL_DOCS_ROOT`
- `OPENHIVE_KB_ROOT`

Use those variables if the private repo lives somewhere else on disk.

Maintainers using VSCode should prefer a multi-root workspace that opens both
`openhive/` and `openhive-internal-docs/` rather than moving the private repo
back under the public repo.
