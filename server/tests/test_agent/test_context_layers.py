"""Tests for layered context governance in ContextManager."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hive.agent.context import ContextManager


def _make_llm(context_window: int = 100) -> MagicMock:
    llm = MagicMock()
    llm.context_window = context_window
    llm.count_tokens = MagicMock(side_effect=lambda messages: len(messages) * 10)
    llm.chat = AsyncMock(return_value=MagicMock(text="- summary"))
    return llm


def test_fit_messages_prioritizes_dialogue_over_older_tool_results():
    ctx = ContextManager(_make_llm())
    messages = [
        {"role": "tool", "tool_use_id": "tool_old_1", "content": "old tool one"},
        {"role": "user", "content": "important older user intent"},
        {"role": "assistant", "content": "important older assistant reply"},
        {"role": "tool", "tool_use_id": "tool_old_2", "content": "old tool two"},
        {"role": "user", "content": "protected user 1"},
        {"role": "assistant", "content": "protected assistant 1"},
        {"role": "user", "content": "protected user 2"},
        {"role": "assistant", "content": "protected assistant 2"},
    ]

    fitted = ctx.fit_messages("system", messages)

    assert {"role": "user", "content": "important older user intent"} in fitted
    assert {"role": "assistant", "content": "important older assistant reply"} in fitted
    assert not any(msg.get("tool_use_id") == "tool_old_2" for msg in fitted)


def test_fit_messages_drops_incomplete_tool_call_bundle():
    ctx = ContextManager(_make_llm())
    ctx.max_input_tokens = 70
    messages = [
        {"role": "user", "content": "older user"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "tool_a", "arguments": "{}"},
                },
                {
                    "id": "call_2",
                    "type": "function",
                    "function": {"name": "tool_b", "arguments": "{}"},
                },
            ],
        },
        {"role": "tool", "tool_use_id": "call_2", "content": "second tool result"},
        {"role": "user", "content": "protected user 1"},
        {"role": "assistant", "content": "protected assistant 1"},
        {"role": "user", "content": "protected user 2"},
        {"role": "assistant", "content": "protected assistant 2"},
    ]

    fitted = ctx.fit_messages("system", messages)

    assert not any(msg.get("tool_calls") for msg in fitted)
    assert not any(msg.get("role") == "tool" for msg in fitted)
    assert {"role": "user", "content": "protected user 2"} in fitted


@pytest.mark.asyncio
async def test_compact_if_needed_summarizes_dialogue_and_compacts_tool_history():
    llm = _make_llm(context_window=200_000)
    ctx = ContextManager(llm)
    ctx.llm.count_tokens = MagicMock(return_value=ctx.max_input_tokens + 1)
    messages = [
        {"role": "tool", "tool_use_id": "tool_1", "content": "tool output one"},
        {"role": "user", "content": "older user"},
        {"role": "assistant", "content": "older assistant"},
        {"role": "tool", "tool_use_id": "tool_2", "content": "tool output two"},
        {"role": "user", "content": "recent user"},
        {"role": "assistant", "content": "recent assistant"},
    ]

    with patch.object(ctx, "_summarize", new_callable=AsyncMock, return_value="- summary") as mock_sum:
        result = await ctx.compact_if_needed("system", messages)

    summarized_messages = mock_sum.await_args.args[0]
    assert all(msg["role"] != "tool" for msg in summarized_messages)
    tool_summary = next(msg for msg in result if "[Earlier tool activity]" in msg["content"])
    assert "tool_use_id=tool_1" in tool_summary["content"]


@pytest.mark.asyncio
async def test_compact_if_needed_drops_partial_tool_bundle_in_recent_messages():
    llm = _make_llm(context_window=200_000)
    ctx = ContextManager(llm)
    ctx.llm.count_tokens = MagicMock(return_value=ctx.max_input_tokens + 1)
    messages = [
        {"role": "user", "content": "older user"},
        {"role": "assistant", "content": "older assistant"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "tool_a", "arguments": "{}"},
                },
                {
                    "id": "call_2",
                    "type": "function",
                    "function": {"name": "tool_b", "arguments": "{}"},
                },
            ],
        },
        {"role": "tool", "tool_use_id": "call_2", "content": "second tool result"},
        {"role": "user", "content": "recent user"},
        {"role": "assistant", "content": "recent assistant"},
    ]

    with patch.object(ctx, "_summarize", new_callable=AsyncMock, return_value="- summary"):
        result = await ctx.compact_if_needed("system", messages)

    assert not any(msg.get("tool_calls") for msg in result)
    assert not any(msg.get("role") == "tool" for msg in result)
    assert {"role": "user", "content": "recent user"} in result
