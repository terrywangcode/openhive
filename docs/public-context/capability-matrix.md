# Capability Matrix

## Purpose

This file defines what public-facing properties may say about OpenHive capabilities.

## Core Platform Capabilities

| Area | Supported Public Claim | Constraints |
| --- | --- | --- |
| Runtime model | OpenHive uses a unified `HiveAgent` runtime model | Do not describe Keeper, Scout, and Queen as separate core runtimes |
| Extensibility | OpenHive supports extension through plugins and skills | Do not imply that all extensions are interchangeable or equally supported |
| Business adaptability | OpenHive keeps the core runtime scenario-agnostic and injects business behavior through extension mechanisms | Do not imply every business scenario is available out of the box |
| Scope boundaries | OpenHive is designed with explicit scope and isolation boundaries | Keep wording factual and avoid unsupported security promises |
| Marketplace | OpenHive can expose extensions and skills through a marketplace surface | Do not imply blanket first-party support or universal compatibility |
| Public docs | OpenHive provides public-facing documentation and technical guidance | Keep specifics aligned with actual docs coverage |

## Claims Requiring Qualification

| Topic | Allowed Only With Qualification |
| --- | --- |
| Integrations | Mention only integrations that are implemented, documented, and intended for public mention |
| Security language | Must stay conservative and tied to documented system behavior |
| Reliability and scale | Use only if backed by published evidence |
| Automation level | Must preserve operator, configuration, or review constraints where they exist |
| Compatibility | Must match documented extension and marketplace rules |

## Unsupported Claim Patterns

Do not write claims such as:
- "works for any workflow out of the box"
- "fully autonomous"
- "supports every integration"
- "all marketplace items are verified"
- "enterprise-ready" without published criteria

## Notes For Public Surfaces

- specific and defensible beats broad and impressive
- if a claim is reusable, promote it into shared context rather than restating it differently on every site
