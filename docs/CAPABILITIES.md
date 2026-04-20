# OpenHive Capability IDs

This document records the first stable built-in capability IDs used by the
backend capability registry in `server/hive/capabilities/registry.py`.

These IDs are intended to stay stable so future policy, bundle, extension, and
assignment layers can reference them without guessing at tool names.

## Built-In Capability Set

| Capability ID | Title | Scope | Purpose |
| --- | --- | --- | --- |
| `communication.message.send` | Send channel messages | `agent` | Deliver outbound user or group messages through channel adapters. |
| `communication.pm.notify` | Notify project PMs | `project` | Send structured PM-facing updates and transparency notifications. |
| `core.data.query` | Query scoped data | `project` | Read project-scoped data through governed query tools. |
| `core.memory.recall` | Recall scoped memory | `agent` | Retrieve relevant persisted memory and local context. |
| `feedback.queue.write` | Write feedback records | `project` | Record governed feedback for downstream analysis and review. |
| `governance.change.review` | Review and approve changes | `project` | Approve or reject governed change proposals and dev-task patches. |
| `platform.agent.restart` | Restart governed agents | `platform` | Restart managed agents through platform control flows. |
| `platform.health.read` | Read platform health | `platform` | Inspect platform health, anomalies, and readiness state. |
| `platform.metrics.read` | Read platform metrics | `platform` | Read platform-level metrics and rollups. |
| `project.config.manage` | Manage project configuration | `project` | Apply governed project configuration updates. |
| `project.pipeline.deploy` | Deploy project pipelines | `project` | Deploy or update governed Forager and pipeline workflows. |
| `project.scout.manage` | Manage scouts | `project` | Create and configure Scout agents for project monitoring. |
| `project.skill.manage` | Manage installed skills | `project` | Install or update project skill assignments. |
| `workspace.command.exec` | Execute governed workspace commands | `workspace_task` | Run argv-based commands inside governed workspace tasks. |
| `workspace.file.read` | Read governed workspace files | `workspace_task` | Inspect governed workspace files through bounded read/list/search. |
| `workspace.file.write` | Write governed workspace files | `workspace_task` | Create or patch governed workspace files inside approved writable roots. |
| `workspace.task.manage` | Manage governed workspace tasks | `workspace_task` | Create, inspect, and collect artifacts from governed workspace tasks. |

## Notes

- Capability IDs are governance-facing identifiers, not end-user labels.
- Tool names remain implementation details and may map to one or more
  capability IDs in later slices.
- Additional capabilities should follow the same lowercase dotted naming
  convention used here.

## Skill Routing Capabilities

Core Scout routing also uses capability-style identifiers in skill metadata to
resolve installed skills without hardcoding package names in `server/skills/core/`.

These routing capabilities are local skill-selection metadata, not operator
policy capabilities from the built-in registry above.

| Routing capability | Purpose |
| --- | --- |
| `routing.intent.classify` | Identifies the installed skill that produces the intent classification stage. |
| `routing.handle.query` | Identifies the installed skill that handles query intent routing. |
| `routing.handle.feedback` | Identifies the installed skill that handles feedback intent routing. |

## Current Built-In Bindings

The first built-in metadata mapping uses these capability bindings:

| Surface | Example bindings |
| --- | --- |
| Built-in tools | `query_data` -> `core.data.query`, `create_scout` -> `project.scout.manage`, `install_skill` -> `project.skill.manage`, `run_project_command` -> `workspace.command.exec`, `approve_change` -> `governance.change.review` |
| Workspace actions | `workspace.file.read`, `workspace.file.list`, and `workspace.file.search` -> `workspace.file.read`; `workspace.file.write` and `workspace.file.patch` -> `workspace.file.write`; `dev_task.create` and `dev_task.status.read` -> `workspace.task.manage`; `dev_task.patch.apply` -> `workspace.task.manage` + `governance.change.review` |
