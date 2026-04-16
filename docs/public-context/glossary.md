# Glossary

## HiveAgent

The unified runtime model used by OpenHive. Public-facing content must describe Keeper, Scout, and Queen as configured instances, roles, or runtime configurations rather than separate core runtime classes.

## Keeper

A configured OpenHive agent role. Public wording must not imply Keeper is a separate runtime architecture.

## Scout

A configured OpenHive agent role. Public wording must not imply Scout is a separate runtime architecture.

## Queen

A configured OpenHive agent role. Public wording must not imply Queen is a separate runtime architecture.

## Plugin

An extension mechanism for adding business-specific or integration-specific behavior to OpenHive while keeping the core runtime scenario-agnostic.

## Skill

A packaged capability or behavior unit used with the platform. Public wording should stay consistent with actual product and marketplace semantics.

## Marketplace

The extension and skill discovery surface for OpenHive. Marketplace presentation does not redefine platform truth, compatibility rules, or support guarantees.

## Runtime

The core execution layer that governs agent behavior, lifecycle, orchestration, and system boundaries.

## Scenario-Agnostic

A design principle meaning OpenHive core runtime behavior is not hard-coded to one business scenario. Business-specific behavior is added through extension mechanisms.

## ScopedDB

The scoped data-access boundary used by the platform. Public-facing technical explanations may refer to scope isolation without exposing unnecessary internal details.

## AgentPool

The abstraction for agent lifecycle operations. Public-facing content should not over-focus on implementation details, but should preserve the idea of controlled lifecycle management.

## Gateway

An integration-facing boundary in the system. Public wording must remain consistent with the rule that gateway flows are LLM-free unless explicitly documented otherwise.

## Scope Isolation

A platform property that keeps operations and data access constrained to the correct scope or tenant boundary.

## Writing Rules

- use these terms consistently across site, marketplace, and docs
- do not invent alternate names for core concepts without a good reason
- if a public term is missing, add it here before reusing it widely
