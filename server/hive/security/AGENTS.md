# Security Module

## What This Directory Is
Security utilities. Prompt injection protection + secret placeholder resolution.

## Key Files
- `content_wrapper.py` — ExternalContentWrapper: wraps external data before LLM ingestion
- `credential_resolver.py` — ${ENV_VAR} placeholder resolution

## Red Lines
- `content_wrapper.wrap()` receives `task_description` from the caller.
  **NEVER** hardcode business terms ("ticket triage", vertical taxonomies, etc.) in wrap().
- `credential_resolver.resolve()` reads ONLY from `os.environ`.
  **NEVER** read secrets from files, DB, or network.
- Resolved real secrets MUST NEVER be written to logs. Filter before any structlog `bind()` call.
