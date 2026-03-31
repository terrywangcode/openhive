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
- Keep this file minimal; if a rule matters for all agents, move it to `AGENTS.md`.
