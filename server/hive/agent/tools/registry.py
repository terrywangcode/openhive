"""ToolRegistry — loads, validates, and executes tool calls for a HiveAgent instance.

Implements before/after hooks (referencing pi-mono beforeToolCall/afterToolCall) and
the PM-transparency pattern from HiClaw: critical operations auto-notify the PM.
"""

from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING

import structlog

from hive.agent.tools.base import TOOL_REGISTRY, Tool
from hive.db.scoped import ScopedDB
from hive.security.skill_call_validator import SkillCallValidator
from hive.tracing import span

if TYPE_CHECKING:
    from hive.agent.providers.base import ToolCall
    from hive.agent.scope import AgentScope

logger = structlog.get_logger("hive.agent.tools")


_TOOL_TO_CHANGE_TYPE: dict[str, str] = {
    "start_dev_task": "manual",
    "get_dev_task_status": "manual",
    "apply_dev_task_patch": "manual",
    "create_scout": "skill_update",
    "install_skill": "skill_update",
    "deploy_forager": "config_update",
    "update_config": "config_update",
    "approve_change": "prompt_update",
    "run_project_command": "manual",
}


class ToolRegistry:
    """Per-agent tool registry with execution hooks.

    Attributes:
        NOTIFY_PM_TOOLS: tools whose execution is reported to the PM before and after running.
    """

    NOTIFY_PM_TOOLS: frozenset[str] = frozenset(
        {
            "create_scout",
            "start_dev_task",
            "get_dev_task_status",
            "apply_dev_task_patch",
            "install_skill",
            "deploy_forager",
            "update_config",
            "approve_change",
            "run_project_command",
        }
    )

    def __init__(
        self,
        tool_names: list[str],
        scope: AgentScope,
        notification=None,
        session_factory=None,
        pool=None,
        feishu_client=None,
    ):
        self.scope = scope
        self.notification = notification  # NotificationPlugin | None
        self._session_factory = session_factory
        self._validator = SkillCallValidator()
        self._tools: dict[str, Tool] = {}

        for name in tool_names:
            tool_cls = TOOL_REGISTRY.get(name)
            if tool_cls:
                self._tools[name] = tool_cls(
                    scope=scope,
                    session_factory=session_factory,
                    pool=pool,
                    feishu_client=feishu_client,
                )
            else:
                logger.warning("tool.not_found_in_registry", tool=name)

    def schemas(self) -> list[dict]:
        """Return JSON-schema descriptors for all loaded tools (passed to LLM)."""
        return [
            {
                "name": name,
                "description": tool.description,
                "input_schema": tool.parameters_schema(),
            }
            for name, tool in self._tools.items()
        ]

    async def execute(self, tool_calls: list[ToolCall]) -> list[dict]:
        """Execute a list of tool calls and return tool-result message dicts."""
        results: list[dict] = []

        for call in tool_calls:
            tool = self._tools.get(call.name)
            if not tool:
                results.append(self._error_result(call, f"Unknown tool: {call.name}"))
                continue

            # Security gate: validate before any hook fires
            allowed, reject_reason = self._validator.validate(
                self.scope, call.name, call.arguments
            )
            if not allowed:
                logger.warning(
                    "tool.blocked_by_validator",
                    tool=call.name,
                    agent_id=self.scope.agent_id,
                    reason=reject_reason,
                )
                results.append(self._error_result(call, f"Blocked: {reject_reason}"))
                # Write audit record for blocked call
                if self._session_factory is not None:
                    try:
                        db = ScopedDB(self.scope, self._session_factory)
                        await db.insert(
                            "agent_changes",
                            agent_id=self.scope.agent_id,
                            change_type="manual",
                            description=f"BLOCKED {call.name}: {reject_reason[:200]}",
                            triggered_by="validator",
                            status="rejected",
                            diff_content=json.dumps(call.arguments, ensure_ascii=False)[:2000],
                        )
                    except Exception as exc:
                        logger.warning("tool.validator_audit_failed", error=str(exc))
                continue

            # Before hook
            blocked = await self._before_tool_call(call)
            if blocked:
                results.append(self._error_result(call, blocked))
                continue

            # Execute (timed for metrics)
            _t_start = time.monotonic()
            try:
                async with span("tool.execute", tool_name=call.name):
                    output = await tool.execute(**call.arguments)
                result: dict = {
                    "role": "tool",
                    "tool_use_id": call.id,
                    "content": output,
                }
            except Exception as exc:
                logger.error("tool.execute_error", tool=call.name, error=str(exc))
                result = self._error_result(call, f"Tool execution failed: {exc}")
            _duration_ms = int((time.monotonic() - _t_start) * 1000)

            results.append(result)

            # After hook (passes measured duration for metrics)
            await self._after_tool_call(call, result, duration_ms=_duration_ms)

        return results

    async def _before_tool_call(self, call: ToolCall) -> str | None:
        """Pre-execution hook. Returns a rejection reason string, or None to proceed."""
        if call.name in self.NOTIFY_PM_TOOLS and self.notification:
            try:
                await self.notification.notify_pm(
                    self.scope.project_id,
                    f"[Running] {call.name}\nParams: "
                    f"{json.dumps(call.arguments, ensure_ascii=False)[:300]}",
                )
            except Exception as exc:
                logger.warning("tool.notify_pm_failed", tool=call.name, error=str(exc))
        return None

    async def _after_tool_call(self, call: ToolCall, result: dict, duration_ms: int = 0) -> None:
        """Post-execution hook. Records metrics; sends PM notification and writes audit record for critical tools."""
        is_error = result.get("is_error", False)

        # Always write per-tool latency metric
        if self._session_factory is not None:
            try:
                db = ScopedDB(self.scope, self._session_factory)
                await db.insert(
                    "agent_metrics",
                    agent_id=self.scope.agent_id,
                    metric_type="tool",
                    value={
                        "tool": call.name,
                        "duration_ms": duration_ms,
                        "success": not is_error,
                    },
                )
            except Exception as exc:
                logger.warning("tool.metrics_write_failed", tool=call.name, error=str(exc))

        if call.name not in self.NOTIFY_PM_TOOLS:
            return

        content = str(result.get("content", ""))[:200]
        status = "Failed" if is_error else "Done"

        if self.notification:
            try:
                await self.notification.notify_pm(
                    self.scope.project_id,
                    f"[{status}] {call.name}: {content}",
                )
            except Exception as exc:
                logger.warning("tool.notify_pm_failed", tool=call.name, error=str(exc))

        if self._session_factory is not None:
            try:
                db = ScopedDB(self.scope, self._session_factory)
                await db.insert(
                    "agent_changes",
                    agent_id=self.scope.agent_id,
                    change_type=_TOOL_TO_CHANGE_TYPE.get(call.name, "manual"),
                    description=f"{call.name}: {content}",
                    triggered_by="keeper",
                    status="failed" if is_error else "applied",
                    diff_content=json.dumps(call.arguments, ensure_ascii=False)[:2000],
                )
                logger.info(
                    "tool.audit_written",
                    tool=call.name,
                    project_id=self.scope.project_id,
                    status=status,
                )
            except Exception as exc:
                logger.warning("tool.audit_write_failed", tool=call.name, error=str(exc))

    def _error_result(self, call: ToolCall, error: str) -> dict:
        return {
            "role": "tool",
            "tool_use_id": call.id,
            "content": f"Error: {error}",
            "is_error": True,
        }
