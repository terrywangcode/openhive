# Public Architecture

## Purpose

This file provides a public-safe explanation of OpenHive architecture for websites, docs, and overview pages.

## Public Architecture Summary

OpenHive is built around a unified agent runtime with explicit boundaries between:
- core runtime behavior
- scoped data access
- extension mechanisms
- integration-facing surfaces
- public marketplace and documentation layers

## Public Architecture Principles

- `HiveAgent` is the single runtime model
- configured agent roles are not separate runtime architectures
- business-specific behavior belongs outside the core runtime
- scoped access and isolation are platform-level concerns
- lifecycle operations are managed through platform abstractions
- gateway flows maintain strict boundaries

## Public-Safe Explanations

You may say:
- OpenHive uses a unified runtime model for agents
- OpenHive keeps core runtime behavior scenario-agnostic
- OpenHive adds business-specific behavior through plugins and skills
- OpenHive is designed around explicit system boundaries and scoped access

You should not say here:
- sensitive implementation details
- unreleased architectural plans
- internal-only assumptions
- stronger claims about security, autonomy, or compatibility than current public docs support

## Relationship To Technical Docs

This file is a public abstraction layer.

Detailed product behavior should still be explained in:
- technical docs under `docs/`
- code-adjacent docs
- source code and runtime contracts where appropriate
