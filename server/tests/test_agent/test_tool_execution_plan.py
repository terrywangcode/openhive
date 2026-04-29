from __future__ import annotations

from dataclasses import dataclass
from unittest.mock import MagicMock

import pytest

from hive.agent.providers.base import ToolCall
from hive.agent.scope import AgentScope
from hive.agent.tools.orchestration import (
    PlannedToolStatus,
    build_tool_execution_plan,
)
from hive.agent.tools.registry import ToolRegistry


@dataclass(slots=True)
class _Validator:
    allowed: bool = True
    reason: str = ""

    def validate(self, scope: object, tool_name: str, arguments: dict) -> tuple[bool, str]:
        return self.allowed, self.reason


class _Tool:
    description = "test tool"

    @classmethod
    def parameters_schema(cls) -> dict[str, object]:
        return {"type": "object"}

    async def execute(self, **params: object) -> str:
        return "ok"


class _CountingTool(_Tool):
    def __init__(self) -> None:
        self.execution_count = 0

    async def execute(self, **params: object) -> str:
        self.execution_count += 1
        return "executed"


def _scope() -> AgentScope:
    return AgentScope(project_id="proj_plan", agent_id="keeper:proj_plan")


def _call(name: str, call_id: str, **arguments: object) -> ToolCall:
    return ToolCall(id=call_id, name=name, arguments=dict(arguments))


def test_tool_execution_plan_marks_ready_calls_with_capability_and_idempotency_metadata() -> None:
    plan = build_tool_execution_plan(
        run_id="run_plan",
        turn=3,
        tool_calls=[_call("query_data", "tool_1", sql="select 1")],
        available_tools={"query_data": _Tool()},
        scope=_scope(),
        validator=_Validator(),
    )

    planned = plan.calls[0]
    assert planned.decision.status is PlannedToolStatus.READY
    assert planned.resume_status == "ready"
    assert planned.capability_ids == ("core.data.query",)
    assert planned.arguments_sha256
    assert planned.idempotency_key
    assert planned.idempotency_key != planned.arguments_sha256
    assert plan.to_summary() == {
        "run_id": "run_plan",
        "turn": 3,
        "tool_call_count": 1,
        "ready_count": 1,
        "blocked_count": 0,
        "approval_required_count": 0,
        "duplicate_count": 0,
        "statuses": ["ready"],
    }


def test_tool_execution_plan_rejects_unknown_tools_without_runtime_crash() -> None:
    plan = build_tool_execution_plan(
        run_id="run_plan",
        turn=0,
        tool_calls=[_call("missing_tool", "tool_missing")],
        available_tools={},
        scope=_scope(),
        validator=_Validator(),
    )

    planned = plan.calls[0]
    assert planned.decision.status is PlannedToolStatus.REJECTED
    assert planned.decision.model_visible_message == "Unknown tool: missing_tool"
    assert plan.blocked_calls == (planned,)


def test_tool_execution_plan_blocks_validator_rejections_before_hooks_or_side_effects() -> None:
    plan = build_tool_execution_plan(
        run_id="run_plan",
        turn=0,
        tool_calls=[_call("run_skill", "tool_blocked", skill_name="forbidden")],
        available_tools={"run_skill": _Tool()},
        scope=_scope(),
        validator=_Validator(allowed=False, reason="policy denied because token=secret-value"),
    )

    planned = plan.calls[0]
    assert planned.decision.status is PlannedToolStatus.BLOCKED
    assert "policy denied" in planned.decision.reason
    assert "secret-value" not in planned.decision.reason
    assert planned.decision.model_visible_message.startswith("Blocked:")


def test_tool_execution_plan_marks_approval_required_calls_without_execution() -> None:
    plan = build_tool_execution_plan(
        run_id="run_plan",
        turn=1,
        tool_calls=[_call("apply_dev_task_patch", "tool_approval", task_id="task_1")],
        available_tools={"apply_dev_task_patch": _Tool()},
        scope=_scope(),
        validator=_Validator(),
        approval_required_tool_names=frozenset({"apply_dev_task_patch"}),
    )

    planned = plan.calls[0]
    assert planned.decision.status is PlannedToolStatus.REQUIRES_APPROVAL
    assert planned.requires_approval is True
    assert planned.approval_policy == "operator_required"
    assert planned.approval_request is not None
    assert planned.approval_request.capability_ids == (
        "workspace.task.manage",
        "governance.change.review",
    )
    assert plan.approval_required_calls == (planned,)


def test_tool_execution_plan_marks_completed_duplicates() -> None:
    plan = build_tool_execution_plan(
        run_id="run_plan",
        turn=1,
        tool_calls=[_call("notify_pm", "tool_done", message="already sent")],
        available_tools={"notify_pm": _Tool()},
        scope=_scope(),
        validator=_Validator(),
        completed_tool_call_ids=frozenset({"tool_done"}),
    )

    planned = plan.calls[0]
    assert planned.decision.status is PlannedToolStatus.SKIPPED_DUPLICATE
    assert "already completed" in planned.decision.model_visible_message
    assert plan.duplicate_calls == (planned,)


