# Plugin and Skill Model

## Purpose

This file explains the public-facing relationship between the OpenHive platform, plugins, skills, and the marketplace.

## Core Principle

OpenHive keeps the core runtime scenario-agnostic. Business-specific behavior should be added through plugins and skills instead of being hard-coded into the runtime core.

## Plugins

Use "plugin" when referring to:
- business-specific platform extensions
- integration-oriented platform extensions
- functionality added around the core runtime

Public content should emphasize:
- plugins extend the platform
- plugins are not the runtime itself
- plugins must respect platform boundaries and compatibility rules

## Skills

Use "skill" when referring to:
- packaged capabilities
- reusable units of behavior or functionality
- capabilities that may appear in marketplace-facing surfaces

Public content should avoid:
- using "plugin" and "skill" as if they mean exactly the same thing
- implying that every skill has the same maturity, trust level, or permissions

## Relationship To The Marketplace

The marketplace is a discovery and distribution surface for extensions and skills.

The marketplace does not redefine:
- platform architecture
- compatibility constraints
- support level
- trust or review guarantees

## Writer Guidance

When explaining the model, prefer this order:
1. OpenHive platform
2. plugin and skill extension model
3. marketplace discovery and usage

Do not start with marketplace vocabulary if the page is fundamentally about platform capability.
