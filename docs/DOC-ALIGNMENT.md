# OpenHive Document Alignment Notes

This document records the current alignment rules between:

- public, tracked product/platform docs under `docs/`
- historical design and planning material in the private companion docs repo

It exists because OpenHive is transitioning from a private, channel-specific
prototype into a broader extension-driven platform preview, while some older
design documents still use earlier naming and milestone conventions.

This file is the tracked reference that future docs should follow.

Start here when updating older planning or onboarding docs, then cross-check:

- `docs/VERSIONING.md`
- `docs/ROADMAP.md`
- `docs/EXTENSIONS.md`
- `docs/MARKETPLACE.md`
- `docs/MARKETPLACE-API.md`
- `docs/CHANNELS.md`
- `docs/IMPLEMENTATION-BACKLOG.md`
- `docs/ISSUE-DRAFTS.md`
- `docs/ARCHITECTURE.md`

## Why This Exists

Several older documents were written before the current public release strategy
was defined.

Those documents are still useful, but they may use:

- legacy stage labels such as `v1.x`, `v2.x`, `v3.x`
- provider-specific wording that reflects the current baseline rather than the
  future target architecture
- early-prototype assumptions about Keeper, Scout, Dashboard, and
  containerization

Without an explicit alignment note, those older terms are easy to misread as
today's public platform commitments.

## Source-Of-Truth Order

When documents appear to disagree, use this order:

1. `AGENTS.md`
2. `docs/ARCHITECTURE.md`
3. `docs/VERSIONING.md`
4. `docs/ROADMAP.md`
5. `docs/EXTENSIONS.md`
6. newer tracked design docs under `docs/`
7. historical or local design material from the private companion docs repo

For release positioning and version meaning, `docs/VERSIONING.md` and
`docs/ROADMAP.md` win over older internal stage labels.

## Public Versioning Rule

OpenHive now follows this public versioning direction:

- `0.x` = preview and platform-forming releases
- `1.0.0` = stable GA only after the full platform scope is implemented and
  proven stable

Therefore:

- old internal references to `v1.0`, `v1.1`, `v1.2`, `v2.0`, or `v3.0` should
  usually be read as historical planning phases
- they should not be copied into new public docs as release promises

## Legacy Stage Label Mapping

The older internal planning docs often used stage labels like this:

| Legacy label | Historical meaning | How to interpret it now |
| --- | --- | --- |
| `v1.x` | single-machine / early-prototype evolution | maps to early preview-era platform work, before stable GA |
| `v2.x` | containerization era | maps to post-preview container/runtime scaling work |
| `v3.x` | platform/ecosystem era | maps to later extension/marketplace ecosystem growth |

Use the capability stage, not the old number, when writing new docs.

## Keeper / Scout Interpretation Rule

Older docs often describe `Keeper` and `Scout` as if they were the primary
platform architecture.

Read them now as:

- official agent archetypes
- current product-facing entry modes
- trust-boundary patterns

Do not treat them as the only future interaction model.

The platform direction is:

- `HiveAgent` remains the only runtime
- interaction modes become more general
- channel/provider support becomes more general
- Keeper and Scout remain useful archetypes on top of that model

## Feishu Baseline Interpretation Rule

Many current onboarding, identity, routing, and security docs are
Feishu-specific because Feishu is the current implementation baseline.

Read those docs as:

- authoritative for the current Feishu path
- not a statement that OpenHive will remain permanently Feishu-only

The long-term direction is provider-neutral channel abstractions with adapters
for providers such as Feishu, DingTalk, Telegram, and Discord.

New docs should be careful to distinguish:

- current implementation baseline
- future platform direction

## Containerization Interpretation Rule

Older docs may refer to a `v2.0` containerization transition or baseline.

In new docs, prefer language such as:

- preview-era containerization baseline
- current containerization transition
- current Kubernetes baseline

This avoids implying that OpenHive is already on a public `v2.0` line.

## Sandbox Interpretation Rule

Docs about the sandbox and dev-task lane should distinguish:

- the baseline `preview_local` onboarding path, which is backend + dashboard
  from source
- the optional sandbox operator workflow for Keeper-driven project dev tasks
- the default `codex_cli` sandbox coding path
- the explicit `relay_helper` proof path used for stronger relay-backed
  trust-boundary validation

New docs should not imply that:

- the sandbox is required for first-run preview onboarding
- every sandbox runtime path is relay-backed
- gateway-only vendor-secret residency has already been proven for the default
  local sandbox path

## Marketplace And Extension Interpretation Rule

Older docs may talk about:

- Skill Marketplace
- PM-installed skills
- Feishu-driven install flows

New docs should use the broader platform model:

- `extension` is the umbrella term
- `plugin`, `skill pack`, `bundle`, and `blueprint` are extension types
- marketplace flows should be described in terms of local and community
  marketplace layers

## Practical Writing Rules For New Docs

When writing or updating docs:

- do not use old internal version labels as public release numbers
- do not use `Feishu-first` as the public product positioning
- explicitly call something "Feishu baseline" or "current Feishu path" when it
  only describes the current implementation baseline
- explicitly call something "historical" or "legacy stage label" if it comes
  from an older internal plan
- use `extension` terminology instead of only `skill marketplace` terminology
- describe Keeper and Scout as archetypes or current entry modes when talking
  about the future platform

## Notes About The Private Companion Docs Repo

The private companion docs repo may contain planning material, design drafts,
and internal KB outputs that are useful for maintainers but not appropriate for
the public repository.

That means:

- useful design corrections may happen there first
- but tracked source-of-truth updates must still be reflected under `docs/`
  when they affect public platform understanding
- public docs should never require outside contributors to read the private repo

See [`docs/private-docs-boundary.md`](private-docs-boundary.md) for the
public-vs-private split and the KB retention rule.

## Related Docs

- `docs/VERSIONING.md`
- `docs/ROADMAP.md`
- `docs/EXTENSIONS.md`
- `docs/MARKETPLACE.md`
- `docs/MARKETPLACE-API.md`
- `docs/CHANNELS.md`
- `docs/IMPLEMENTATION-BACKLOG.md`
- `docs/ISSUE-DRAFTS.md`
- `docs/ARCHITECTURE.md`
- `docs/private-docs-boundary.md`
