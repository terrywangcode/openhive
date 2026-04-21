"""Generic plugin-owned card action dispatch.

The public repository intentionally ships no business-specific card actions.
Future plugin packages can extend this dispatcher from outside core gateway
code.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


async def dispatch_plugin_card_action(
    action_value: Mapping[str, Any],
    session_factory,
) -> bool:
    """Dispatch one plugin-owned card action and report whether one matched."""
    del action_value
    del session_factory
    return False
