from __future__ import annotations

from hive.agent.observability import (
    REQUIRED_RUNTIME_EVENT_CATEGORIES,
    REQUIRED_RUNTIME_SPAN_OPERATIONS,
    RuntimeEventCategory,
    RuntimeSpanOperation,
    is_known_runtime_event_category,
    is_known_runtime_span_operation,
)


def test_runtime_event_category_taxonomy_contains_required_timeline_lanes() -> None:
    assert {
        "run",
        "prompt",
        "turn",
        "llm",
        "tool",
        "approval",
        "memory",
        "context",
        "guardrail",
        "delegation",
        "sandbox",
        "review",
    }.issubset(REQUIRED_RUNTIME_EVENT_CATEGORIES)
    assert RuntimeEventCategory.TOOL.value == "tool"
    assert is_known_runtime_event_category("approval") is True
    assert is_known_runtime_event_category("raw_prompt_dump") is False


def test_runtime_span_operation_taxonomy_contains_required_operations() -> None:
    assert {
        "agent.run",
        "agent.turn",
        "llm.chat",
        "tool.plan",
        "tool.execute",
        "tool.approval",
        "memory.recall",
        "memory.compaction",
        "guardrail.input",
        "guardrail.tool_input",
        "guardrail.tool_output",
        "guardrail.response_output",
        "sandbox.exec",
        "post_run_review",
    }.issubset(REQUIRED_RUNTIME_SPAN_OPERATIONS)
    assert RuntimeSpanOperation.TOOL_PLAN.value == "tool.plan"
    assert is_known_runtime_span_operation("tool.execute") is True
    assert is_known_runtime_span_operation("provider.raw_request") is False
