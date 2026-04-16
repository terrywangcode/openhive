# FAQ Source

## Purpose

This file stores reusable source answers for FAQ-style public content across the website, marketplace, and docs.

## What is OpenHive?

OpenHive is a general-purpose business agent platform built around a unified runtime and an extension model based on plugins and skills.

## How is OpenHive different from a single-purpose agent app?

OpenHive keeps the core runtime scenario-agnostic. Business-specific behavior is added through plugins and skills rather than hard-coded into separate runtime architectures.

## Are Keeper, Scout, and Queen different runtimes?

No. They are configured instances or roles within the same `HiveAgent` runtime model, not separate agent runtime classes.

## What can users extend?

OpenHive can be extended through plugins and skills, subject to platform boundaries and compatibility rules.

## What is the marketplace for?

The marketplace is the public discovery surface for extensions and skills. It helps users find capabilities, but it does not replace platform truth or compatibility rules.

## Does OpenHive include every capability by default?

No. Public-facing content should distinguish between:
- core platform behavior
- extension-based capabilities
- documented integrations
- future or experimental ideas that are not yet public product behavior

## How should public pages describe architecture?

Use public-safe language about the unified runtime, extension model, and explicit system boundaries. Do not expose internal-only implementation details.

## Maintenance Rule

If the same question appears in multiple public properties, answer it here first and then reuse it downstream.
