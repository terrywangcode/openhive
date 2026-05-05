"""Tests for memory sanitizer and dual-track MEMORY.md — issue #28.

MEMORY.md sent to cloud LLM must be free of credentials.
MEMORY-FULL.md keeps the original unmodified content for local audit.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

# ---------------------------------------------------------------------------
# #28-a — MemorySanitizer.sanitize()
# ---------------------------------------------------------------------------


def test_sanitize_strips_env_var_placeholders():
    """${ENV_VAR} placeholders must be redacted."""
    from hive.security.memory_sanitizer import MemorySanitizer

    s = MemorySanitizer()
    result = s.sanitize("API key: ${ANTHROPIC_API_KEY}, URL: https://api.example.com")
    assert "${ANTHROPIC_API_KEY}" not in result
    assert "[REDACTED" in result.upper() or "***" in result


def test_sanitize_strips_api_key_patterns():
    """API key patterns (sk-, AKIA) must be redacted."""
    from hive.security.memory_sanitizer import MemorySanitizer

    s = MemorySanitizer()
    for secret in (
        "sk-proj-abc123def456ghi789",
        "sk_live_DO_NOT_PERSIST_CONNECTOR_SECRET",
        "AKIAIOSFODNN7EXAMPLE",
    ):
        result = s.sanitize(f"Key: {secret}")
        assert secret not in result, f"Expected {secret!r} to be redacted"


def test_sanitize_strips_credential_urls():
    """URLs containing credentials (user:pass@) must be redacted."""
    from hive.security.memory_sanitizer import MemorySanitizer

    s = MemorySanitizer()
    result = s.sanitize("DB: postgresql://user:secret@db.internal:5432/prod")
    assert "secret" not in result or "user:secret" not in result


def test_sanitize_preserves_business_content():
    """Project names, group names, and business content must survive sanitization."""
    from hive.security.memory_sanitizer import MemorySanitizer

    s = MemorySanitizer()
    text = "Project: Atlas Ops review. Group: internal-team. Keeper manages 3 Scouts."
    result = s.sanitize(text)
    assert "Atlas Ops review" in result
    assert "internal-team" in result
    assert "3 Scouts" in result


def test_sanitize_clean_text_unchanged():
    """Text with no sensitive patterns is returned unchanged."""
    from hive.security.memory_sanitizer import MemorySanitizer

    s = MemorySanitizer()
    text = "Monitor workflow signals. Alert when repeated failures exceed 10 per hour."
    assert s.sanitize(text) == text


# ---------------------------------------------------------------------------
# #28-b — _compact_memory_md writes MEMORY-FULL.md + sanitized MEMORY.md
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_compact_memory_md_writes_memory_full(tmp_path):
    """_compact_memory_md must write original content to MEMORY-FULL.md."""
    from hive.agent.config import MemoryConfig
    from hive.agent.memory import MemorySystem

    memory_path = tmp_path / "MEMORY.md"
    original = "# Memory\n- Key: ${SECRET_KEY}\n- Project: Atlas Ops\n"
    memory_path.write_text(original, encoding="utf-8")

    mem = MemorySystem(MemoryConfig(path=str(memory_path), max_tokens=4000, compact_enabled=True))

    mock_resp = MagicMock()
    mock_resp.text = "- Project: Atlas Ops (compacted)"

    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock(return_value=mock_resp)
    mem._llm_client = mock_llm

    await mem._compact_memory_md(original)

    full_path = tmp_path / "MEMORY-FULL.md"
    assert full_path.exists(), "MEMORY-FULL.md must be written before compaction"
    assert "${SECRET_KEY}" in full_path.read_text(encoding="utf-8"), (
        "MEMORY-FULL.md must contain original unmodified content"
    )


@pytest.mark.asyncio
async def test_compact_memory_md_sanitizes_memory_md(tmp_path):
    """After compaction, MEMORY.md must not contain ${...} placeholders or API keys."""
    from hive.agent.config import MemoryConfig
    from hive.agent.memory import MemorySystem

    memory_path = tmp_path / "MEMORY.md"
    original = "# Memory\n- Key: ${SECRET_KEY}\n- Project: Atlas Ops\n"
    memory_path.write_text(original, encoding="utf-8")

    mem = MemorySystem(MemoryConfig(path=str(memory_path), max_tokens=4000, compact_enabled=True))

    # LLM compaction returns content that still contains a placeholder
    mock_resp = MagicMock()
    mock_resp.text = "- Key: ${SECRET_KEY}\n- Project: Atlas Ops"

    mock_llm = MagicMock()
    mock_llm.chat = AsyncMock(return_value=mock_resp)
    mem._llm_client = mock_llm

    await mem._compact_memory_md(original)

    memory_content = memory_path.read_text(encoding="utf-8")
    assert "${SECRET_KEY}" not in memory_content, (
        "MEMORY.md must not contain ${...} placeholders after sanitization"
    )
    assert "Atlas Ops" in memory_content, (
        "Business content must be preserved after sanitization"
    )
