# Vendored `llm-knowledge-base`

This directory is a vendored fallback copy of the shared `llm-knowledge-base` Codex skill.

Use it when:

- a developer has not installed the shared skill under `$CODEX_HOME/skills/llm-knowledge-base`
- OpenHive KB wrappers need to keep working in a fresh public-repo checkout

Preferred source of truth:

- the shared Codex skill installation under `$CODEX_HOME/skills/llm-knowledge-base`
- or `~/.codex/skills/llm-knowledge-base` when `CODEX_HOME` is unset

In OpenHive:

- repo-level wrappers under `scripts/` try the shared skill first
- if the shared skill is missing, they fall back to this vendored copy

Contents kept here:

- reusable KB scripts used by OpenHive wrappers
- minimal template files required by those scripts

When updating:

- prefer updating the shared skill first
- then sync the relevant scripts/templates into this vendored fallback
- keep this copy minimal so it remains easy to audit and refresh
