# OpenHive Versioning Policy

OpenHive uses a staged versioning policy that reflects platform maturity rather
than raw implementation velocity.

Related docs:

- `docs/ROADMAP.md` for the planned milestone sequence
- `docs/DOC-ALIGNMENT.md` for how this version policy overrides older internal
  stage labels
- `docs/ARCHITECTURE.md` for the architecture constraints that remain stable
  across versions

## Why OpenHive Uses `0.x` First

OpenHive is still moving from:

- a private, channel-specific prototype
- into a public, extension-driven, multi-channel Agent platform

During this phase, the project is still shaping:

- extension contracts
- capability contracts
- channel/provider contracts
- marketplace contracts
- governed execution contracts

Those are core platform contracts. Until they stabilize, `0.x` is the honest
version line.

## Release Stages

### `0.x` - Preview And Platform Formation

Use `0.x` while any of the following is still materially changing:

- extension manifest shape
- capability registry shape
- workspace task execution contract
- channel adapter contract
- marketplace sync/install contract
- approval and lineage model

`0.x` does not mean "toy". It means:

- useful
- testable
- documentable
- still contract-forming

### `1.0.0` - Stable Platform Release

Release `1.0.0` only when OpenHive is:

- feature-complete for the planned platform surface
- stable under representative workloads
- documented for operators, admins, extension authors, and users
- safe enough to recommend without heavy caveats

The full maintainer-only gate for `1.0.0` lives in the private companion docs
repo. Public release meaning stays defined by this file and `docs/ROADMAP.md`.

### `1.x` - Compatible Expansion

Use `1.x` for:

- new built-in capabilities
- new providers
- new official bundles
- UX improvements
- backward-compatible policy and marketplace improvements

### `2.x` And Beyond

Use a new major version only when OpenHive intentionally breaks a core public
contract, such as:

- extension ABI
- capability API
- channel provider API
- workspace task contract

## Suggested Tags During The Current Phase

Recommended version progression for the current platform work:

- `0.3.0-dev`
- `0.5.0-alpha`
- `0.6.0-alpha`
- `0.8.0-alpha`
- `0.9.0-preview`
- `1.0.0`

These names communicate increasing confidence without overstating stability.

## Stability Labels

OpenHive can combine semantic versions with stability labels:

- `-dev` for internal engineering checkpoints
- `-alpha` for incomplete but usable milestones
- `-preview` for external design-partner evaluation
- `-rc` for release candidates before `1.0.0`

Examples:

- `0.3.0-dev`
- `0.6.0-alpha`
- `0.9.0-preview`
- `1.0.0-rc1`

## Feature Complete Is Not Enough For `1.0`

AI coding can compress implementation time dramatically, but it does not remove
the need for:

- compatibility review
- permission review
- upgrade testing
- multi-provider testing
- long-running soak tests
- extension lifecycle testing

For OpenHive, `1.0` means:

- the planned platform features exist
- and they are operationally trustworthy

## Public Communication Guidance

When communicating externally:

- describe current releases as preview releases while on `0.x`
- avoid implying long-term API or ABI stability before `1.0`
- treat `1.0` as a credibility milestone, not a marketing deadline
