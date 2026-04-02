"""Tests for deterministic tool-result microcompaction."""

from hive.agent.tool_output import microcompact_tool_results
from hive.agent.tools.orchestration import ToolExecutionEnvelope


def test_microcompact_tool_results_preserves_reference_lines():
    large_content = "\n".join(
        [
            "header",
            "/tmp/example/output.txt",
            "https://example.com/resource",
        ] + [f"line {index}" for index in range(80)]
    )
    envelope = ToolExecutionEnvelope(
        tool_use_id="tc_1",
        tool_name="query_data",
        content=large_content,
    )

    result = microcompact_tool_results([envelope])[0]

    assert result.metadata["microcompacted"] is True
    assert "/tmp/example/output.txt" in result.content
    assert "https://example.com/resource" in result.content
    assert "[Tool output compacted" in result.content


def test_microcompact_tool_results_skips_errors():
    envelope = ToolExecutionEnvelope(
        tool_use_id="tc_1",
        tool_name="query_data",
        content="Error: failed",
        is_error=True,
    )

    result = microcompact_tool_results([envelope])[0]

    assert result.content == "Error: failed"
    assert "microcompacted" not in result.metadata
