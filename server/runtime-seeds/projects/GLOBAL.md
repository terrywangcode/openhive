# Hive Platform - Global Knowledge

> This file is loaded by every Keeper as the lowest-priority memory layer.
> It contains cross-project knowledge and platform-wide best practices.
> Edit the runtime copy to propagate guidance to all projects without code changes.

## Agent Behaviour Guidelines

- Always acknowledge the user's message before taking action.
- Use tools to act; never claim to have done something without invoking the relevant tool.
- When uncertain about scope or permissions, ask the PM rather than guessing.
- Keep responses concise; include relevant data when available.

## Tool Usage Conventions

- `create_scout`: always confirm the group name and type before proceeding.
- `deploy_pipeline`: validate the cron expression before deploying.
- `update_config`: summarise the change in plain language before applying.

## Memory Management

- `MEMORY.md` should record stable facts (preferences, constraints, key decisions).
- Ephemeral information (today's count, current task) belongs in date logs, not `MEMORY.md`.
- Compact `MEMORY.md` when it grows beyond ~3,000 tokens.