def test_tool_registry_exposes_pre_execution_plan_and_execute_envelopes_preserves_behavior() -> None:
    registry = ToolRegistry(tool_names=[], scope=_scope())
    registry._tools = {"query_data": _Tool()}
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._refresh_target_enabled_extensions_from_runtime_state = MagicMock()
    registry._configure_discoverability = MagicMock()

    plan = registry.plan_execution([_call("query_data", "tool_1", sql="select 1")], run_id="run_registry", turn=2)

    assert registry._last_execution_plan == plan
    assert plan.calls[0].decision.status is PlannedToolStatus.READY
    assert plan.calls[0].capability_ids == ("core.data.query",)
    registry._validator.validate.assert_called_once()


def test_tool_registry_plan_runs_validator_before_reporting_ready() -> None:
    registry = ToolRegistry(tool_names=[], scope=_scope())
    registry._tools = {"query_data": _Tool()}
    registry._validator.validate = MagicMock(return_value=(False, "policy denied"))
    registry._refresh_target_enabled_extensions_from_runtime_state = MagicMock()
    registry._configure_discoverability = MagicMock()

    plan = registry.plan_execution([_call("query_data", "tool_blocked", sql="select 1")], run_id="run_registry", turn=2)

    assert plan.calls[0].decision.status is PlannedToolStatus.BLOCKED
    assert plan.calls[0].decision.reason == "policy denied"
    registry._validator.validate.assert_called_once()


def test_tool_registry_planning_validator_does_not_consume_rate_limit() -> None:
    registry = ToolRegistry(tool_names=[], scope=_scope())
    registry._tools = {"notify_pm": _Tool()}
    registry._refresh_target_enabled_extensions_from_runtime_state = MagicMock()
    registry._configure_discoverability = MagicMock()

    for index in range(5):
        plan = registry.plan_execution(
            [_call("notify_pm", f"tool_preview_{index}", message="preview only")],
            run_id="run_registry_preview",
            turn=index,
        )
        assert plan.calls[0].decision.status is PlannedToolStatus.READY

    for _ in range(3):
        allowed, reason = registry._validator.validate(registry.scope, "notify_pm", {})
        assert allowed, reason
    allowed, reason = registry._validator.validate(registry.scope, "notify_pm", {})
    assert not allowed
    assert "rate" in reason.lower()


@pytest.mark.asyncio
async def test_tool_registry_skips_completed_duplicate_without_tool_side_effect() -> None:
    registry = ToolRegistry(tool_names=[], scope=_scope())
    tool = _CountingTool()
    registry._tools = {"notify_pm": tool}
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = MagicMock()
    registry._after_tool_call = MagicMock()
    registry._refresh_target_enabled_extensions_from_runtime_state = MagicMock()
    registry._configure_discoverability = MagicMock()

    envelopes = await registry.execute_envelopes(
        [_call("notify_pm", "tool_done", message="already sent")],
        run_id="run_duplicate",
        turn=4,
        completed_tool_call_ids=frozenset({"tool_done"}),
    )

    assert tool.execution_count == 0
    assert len(envelopes) == 1
    assert envelopes[0].tool_use_id == "tool_done"
    assert envelopes[0].metadata["resume_status"] == "skipped_duplicate"
    assert "already completed" in envelopes[0].content


@pytest.mark.asyncio
async def test_tool_registry_holds_approval_required_call_without_side_effect() -> None:
    registry = ToolRegistry(tool_names=[], scope=_scope())
    tool = _CountingTool()
    registry._tools = {"apply_dev_task_patch": tool}
    registry._validator.validate = MagicMock(return_value=(True, ""))
    registry._before_tool_call = MagicMock()
    registry._after_tool_call = MagicMock()
    registry._refresh_target_enabled_extensions_from_runtime_state = MagicMock()
    registry._configure_discoverability = MagicMock()
    call = _call("apply_dev_task_patch", "tool_approval", task_id="task_1")
    plan = registry.plan_execution(
        [call],
        run_id="run_approval",
        turn=1,
        approval_required_tool_names=frozenset({"apply_dev_task_patch"}),
    )

    envelopes = await registry.execute_envelopes([call], plan=plan, run_id="run_approval", turn=1)

    assert tool.execution_count == 0
    assert len(envelopes) == 1
    assert envelopes[0].tool_use_id == "tool_approval"
    assert envelopes[0].metadata["resume_status"] == "requires_approval"
    assert envelopes[0].metadata["approval_required"] is True
    assert "approval" in envelopes[0].content
    registry._before_tool_call.assert_not_called()
