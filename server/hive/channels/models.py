"""Provider-neutral channel data models."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ConversationKind(StrEnum):
    """Normalized conversation shapes across providers."""

    DIRECT = "direct"
    GROUP = "group"
    THREAD = "thread"
    CHANNEL = "channel"


class TrustModel(StrEnum):
    """Primary trust boundaries for channel endpoint bindings."""

    PERSON_BOUND = "person_bound"
    GROUP_BOUND = "group_bound"
    TOKEN_BOUND = "token_bound"
    SCHEDULE_BOUND = "schedule_bound"


class InboundMessage(BaseModel):
    """Normalized inbound message passed to routing and agent selection."""

    model_config = ConfigDict(frozen=True)

    provider: str = Field(min_length=1, max_length=64)
    conversation_kind: ConversationKind
    conversation_id: str = Field(min_length=1, max_length=160)
    message_id: str = Field(min_length=1, max_length=160)
    sender_id: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1)
    provider_app_id: str | None = Field(default=None, min_length=1, max_length=160)
    thread_id: str | None = Field(default=None, min_length=1, max_length=160)
    sender_display_name: str | None = Field(default=None, min_length=1, max_length=160)
    raw_payload_ref: str | None = Field(default=None, min_length=1, max_length=240)
    raw_payload: dict[str, object] = Field(default_factory=dict)

    @property
    def is_private(self) -> bool:
        """Compatibility shim for current gateway routing."""
        return self.conversation_kind == ConversationKind.DIRECT

    @property
    def chat_id(self) -> str:
        """Compatibility shim for current Feishu-oriented gateway code."""
        return self.conversation_id

    @property
    def sender_name(self) -> str:
        """Compatibility shim for current gateway bot flows."""
        return self.sender_display_name or ""

    @property
    def raw(self) -> Mapping[str, object]:
        """Compatibility shim for current debugging and audit helpers."""
        return self.raw_payload


class OutboundMessage(BaseModel):
    """Normalized outbound message sent through a channel provider."""

    model_config = ConfigDict(frozen=True)

    provider: str = Field(min_length=1, max_length=64)
    conversation_id: str = Field(min_length=1, max_length=160)
    thread_id: str | None = Field(default=None, min_length=1, max_length=160)
    text: str | None = None
    markdown: str | None = None
    attachment_artifact_ids: tuple[str, ...] = Field(default_factory=tuple)
    action_payload: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_content(self) -> OutboundMessage:
        if self.text or self.markdown or self.attachment_artifact_ids or self.action_payload:
            return self
        raise ValueError("OutboundMessage must include text, markdown, attachments, or action content.")


class EndpointBinding(BaseModel):
    """Binding between one OpenHive agent and one channel boundary."""

    model_config = ConfigDict(frozen=True)

    agent_id: str = Field(min_length=1, max_length=160)
    provider: str = Field(min_length=1, max_length=64)
    trust_model: TrustModel
    provider_app_id: str | None = Field(default=None, min_length=1, max_length=160)
    conversation_id: str | None = Field(default=None, min_length=1, max_length=160)
    actor_id: str | None = Field(default=None, min_length=1, max_length=160)
