"""ToolRegistry — loads, validates, and executes tool calls for a HiveAgent instance.

Implements before/after hooks (referencing pi-mono beforeToolCall/afterToolCall) and
the PM-transparency pattern from HiClaw: critical operations auto-notify the PM.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import time
from typing import TYPE_CHECKING

import structlog

from hive.agent.runtime_policy import RuntimePolicy, build_runtime_policy
from hive.agent.tools.base import TOOL_REGISTRY, Tool
from hive.agent.tools.orchestration import (
    PreparedToolCall,
    ToolArtifactClass,
    ToolExecutionEnvelope,
    ToolProgressEvent,
    classify_tool_artifact,
    partition_tool_calls,
    tool_interrupt_behavior,
    tool_is_concurrency_safe,
)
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
        runtime_policy: RuntimePolicy | None = None,
        runtime_event_sink=None,
    ):
        self.scope = scope
        self.notification = notification  # NotificationPlugin | None
        self._session_factory = session_factory
        self._validator = SkillCallValidator()
        self._runtime_policy = runtime_policy or build_runtime_policy(role=scope.agent_id.split(":", 1)[0])
        self._notify_pm_tools = frozenset(self._runtime_policy.tools.notify_pm_tools)
        self._runtime_event_sink = runtime_event_sink
        self._tools: dict[str, Tool] = {}

        for name in tool_names:
            tool_cls = TOOL_REGISTRY.get(name)
            if tool_cls:
                self._tools[name] = tool_cls(
                    scope=scope,
                    session_factory=session_factory,
                    pool=pool,
                    feishu_client=feishu_client,
                    runtime_event_sink=runtime_event_sink,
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
        envelopes = await self.execute_envelopes(tool_calls)
        return [envelope.to_message() for envelope in envelopes]

    async def execute_envelopes(self, tool_calls: list[ToolCall]) -> list[ToolExecutionEnvelope]:
        """Execute tool calls with conservative orchestration and typed envelopes."""
        results: list[ToolExecutionEnvelope] = []
        prepared_calls: list[PreparedToolCall] = []

        for call in tool_calls:
            tool = self._tools.get(call.name)
            if not tool:
                results.append(self._error_envelope(call, f"Unknown tool: {call.name}"))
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
                if call.name == "run_skill":
                    await self._emit_runtime_event(
                        "skill_policy_rejected",
                        {
                            "tool_use_id": call.id,
                            "skill_name": str(call.arguments.get("skill_name") or ""),
                            "reason": reject_reason,
                        },
                    )
                results.append(self._error_envelope(call, f"Blocked: {reject_reason}"))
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
                results.append(self._error_envelope(call, blocked))
                continue
            prepared_calls.append(PreparedToolCall(call=call, tool=tool))

        for batch in partition_tool_calls(prepared_calls):
            batch_results = await self._execute_batch(batch.mode, batch.calls)
            results.extend(batch_results)

        return results

    async def _execute_batch(
        self,
        mode: str,
        prepared_calls: list[PreparedToolCall],
    ) -> list[ToolExecutionEnvelope]:
        if mode == "concurrent":
            batch_results = await asyncio.gather(
                *(self._execute_prepared_call(prepared) for prepared in prepared_calls)
            )
        else:
            batch_results = []
            for prepared in prepared_calls:
                batch_results.append(await self._execute_prepared_call(prepared))

        for prepared, envelope, duration_ms in batch_results:
            await self._after_tool_call(
                prepared.call,
                envelope.to_message(),
                duration_ms=duration_ms,
            )
            after_with_duration = getattr(self, "_after_tool_call_with_duration", None)
            if callable(after_with_duration):
                await after_with_duration(
                    prepared.call,
                    envelope.to_message(),
                    tool_duration_ms=duration_ms,
                )
        return [envelope for _, envelope, _ in batch_results]

    async def _execute_prepared_call(
        self,
        prepared: PreparedToolCall,
    ) -> tuple[PreparedToolCall, ToolExecutionEnvelope, int]:
        call = prepared.call
        tool = prepared.tool
        self._emit_progress(
            ToolProgressEvent(
                tool_use_id=call.id,
                tool_name=call.name,
                stage="queued",
            )
        )
        _t_start = time.monotonic()
        try:
            self._emit_progress(
                ToolProgressEvent(
                    tool_use_id=call.id,
                    tool_name=call.name,
                    stage="running",
                )
            )
            async with span("tool.execute", tool_name=call.name):
                extra_kwargs = {"tool_use_id": call.id} if call.name == "run_skill" else {}
                output = await tool.execute(**call.arguments, **extra_kwargs)
            envelope = ToolExecutionEnvelope(
                tool_use_id=call.id,
                tool_name=call.name,
                content=output,
                artifact_class=classify_tool_artifact(call.name, output),
                raw_size_chars=len(output),
                metadata=self._build_execution_metadata(call=call, tool=tool),
            )
            self._emit_progress(
                ToolProgressEvent(
                    tool_use_id=call.id,
                    tool_name=call.name,
                    stage="completed",
                )
            )
        except Exception as exc:
            logger.error("tool.execute_error", tool=call.name, error=str(exc))
            envelope = self._error_envelope(call, f"Tool execution failed: {exc}")
            self._emit_progress(
                ToolProgressEvent(
                    tool_use_id=call.id,
                    tool_name=call.name,
                    stage="failed",
                    message=str(exc),
                )
            )
        duration_ms = int((time.monotonic() - _t_start) * 1000)
        return prepared, envelope, duration_ms

    def _emit_progress(self, event: ToolProgressEvent) -> None:
        logger.info(
            "tool.progress",
            tool_use_id=event.tool_use_id,
            tool=event.tool_name,
            stage=event.stage,
            message=event.message,
        )

    def _build_execution_metadata(self, *, call: ToolCall, tool: Tool | None) -> dict[str, str | int | float | bool]:
        metadata: dict[str, str | int | float | bool] = {
            "concurrency_safe": tool_is_concurrency_safe(tool, call.arguments) if tool is not None else False,
            "interrupt_behavior": tool_interrupt_behavior(tool) if tool is not None else "block",
        }
        if call.name == "run_skill":
            skill_name = str(call.arguments.get("skill_name") or "run_skill")
            metadata["execution_context"] = "skill"
            metadata["execution_name"] = skill_name
            metadata["skill_name"] = skill_name
        else:
            metadata["execution_context"] = "tool"
            metadata["execution_name"] = call.name
        return metadata

    async def _before_tool_call(self, call: ToolCall) -> str | None:
        """Pre-execution hook. Returns a rejection reason string, or None to proceed."""
        if call.name in self._notify_pm_tools and self.notification:
            try:
                await self.notification.notify_pm(
                    self.scope.project_id,
                    f"[Running] {call.name}\nParams: "
                    f"{json.dumps(call.arguments, ensure_ascii=False)[:300]}",
                )
            except Exception as exc:
                logger.warning("tool.notify_pm_failed", tool=call.name, error=str(exc))
        return None

    async def _emit_runtime_event(self, event_type: str, payload: dict[str, object]) -> None:
        if self._runtime_event_sink is None:
            return
        try:
            maybe_awaitable = self._runtime_event_sink(event_type, payload)
            if inspect.isawaitable(maybe_awaitable):
                await maybe_awaitable
        except Exception as exc:
            logger.warning("tool.runtime_event_emit_failed", event_type=event_type, error=str(exc))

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

        if call.name not in self._notify_pm_tools:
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

    def _error_envelope(self, call: ToolCall, error: str) -> ToolExecutionEnvelope:
        content = f"Error: {error}"
        return ToolExecutionEnvelope(
            tool_use_id=call.id,
            tool_name=call.name,
            content=content,
            is_error=True,
            artifact_class=ToolArtifactClass.ERROR,
            raw_size_chars=len(content),
            metadata=self._build_execution_metadata(call=call, tool=self._tools.get(call.name)),
        )
