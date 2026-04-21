# Tool Module

## What This Directory Is
Tool registry + role-specific tool implementations.

## Key Files
- `base.py` — Tool ABC + @register_tool decorator
- `registry.py` — ToolRegistry (with before/after hooks, PM notification transparency)
- `keeper_tools.py` — Keeper-only tools (create_scout, Keeper/Scout skill assignment tools, deploy_pipeline, etc.)
- `scout_tools.py` — Scout-only tools (run_skill, send_message, record_signal)

## Red Lines
- Every tool MUST use `@register_tool` to register into the global TOOL_REGISTRY.
- `parameters_schema()` returns JSON Schema. Use Pydantic models for auto-generation.
- `create_scout` tool MUST update SCOUTS_REGISTRY.md after execution.
- Tools in NOTIFY_PM_TOOLS automatically send progress notifications to the PM.
- `Tool.execute()` MUST access DB through `self.scope`-provided ScopedDB only.
