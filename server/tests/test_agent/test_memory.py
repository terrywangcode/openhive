"""Tests for MemorySystem — file read/write and layered loading."""


from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.agent.config import MemoryConfig
from hive.agent.memory import MemorySystem
from hive.agent.providers.base import LLMResponse, TokenUsage


def _make_config(path: str, compact: bool = False) -> MemoryConfig:
    return MemoryConfig(
        path=path, max_tokens=1000, compact_enabled=compact, compact_threshold=0.75
    )


def _make_response(text: str = "reply") -> LLMResponse:
    return LLMResponse(
        text=text,
        tool_calls=None,
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        stop_reason="stop",
    )


@pytest.mark.asyncio
async def test_load_returns_empty_when_no_files(tmp_path):
    config = _make_config(str(tmp_path / "MEMORY.md"))
    mem = MemorySystem(config)
    result = await mem.load()
    assert result == ""


@pytest.mark.asyncio
async def test_load_reads_memory_md(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("## Project Memory\nsome content", encoding="utf-8")

    config = _make_config(str(mem_file))
    mem = MemorySystem(config)
    result = await mem.load()

    assert "some content" in result


@pytest.mark.asyncio
async def test_compact_disabled_skips_role_files(tmp_path):
    (tmp_path / "MEMORY.md").write_text("main memory", encoding="utf-8")
    (tmp_path / "SCOUTS_REGISTRY.md").write_text("scout registry", encoding="utf-8")

    config = _make_config(str(tmp_path / "MEMORY.md"), compact=False)
    mem = MemorySystem(config)
    result = await mem.load()

    assert "scout registry" not in result


@pytest.mark.asyncio
async def test_compact_enabled_loads_role_files(tmp_path):
    (tmp_path / "MEMORY.md").write_text("main memory", encoding="utf-8")
    (tmp_path / "SCOUTS_REGISTRY.md").write_text("scout registry", encoding="utf-8")

    config = _make_config(str(tmp_path / "MEMORY.md"), compact=True)
    mem = MemorySystem(config)
    result = await mem.load()

    assert "scout registry" in result


@pytest.mark.asyncio
async def test_maybe_save_writes_date_log_for_keeper(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")

    config = _make_config(str(mem_file), compact=True)
    mem = MemorySystem(config)

    resp = _make_response("The answer is 42")
    await mem.maybe_save("What is the answer?", resp, [])

    from datetime import date

    log_file = tmp_path / "memory" / f"{date.today().isoformat()}.md"
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "What is the answer?" in content


@pytest.mark.asyncio
async def test_maybe_save_noop_for_scout(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")

    config = _make_config(str(mem_file), compact=False)
    mem = MemorySystem(config)

    resp = _make_response()
    await mem.maybe_save("hello", resp, [])

    memory_dir = tmp_path / "memory"
    assert not memory_dir.exists()


@pytest.mark.asyncio
async def test_save_on_release_does_not_raise(tmp_path):
    config = _make_config(str(tmp_path / "MEMORY.md"))
    mem = MemorySystem(config)
    await mem.save_on_release()  # should not raise


@pytest.mark.asyncio
async def test_maybe_compact_returns_false_when_disabled(tmp_path):
    config = _make_config(str(tmp_path / "MEMORY.md"), compact=False)
    mem = MemorySystem(config)
    result = await mem.maybe_compact()
    assert result is False


@pytest.mark.asyncio
async def test_date_log_newlines_are_escaped(tmp_path):
    """Response text with embedded newlines must not break the single-line log format."""
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")

    config = _make_config(str(mem_file), compact=True)
    mem = MemorySystem(config)

    multiline_reply = "Line one.\nLine two.\nLine three."
    resp = _make_response(multiline_reply)
    await mem.maybe_save("user asked something", resp, [])

    from datetime import date

    log_file = tmp_path / "memory" / f"{date.today().isoformat()}.md"
    content = log_file.read_text(encoding="utf-8")
    lines = [ln for ln in content.splitlines() if ln.strip()]
    # Every non-empty line must start with "- " (one bullet per turn)
    for line in lines:
        assert line.startswith("- "), f"Log line does not start with '- ': {line!r}"


@pytest.mark.asyncio
async def test_date_log_truncation_limits_are_generous(tmp_path):
    """Log entry truncation limits must be large enough for typical LLM replies."""
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")

    config = _make_config(str(mem_file), compact=True)
    mem = MemorySystem(config)

    long_reply = "A" * 600  # well over the old 200-char limit
    resp = _make_response(long_reply)
    await mem.maybe_save("x" * 250, resp, [])  # input over old 100-char limit

    from datetime import date

    log_file = tmp_path / "memory" / f"{date.today().isoformat()}.md"
    content = log_file.read_text(encoding="utf-8")
    # At least 400 chars of the reply must be present (generous limit)
    assert "A" * 400 in content
    # At least 150 chars of the input must be present (generous limit)
    assert "x" * 150 in content


@pytest.mark.asyncio
async def test_global_md_loaded_when_budget_allows(tmp_path):
    project_dir = tmp_path / "projects" / "test_proj"
    project_dir.mkdir(parents=True)
    global_path = tmp_path / "projects" / "GLOBAL.md"
    global_path.write_text("global knowledge here", encoding="utf-8")

    mem_file = project_dir / "MEMORY.md"
    mem_file.write_text("project mem", encoding="utf-8")

    config = _make_config(str(mem_file), compact=False)
    # Override max_tokens to be large so GLOBAL.md gets loaded
    config = MemoryConfig(
        path=str(mem_file), max_tokens=10000, compact_enabled=False
    )
    mem = MemorySystem(config)
    result = await mem.load()

    assert "global knowledge here" in result


@pytest.mark.asyncio
async def test_load_includes_session_scratch_summary(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("project mem", encoding="utf-8")

    config = _make_config(str(mem_file), compact=False)
    mem = MemorySystem(config)
    mem._session_scratch = "- Active focus: investigate tool output trimming"

    result = await mem.load()

    assert "Session Scratch" in result
    assert "investigate tool output trimming" in result


@pytest.mark.asyncio
async def test_load_includes_persisted_session_summary(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("project mem", encoding="utf-8")

    config = _make_config(str(mem_file), compact=False)
    mem = MemorySystem(config)
    mem.set_persisted_session_summary("- Prior working thread: inspect keeper session continuity")

    result = await mem.load()

    assert "Persisted Session Summary" in result
    assert "keeper session continuity" in result


@pytest.mark.asyncio
async def test_refresh_session_scratch_updates_in_memory_only(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")

    config = _make_config(str(mem_file), compact=True)
    mem = MemorySystem(config)
    mock_resp = MagicMock()
    mock_resp.text = "- Active task: compare recent audit rows\n- Pending: check /tmp/report.txt"
    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock(return_value=mock_resp)
    mem._llm_client = mock_llm

    refreshed = await mem.refresh_session_scratch(
        [{"role": "user", "content": f"message {idx}"} for idx in range(6)]
    )

    assert refreshed is True
    assert "Active task" in mem._session_scratch
    assert not (tmp_path / "memory").exists()


@pytest.mark.asyncio
async def test_refresh_session_scratch_respects_message_threshold(tmp_path):
    mem_file = tmp_path / "MEMORY.md"
    mem_file.write_text("", encoding="utf-8")

    config = _make_config(str(mem_file), compact=False)
    mem = MemorySystem(config)
    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock()
    mem._llm_client = mock_llm

    refreshed = await mem.refresh_session_scratch(
        [{"role": "user", "content": "short"} for _ in range(3)]
    )

    assert refreshed is False
    mock_llm.chat.assert_not_called()
