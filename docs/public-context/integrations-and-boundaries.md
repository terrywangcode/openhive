# Integrations and Boundaries

## Purpose

This file defines how public-facing properties may describe integrations and boundaries.

## Integration Rules

- mention only integrations that are implemented, documented, and intended for public mention
- keep wording concrete
- do not imply universal interoperability
- do not imply identical maturity across all integrations

## Boundary Rules

- do not describe internal-only mechanisms as public APIs
- do not expose secret-handling details beyond safe public explanation
- preserve the architectural rule that gateway flows are LLM-free unless explicitly documented otherwise
- keep scope-isolation language factual and conservative

## Writer Guidance

When describing integrations:
- say what category of system is supported
- say when a specific integration is documented
- preserve real conditions and limitations
