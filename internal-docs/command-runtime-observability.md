# Command Runtime Observability

> Date: 2026-04-04
> Scope: how to inspect sandbox and subprocess execution spans

## Purpose

OpenHive command-style execution now emits structured span attributes that make
background subprocess work easier to inspect without reading raw logs first.

## Primary span operations

- `sandbox.command.start`
- `sandbox.command.snapshot`
- `sandbox.command.cancel`
- `sandbox.task.start`
- `sandbox.task.poll`
- `sandbox.task.collect_artifacts`
- `sandbox.task.list_runtime_events`

## Useful span attributes

### `sandbox.command.start`

- `run_id`
- `cwd`
- `argv`
- `execution_mode`
- `output_mode`
- `persisted_output`
- `stdin_path_provided`
- `timeout_seconds`

### `sandbox.command.snapshot`

- `state`
- `exit_code`
- `duration_ms`
- `timed_out`
- `interrupted`
- `stdout_bytes`
- `stderr_bytes`
- `persisted_output`

### `sandbox.task.start`

- `task_id`
- `project_id`
- `backend`
- `network_mode`
- `execution_class`
- `persisted_output`

## How to interpret them

- `execution_mode="background"` means the subprocess is expected to outlive the
  immediate caller stack and be checked later via polling or reconnect flows.
- `persisted_output=true` means stdout, stderr, or result payloads are written
  to filesystem-backed paths instead of existing only in memory.
- `stdout_bytes` and `stderr_bytes` show how much output had been captured at
  the time of the snapshot.
- `execution_class` explains whether the sandbox policy treated the task as
  local, readonly, or networked execution.

## Practical inspection path

When debugging a sandbox task:

1. find the `sandbox.task.start` span by `task_id`
2. check `execution_class`, `network_mode`, and `target_count`
3. inspect the latest `sandbox.command.snapshot` span for `state`, `exit_code`,
   `stdout_bytes`, and `stderr_bytes`
4. if needed, follow up with runtime-event or artifact queries for the concrete
   stdout/stderr lines and generated outputs
