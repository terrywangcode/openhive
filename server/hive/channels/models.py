"""Provider-neutral channel data models."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _normalize_required_str(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("Expected a string.")
    normalized = value.strip()
    if not normalized:
        raise ValueError("Value must not be empty.")
    return normalized


def _normalize_optional_str(value: object) -> str | None:
    if value is None:
        return None
    return _normalize_required_str(value)


def _coerce_optional_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None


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


class ProviderIdentity(BaseModel):
    """One provider-scoped identity independent from project-level bindings."""

    model_config = ConfigDict(frozen=True)

    provider: str = Field(min_length=1, max_length=64)
    actor_id: str = Field(min_length=1, max_length=160)
    provider_app_id: str | None = Field(default=None, min_length=1, max_length=160)

    @field_validator("provider", "actor_id", mode="before")
    @classmethod
    def normalize_required_strings(cls, value: object) -> str:
        return _normalize_required_str(value)

    @field_validator("provider_app_id", mode="before")
    @classmethod
    def normalize_optional_strings(cls, value: object) -> str | None:
        return _normalize_optional_str(value)

    @classmethod
    def from_inbound(
        cls,
        inbound: object,
        *,
        provider: str | None = None,
        provider_app_id: str | None = None,
    ) -> ProviderIdentity:
        """Build identity from a normalized inbound message or legacy Feishu payload."""
        inferred_provider = (
            _coerce_optional_str(provider) or _coerce_optional_str(getattr(inbound, "provider", None)) or "feishu"
        )
        inferred_actor_id = _coerce_optional_str(getattr(inbound, "sender_id", None)) or _coerce_optional_str(
            getattr(inbound, "sender_name", None)
        )
        if inferred_actor_id is None:
            raise ValueError("Inbound identity is missing sender_id.")
        inferred_app_id = _coerce_optional_str(provider_app_id) or _coerce_optional_str(
            getattr(inbound, "provider_app_id", None)
        )
        return cls(
            provider=inferred_provider,
            actor_id=inferred_actor_id,
            provider_app_id=inferred_app_id,
        )


class InboundMessage(BaseModel):
    """Normalized inbound message passed to routing and agent selection."""

    model_config = ConfigDict(frozen=True)

    provider: str = Field(min_length=1, max_length=64)
    conversation_kind: ConversationKind
    conversation_id: str = Field(min_length=1, max_length=160)
    message_id: str | None = Field(default=None, min_length=1, max_length=160)
    sender_id: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1)
    provider_app_id: str | None = Field(default=None, min_length=1, max_length=160)
    thread_id: str | None = Field(default=None, min_length=1, max_length=160)
    sender_display_name: str | None = Field(default=None, min_length=1, max_length=160)
    raw_payload_ref: str | None = Field(default=None, min_length=1, max_length=240)
    raw_payload: dict[str, object] = Field(default_factory=dict)

    @classmethod
    def from_gateway_message(
        cls,
        inbound: object,
        *,
        provider: str | None = None,
        provider_app_id: str | None = None,
    ) -> InboundMessage:
        """Coerce legacy gateway message objects into the normalized shape."""
        resolved_provider = (
            _coerce_optional_str(provider) or _coerce_optional_str(getattr(inbound, "provider", None)) or "feishu"
        )
        resolved_app_id = _coerce_optional_str(provider_app_id) or _coerce_optional_str(
            getattr(inbound, "provider_app_id", None)
        )
        if isinstance(inbound, InboundMessage):
            if resolved_provider == inbound.provider and resolved_app_id == inbound.provider_app_id:
                return inbound
            return inbound.model_copy(
                update={
                    "provider": resolved_provider,
                    "provider_app_id": resolved_app_id,
                }
            )

        conversation_kind = getattr(inbound, "conversation_kind", None)
        if isinstance(conversation_kind, str):
            conversation_kind = ConversationKind(conversation_kind)
        if not isinstance(conversation_kind, ConversationKind):
            conversation_kind = (
                ConversationKind.DIRECT if getattr(inbound, "is_private", False) else ConversationKind.GROUP
            )

        raw_payload = getattr(inbound, "raw_payload", None)
        if not isinstance(raw_payload, dict):
            raw_payload = getattr(inbound, "raw", None)
        if not isinstance(raw_payload, dict):
            raw_payload = {}

        conversation_id = _coerce_optional_str(getattr(inbound, "conversation_id", None)) or _coerce_optional_str(
            getattr(inbound, "chat_id", None)
        )
        if conversation_id is None:
            raise ValueError("Inbound message is missing conversation_id/chat_id.")
        sender_id = _coerce_optional_str(getattr(inbound, "sender_id", None)) or _coerce_optional_str(
            getattr(inbound, "sender_name", None)
        )
        if sender_id is None:
            raise ValueError("Inbound message is missing sender_id.")
        text = _coerce_optional_str(getattr(inbound, "text", None))
        if text is None:
            raise ValueError("Inbound message is missing text.")

        return cls(
            provider=resolved_provider,
            conversation_kind=conversation_kind,
            conversation_id=conversation_id,
            message_id=_coerce_optional_str(getattr(inbound, "message_id", None)),
            sender_id=sender_id,
            text=text,
            provider_app_id=resolved_app_id,
            sender_display_name=_coerce_optional_str(getattr(inbound, "sender_display_name", None))
            or _coerce_optional_str(getattr(inbound, "sender_name", None)),
            raw_payload=raw_payload,
        )

    @field_validator(
        "provider",
        "conversation_id",
        "sender_id",
        "text",
        mode="before",
    )
    @classmethod
    def normalize_required_strings(cls, value: object) -> str:
        return _normalize_required_str(value)

    @field_validator("message_id", mode="before")
    @classmethod
    def normalize_optional_message_id(cls, value: object) -> str | None:
        return _normalize_optional_str(value)

    @field_validator(
        "provider_app_id",
        "thread_id",
        "sender_display_name",
        "raw_payload_ref",
        mode="before",
    )
    @classmethod
    def normalize_optional_strings(cls, value: object) -> str | None:
        return _normalize_optional_str(value)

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
    def conversation_source(self) -> str:
        """Provider-aware session source label used by transcript storage."""
        if self.provider == "web_local":
            return "web_group" if self.conversation_kind == ConversationKind.GROUP else "web_direct"
        suffix = "private" if self.is_private else "group"
        return f"{self.provider}_{suffix}"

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

    @field_validator("provider", "conversation_id", mode="before")
    @classmethod
    def normalize_required_strings(cls, value: object) -> str:
        return _normalize_required_str(value)

    @field_validator("thread_id", "text", "markdown", mode="before")
    @classmethod
    def normalize_optional_strings(cls, value: object) -> str | None:
        return _normalize_optional_str(value)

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

    @field_validator("agent_id", "provider", mode="before")
    @classmethod
    def normalize_required_strings(cls, value: object) -> str:
        return _normalize_required_str(value)

    @field_validator("provider_app_id", "conversation_id", "actor_id", mode="before")
    @classmethod
    def normalize_optional_strings(cls, value: object) -> str | None:
        return _normalize_optional_str(value)

    @model_validator(mode="after")
    def validate_scope(self) -> EndpointBinding:
        if self.trust_model == TrustModel.PERSON_BOUND and self.actor_id is None:
            raise ValueError("person_bound bindings require actor_id.")
        if self.trust_model == TrustModel.GROUP_BOUND and self.conversation_id is None:
            raise ValueError("group_bound bindings require conversation_id.")
        return self

    @classmethod
    def for_keeper(
        cls,
        *,
        project_id: str,
        actor_id: str,
        provider: str = "feishu",
        provider_app_id: str | None = None,
    ) -> EndpointBinding:
        """Return the explicit direct-message binding for one Keeper."""
        return cls(
            agent_id=f"keeper:{project_id}",
            provider=provider,
            trust_model=TrustModel.PERSON_BOUND,
            provider_app_id=provider_app_id,
            actor_id=actor_id,
        )

    @classmethod
    def for_scout_group(
        cls,
        *,
        project_id: str,
        group_binding_id: str,
        conversation_id: str,
        provider: str = "feishu",
        provider_app_id: str | None = None,
    ) -> EndpointBinding:
        """Return the explicit group binding for one Scout."""
        return cls(
            agent_id=f"scout:{project_id}:{group_binding_id}",
            provider=provider,
            trust_model=TrustModel.GROUP_BOUND,
            provider_app_id=provider_app_id,
            conversation_id=conversation_id,
        )

    def matches_identity(self, identity: ProviderIdentity) -> bool:
        """Return True when this binding accepts the given provider identity."""
        if self.provider != identity.provider:
            return False
        if self.provider_app_id and identity.provider_app_id:
            if self.provider_app_id != identity.provider_app_id:
                return False

        if self.trust_model == TrustModel.PERSON_BOUND:
            return self.actor_id == identity.actor_id
        return True

    def matches_inbound(
        self,
        inbound: object,
        *,
        provider: str | None = None,
        provider_app_id: str | None = None,
    ) -> bool:
        """Return True when this binding accepts the inbound message shape."""
        inferred_provider = (
            _coerce_optional_str(provider) or _coerce_optional_str(getattr(inbound, "provider", None)) or "feishu"
        )
        if self.provider != inferred_provider:
            return False

        inbound_app_id = _coerce_optional_str(provider_app_id) or _coerce_optional_str(
            getattr(inbound, "provider_app_id", None)
        )
        if self.provider_app_id and inbound_app_id:
            if self.provider_app_id != inbound_app_id:
                return False

        conversation_kind = getattr(inbound, "conversation_kind", None)
        if conversation_kind is None:
            conversation_kind = (
                ConversationKind.DIRECT if getattr(inbound, "is_private", False) else ConversationKind.GROUP
            )
        conversation_id = getattr(inbound, "conversation_id", None) or getattr(inbound, "chat_id", None)

        if self.trust_model == TrustModel.PERSON_BOUND:
            if conversation_kind != ConversationKind.DIRECT:
                return False
            return self.matches_identity(
                ProviderIdentity.from_inbound(
                    inbound,
                    provider=inferred_provider,
                    provider_app_id=inbound_app_id,
                )
            )

        if self.trust_model == TrustModel.GROUP_BOUND:
            if conversation_kind == ConversationKind.DIRECT:
                return False
            return self.conversation_id == conversation_id

        return True
