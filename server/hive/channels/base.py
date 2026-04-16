"""Provider-neutral channel adapter protocol."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from hive.channels.models import EndpointBinding, InboundMessage, OutboundMessage


@runtime_checkable
class ChannelProvider(Protocol):
    """Provider-neutral channel adapter contract."""

    async def parse_inbound(self, raw_payload: Mapping[str, object]) -> InboundMessage:
        """Parse one provider payload into the normalized channel message shape."""
        raise NotImplementedError

    async def send_message(self, outbound: OutboundMessage) -> Mapping[str, object]:
        """Send one provider-neutral outbound message."""
        raise NotImplementedError

    async def bind_endpoint(self, binding: EndpointBinding) -> None:
        """Bind an agent endpoint to one provider-native identity or conversation."""
        raise NotImplementedError
