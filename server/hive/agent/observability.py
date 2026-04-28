"""Stable runtime observability taxonomy for events and spans."""

from __future__ import annotations

from enum import StrEnum


class RuntimeEventCategory(StrEnum):
    RUN = "run"
    PROMPT = "prompt"
    TURN = "turn"
    LLM = "llm"
    TOOL = "tool"
    APPROVAL = "approval"
    MEMORY = "memory"
    CONTEXT = "context"
    GUARDRAIL = "guardrail"
    DELEGATION = "delegation"
    SANDBOX = "sandbox"
    REVIEW = "review"
    HOOK = "hook"
    SKILL = "skill"
    CHECKPOINT = "checkpoint"


class RuntimeSpanOperation(StrEnum):
    AGENT_RUN = "agent.run"
    AGENT_TURN = "agent.turn"
    LLM_CHAT = "llm.chat"
    TOOL_PLAN = "tool.plan"
    TOOL_EXECUTE = "tool.execute"
    TOOL_APPROVAL = "tool.approval"
    MEMORY_RECALL = "memory.recall"
    MEMORY_COMPACTION = "memory.compaction"
    GUARDRAIL_INPUT = "guardrail.input"
    GUARDRAIL_TOOL_INPUT = "guardrail.tool_input"
    GUARDRAIL_TOOL_OUTPUT = "guardrail.tool_output"
    GUARDRAIL_RESPONSE_OUTPUT = "guardrail.response_output"
    SANDBOX_EXEC = "sandbox.exec"
    POST_RUN_REVIEW = "post_run_review"


REQUIRED_RUNTIME_EVENT_CATEGORIES: frozenset[str] = frozenset(item.value for item in RuntimeEventCategory)
REQUIRED_RUNTIME_SPAN_OPERATIONS: frozenset[str] = frozenset(item.value for item in RuntimeSpanOperation)


def is_known_runtime_event_category(value: str) -> bool:
    return value in REQUIRED_RUNTIME_EVENT_CATEGORIES


def is_known_runtime_span_operation(value: str) -> bool:
    return value in REQUIRED_RUNTIME_SPAN_OPERATIONS


__all__ = [
    "REQUIRED_RUNTIME_EVENT_CATEGORIES",
    "REQUIRED_RUNTIME_SPAN_OPERATIONS",
    "RuntimeEventCategory",
    "RuntimeSpanOperation",
    "is_known_runtime_event_category",
    "is_known_runtime_span_operation",
]
