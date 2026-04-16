# OpenHive Public Context Index

This directory is the shared public-facing product context for OpenHive web properties.

## Purpose

Use these files as the canonical public context for:
- `openhive-site`
- `openhive-marketplace`
- public docs maintained in this repository

This directory exists to keep product truth, public wording, and reusable claims aligned across all public-facing surfaces.

## Source of Truth Rules

- Product runtime behavior is owned by the main OpenHive source tree.
- Public-safe product framing is maintained here for reuse across sites.
- Internal-only design notes, roadmap details, and unreleased features must not be added here.
- If product truth changes, update this directory before or alongside downstream site updates.

## Read Order

For agents and contributors working on public-facing content:

1. `index.md`
2. `glossary.md`
3. `claims-policy.md`
4. task-specific files such as:
   - `product-overview.md`
   - `capability-matrix.md`
   - `plugin-skill-model.md`
   - `public-architecture.md`
   - `faq-source.md`

## Primary Public Themes

Use these themes consistently:
- general-purpose business agent platform
- scenario-agnostic runtime
- one unified `HiveAgent` runtime model
- extensibility through plugins and skills
- clear system boundaries and scoped access
- public docs, marketplace, and website surfaces built on shared product truth

## Maintenance

If you discover a repeated public-content ambiguity:
- resolve it here first
- then sync this directory into consumer repos
