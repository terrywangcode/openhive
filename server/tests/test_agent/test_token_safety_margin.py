"""Tests for token estimation safety margin — issue #47.

Prevents context overflow from 30-50% undercount in mixed Chinese/English/JSON text.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from hive.agent.config import MemoryConfig
from hive.agent.memory import MemorySystem


# ---------------------------------------------------------------------------
# #47-a — ContextManager applies 1.2x safety margin
# ---------------------------------------------------------------------------


def test_context_manager_max_input_tokens_has_safety_margin():
    """max_input_tokens must be <= context_window * 0.85 / 1.2."""
    from hive.agent.context import ContextManager

    llm = MagicMock()
    llm.context_window = 100_000
    ctx = ContextManager(llm)

    # Without safety margin: 100_000 * 0.85 = 85_000
    # With 1.2x margin:      85_000 / 1.2  = 70_833
    assert ctx.max_input_tokens <= 71_000, (
        f"max_input_tokens={ctx.max_input_tokens} exceeds 85% / 1.2 of context window. "
        "Apply SAFETY_MARGIN = 1.2 in ContextManager.__init__."
    )


def test_context_manager_safety_margin_constant_documented():
    """SAFETY_MARGIN constant must be defined in context.py."""
    import hive.agent.context as ctx_module

    assert hasattr(ctx_module, "SAFETY_MARGIN"), (
        "SAFETY_MARGIN constant missing from hive.agent.context"
    )
    assert ctx_module.SAFETY_MARGIN == 1.2


# ---------------------------------------------------------------------------
# #47-b — MemorySystem._estimate_tokens applies 1.2x margin
# ---------------------------------------------------------------------------


def test_estimate_tokens_includes_safety_margin():
    """_estimate_tokens must return int(len // 3 * 1.2), not just len // 3."""
    from pathlib import Path

    mem = MemorySystem(MemoryConfig(path="/tmp/MEMORY.md"))

    text = "A" * 300  # 300 chars → naive estimate = 100 tokens
    result = mem._estimate_tokens(text)

    # With 1.2x: int(300 / 3 * 1.2) = int(120.0) = 120
    assert result >= 115, (
        f"_estimate_tokens({len(text)} chars) = {result}; expected >= 115 with 1.2x safety margin"
    )


def test_estimate_tokens_overestimates_not_underestimates():
    """With safety margin, estimate must always be >= naive (len // 3)."""
    from pathlib import Path

    mem = MemorySystem(MemoryConfig(path="/tmp/MEMORY.md"))

    for text in ("Hello world", "你好世界" * 10, '{"key": "value"}' * 20):
        naive = len(text) // 3
        with_margin = mem._estimate_tokens(text)
        assert with_margin >= naive, (
            f"Safety-margin estimate {with_margin} must be >= naive {naive} for {text[:30]!r}"
        )
