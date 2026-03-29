"""Tests for AnthropicProvider — message conversion between unified and Anthropic formats."""

import json

from hive.agent.providers.anthropic import AnthropicProvider


def _make_provider() -> AnthropicProvider:
    return AnthropicProvider(model="claude-sonnet-4-6", api_key="test")


# ---------------------------------------------------------------------------
# _convert_message: tool-result messages
# ---------------------------------------------------------------------------

def test_convert_tool_result_message():
    """Tool-result messages must map tool_use_id correctly."""
    provider = _make_provider()
    msg = {"role": "tool", "tool_use_id": "tu_001", "content": "/Users/terry"}
    result = provider._convert_message(msg)

    assert result["role"] == "user"
    assert len(result["content"]) == 1
    block = result["content"][0]
    assert block["type"] == "tool_result"
    assert block["tool_use_id"] == "tu_001"
    assert block["content"] == "/Users/terry"


# ---------------------------------------------------------------------------
# _convert_message: assistant messages with tool_calls (OpenAI wire format)
# ---------------------------------------------------------------------------

def test_convert_assistant_tool_calls_from_openai_wire_format():
    """The runtime stores tool_calls in OpenAI wire format.

    The provider must correctly extract name/arguments from the nested
    'function' dict and parse the JSON-string arguments into a dict.
    """
    provider = _make_provider()
    msg = {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": "tc_001",
                "type": "function",
                "function": {
                    "name": "run_skill",
                    "arguments": json.dumps({"skill_name": "pwd", "input_data": {}}),
                },
            }
        ],
    }
    result = provider._convert_message(msg)

    assert result["role"] == "assistant"
    assert len(result["content"]) == 1
    block = result["content"][0]
    assert block["type"] == "tool_use"
    assert block["id"] == "tc_001"
    assert block["name"] == "run_skill"
    assert block["input"] == {"skill_name": "pwd", "input_data": {}}


def test_convert_assistant_tool_calls_with_text():
    """When the assistant message has both text and tool_calls, both are preserved."""
    provider = _make_provider()
    msg = {
        "role": "assistant",
        "content": "Let me check that for you.",
        "tool_calls": [
            {
                "id": "tc_002",
                "type": "function",
                "function": {
                    "name": "query_data",
                    "arguments": json.dumps({"query": "SELECT 1"}),
                },
            }
        ],
    }
    result = provider._convert_message(msg)

    assert result["role"] == "assistant"
    assert len(result["content"]) == 2
    assert result["content"][0] == {"type": "text", "text": "Let me check that for you."}
    assert result["content"][1]["type"] == "tool_use"
    assert result["content"][1]["name"] == "query_data"


def test_convert_plain_assistant_message():
    """Plain assistant messages without tool_calls pass through unchanged."""
    provider = _make_provider()
    msg = {"role": "assistant", "content": "Hello!"}
    result = provider._convert_message(msg)
    assert result == msg


def test_convert_plain_user_message():
    """Plain user messages pass through unchanged."""
    provider = _make_provider()
    msg = {"role": "user", "content": "Hi there"}
    result = provider._convert_message(msg)
    assert result == msg
