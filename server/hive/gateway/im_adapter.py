"""Adapter boundary for IM-specific gateway behavior.

Gateway orchestration code depends on these protocols instead of one concrete
IM integration so future DingTalk / WeCom implementations can slot in with the
same runtime surface.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol


class InboundMessage(Protocol):
    """Normalized incoming IM message shape consumed by gateway handlers."""

    message_id: str
    chat_id: str
    sender_id: str
    sender_name: str
    text: str
    is_private: bool
    raw: Mapping[str, object]


class IMAdapter(Protocol):
    """Outbound messaging and reaction operations required by the gateway."""

    async def reply(self, msg: InboundMessage, text: str) -> None:
        """Reply to the same conversation as the inbound message."""

    async def send_text(self, chat_id: str, text: str) -> None:
        """Send a plain-text message to one conversation."""

    async def send_card_message(self, chat_id: str, card: Mapping[str, object]) -> None:
        """Send an interactive card payload."""

    async def add_reaction(self, message_id: str, emoji_type: str = "Typing") -> str | None:
        """Attach a transient reaction while background work is running."""

    async def remove_reaction(self, message_id: str, reaction_id: str) -> None:
        """Remove a previously attached reaction."""
