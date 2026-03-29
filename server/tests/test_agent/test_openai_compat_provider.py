"""Tests for OpenAICompatibleProvider — focusing on edge cases in _to_llm_response."""

from unittest.mock import MagicMock

from hive.agent.providers.openai_compat import OpenAICompatibleProvider


def _make_provider() -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(model="qwen3-max", api_key="test")


def _make_response(content, tool_calls=None, finish_reason="stop", reasoning_content=None):
    """Build a minimal mock that mirrors the openai SDK response shape."""
    message = MagicMock()
    message.content = content
    message.tool_calls = tool_calls

    # reasoning_content is a non-standard field (Qwen3 thinking mode).
    # The openai SDK surfaces unknown fields via model_extra.
    message.reasoning_content = reasoning_content
    message.model_extra = {"reasoning_content": reasoning_content} if reasoning_content else {}

    choice = MagicMock()
    choice.message = message
    choice.finish_reason = finish_reason

    response = MagicMock()
    response.choices = [choice]
    response.usage = MagicMock(prompt_tokens=10, completion_tokens=5)
    response.model_dump = MagicMock(return_value={})
    return response


# ---------------------------------------------------------------------------
# Normal text response
# ---------------------------------------------------------------------------

def test_normal_text_response():
    provider = _make_provider()
    resp = provider._to_llm_response(
        _make_response(content="I cannot run shell commands.")
    )
    assert resp.text == "I cannot run shell commands."
    assert resp.tool_calls is None


def test_empty_content_no_tool_calls_no_reasoning():
    """Empty content with no reasoning_content should return empty string."""
    provider = _make_provider()
    resp = provider._to_llm_response(_make_response(content=None))
    assert resp.text == ""
    assert resp.tool_calls is None


# ---------------------------------------------------------------------------
# Regression: reasoning_content fallback (Qwen3-max thinking mode)
# ---------------------------------------------------------------------------

def test_reasoning_content_used_as_fallback_when_content_is_none():
    """When content=None and reasoning_content has text, use reasoning_content."""
    provider = _make_provider()
    resp = provider._to_llm_response(
        _make_response(
            content=None,
            reasoning_content="I don't have the capability to run shell commands.",
        )
    )
    assert resp.text == "I don't have the capability to run shell commands."
    assert resp.tool_calls is None


def test_reasoning_content_used_as_fallback_when_content_is_empty_string():
    """When content='' and reasoning_content has text, use reasoning_content."""
    provider = _make_provider()
    resp = provider._to_llm_response(
        _make_response(
            content="",
            reasoning_content="Cannot execute pwd — no shell tool available.",
        )
    )
    assert resp.text == "Cannot execute pwd — no shell tool available."
    assert resp.tool_calls is None


def test_reasoning_content_not_used_when_content_is_present():
    """When content has text, reasoning_content must NOT override it."""
    provider = _make_provider()
    resp = provider._to_llm_response(
        _make_response(
            content="The actual final answer.",
            reasoning_content="Some thinking here.",
        )
    )
    assert resp.text == "The actual final answer."


def test_reasoning_content_not_used_when_tool_calls_present():
    """reasoning_content fallback must NOT fire if there are tool calls."""
    tool_call = MagicMock()
    tool_call.id = "tc_001"
    tool_call.function.name = "run_skill"
    tool_call.function.arguments = '{"skill_name": "pwd", "input_data": {}}'

    provider = _make_provider()
    resp = provider._to_llm_response(
        _make_response(
            content=None,
            tool_calls=[tool_call],
            finish_reason="tool_calls",
            reasoning_content="thinking...",
        )
    )
    # text should be empty (intermediate tool-call turn) — not the reasoning text
    assert resp.text == ""
    assert resp.tool_calls is not None
    assert len(resp.tool_calls) == 1


# ---------------------------------------------------------------------------
# _convert_message: tool_use_id → tool_call_id translation
# ---------------------------------------------------------------------------

def test_convert_tool_result_translates_tool_use_id():
    """OpenAI API expects tool_call_id; unified format uses tool_use_id."""
    result = OpenAICompatibleProvider._convert_message(
        {"role": "tool", "tool_use_id": "tu_001", "content": "done"}
    )
    assert result["role"] == "tool"
    assert result["tool_call_id"] == "tu_001"
    assert "tool_use_id" not in result


def test_convert_non_tool_message_passthrough():
    """Non-tool messages pass through unchanged."""
    msg = {"role": "user", "content": "hi"}
    assert OpenAICompatibleProvider._convert_message(msg) is msg
