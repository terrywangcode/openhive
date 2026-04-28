"""Tests for deterministic tool-result microcompaction."""

from hive.agent.runtime_policy import ToolRuntimePolicy
from hive.agent.tool_output import microcompact_tool_results
from hive.agent.tools.orchestration import ToolArtifactClass, ToolExecutionEnvelope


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
        artifact_class=ToolArtifactClass.STRUCTURED_QUERY,
    )

    result = microcompact_tool_results([envelope])[0]

    assert result.metadata["microcompacted"] is True
    assert "/tmp/example/output.txt" in result.content
    assert "https://example.com/resource" in result.content
    assert "[Tool output compacted" in result.content
    assert result.metadata["artifact_class"] == ToolArtifactClass.STRUCTURED_QUERY.value
    assert result.metadata["omitted_chars"] > 0
    assert result.metadata["total_bytes"] == len(large_content.encode("utf-8"))
    assert result.compacted is True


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


def test_microcompact_tool_results_skips_non_compactable_artifacts():
    envelope = ToolExecutionEnvelope(
        tool_use_id="tc_2",
        tool_name="query_data",
        content="\n".join(f"line {index}" for index in range(100)),
        artifact_class=ToolArtifactClass.ERROR,
    )

    result = microcompact_tool_results([envelope])[0]

    assert result.content == envelope.content
    assert result.compacted is False


def test_microcompact_tool_results_honors_policy_overrides():
    envelope = ToolExecutionEnvelope(
        tool_use_id="tc_3",
        tool_name="query_data",
        content="\n".join(f"line {index}" for index in range(12)),
        artifact_class=ToolArtifactClass.STRUCTURED_QUERY,
    )

    result = microcompact_tool_results(
        [envelope],
        policy=ToolRuntimePolicy(microcompact_max_chars=10_000, microcompact_max_lines=5),
    )[0]

    assert result.compacted is True
    assert result.metadata["original_lines"] == 12
