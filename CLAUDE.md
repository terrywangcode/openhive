# Claude Code Entry

Claude Code should use the shared repository instruction hierarchy instead of a
separate policy file.

Read in this order before making changes:

1. `AGENTS.md`
2. `LESSONS.md`
3. The nearest scoped `AGENTS.md`
4. Internal docs if the task depends on architecture or product behavior

Repo-wide policy is defined in `AGENTS.md`.
Do not duplicate, weaken, or override it here.

Claude-specific usage:

- Use the same commands, constraints, and testing workflow defined in `AGENTS.md`.
- Prefer `LESSONS.md` for confirmed environment quirks and non-obvious fixes.
- Prefer repo-local workflows under `codex-skills/` for repeated tasks instead of improvising from scratch.
- Use `codex-skills/openhive-review-workflow/SKILL.md` for review, audit, and release-hardening tasks.
- Use `codex-skills/openhive-public-surfaces/SKILL.md` for website, marketplace, and public-doc maintenance.
- Use `docs/prompts/README.md` if you want copy-paste prompt entrypoints for the repo-local workflows.
- Keep this file minimal; if a rule matters for all agents, move it to `AGENTS.md`.
