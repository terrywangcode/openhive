"""Typed browser request and response models for governed browser tools."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BrowserInteractionAction(StrEnum):
    """Supported browser interaction primitives."""

    CLICK = "click"
    FILL = "fill"
    SELECT = "select"
    PRESS = "press"


class BrowserWaitCondition(StrEnum):
    """Supported browser wait conditions."""

    URL_CONTAINS = "url_contains"
    TEXT_CONTAINS = "text_contains"
    ELEMENT_VISIBLE = "element_visible"
    LOAD = "load"


class BrowserElementSnapshot(BaseModel):
    """One actionable element from a browser snapshot."""

    model_config = ConfigDict(frozen=True)

    element_ref: str = Field(min_length=1, max_length=200)
    tag_name: str = Field(min_length=1, max_length=50)
    role: str = Field(default="", max_length=100)
    name: str = Field(default="", max_length=300)
    text: str = Field(default="", max_length=500)
    enabled: bool = True
    value: str = Field(default="", max_length=500)
    href: str | None = Field(default=None, max_length=1000)


class BrowserSnapshotPayload(BaseModel):
    """Compact structured page snapshot for the current browser DOM."""

    model_config = ConfigDict(frozen=True)

    snapshot_id: str = Field(min_length=1, max_length=120)
    visible_text: str = Field(default="", max_length=4000)
    elements: tuple[BrowserElementSnapshot, ...] = Field(default_factory=tuple)


class BrowserToolErrorPayload(BaseModel):
    """Serializable tool-visible browser error payload."""

    model_config = ConfigDict(frozen=True)

    error_code: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1, max_length=500)


class BrowserOpenSessionRequest(BaseModel):
    """Open a new governed browser session."""

    model_config = ConfigDict(frozen=True)

    start_url: str | None = Field(default=None, max_length=2000)
    fixture_id: str | None = Field(default=None, max_length=120)
    allowed_origins: tuple[str, ...] = Field(default_factory=tuple)

    @model_validator(mode="after")
    def _validate_start_target(self) -> BrowserOpenSessionRequest:
        if not self.start_url and not self.fixture_id:
            raise ValueError("browser_open_session requires start_url or fixture_id")
        return self


class BrowserOpenSessionResult(BaseModel):
    """Result of opening a browser session."""

    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=120)
    current_url: str = Field(min_length=1, max_length=2000)
    page_title: str = Field(default="", max_length=500)
    origin: str = Field(min_length=1, max_length=500)


class BrowserNavigateRequest(BaseModel):
    """Navigate an existing session to a new URL."""

    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=1, max_length=2000)


class BrowserNavigateResult(BaseModel):
    """Result of browser navigation."""

    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=120)
    current_url: str = Field(min_length=1, max_length=2000)
    page_title: str = Field(default="", max_length=500)
    navigation_status: str = Field(min_length=1, max_length=80)


class BrowserWaitForRequest(BaseModel):
    """Wait for a bounded browser state change."""

    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=120)
    condition: BrowserWaitCondition
    timeout_ms: int = Field(default=5000, ge=1, le=30000)
    element_ref: str | None = Field(default=None, max_length=200)
    value: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _validate_condition_args(self) -> BrowserWaitForRequest:
        if self.condition == BrowserWaitCondition.ELEMENT_VISIBLE and not self.element_ref:
            raise ValueError("browser_wait_for with element_visible requires element_ref")
        if self.condition in {BrowserWaitCondition.URL_CONTAINS, BrowserWaitCondition.TEXT_CONTAINS} and not self.value:
            raise ValueError("browser_wait_for requires value for text or url conditions")
        return self


class BrowserWaitForResult(BaseModel):
    """Result of a browser wait operation."""

    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=120)
    current_url: str = Field(min_length=1, max_length=2000)
    page_title: str = Field(default="", max_length=500)
    wait_status: str = Field(min_length=1, max_length=80)


class BrowserSnapshotRequest(BaseModel):
    """Request a compact snapshot for the current page."""

    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=120)
    max_elements: int = Field(default=25, ge=1, le=100)
    max_text_chars: int = Field(default=2000, ge=100, le=8000)


class BrowserSnapshotResult(BaseModel):
    """Snapshot response for the current page."""

    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=120)
    current_url: str = Field(min_length=1, max_length=2000)
    page_title: str = Field(default="", max_length=500)
    snapshot: BrowserSnapshotPayload


class BrowserInteractRequest(BaseModel):
    """Interact with one actionable element."""

    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=120)
    action: BrowserInteractionAction
    element_ref: str | None = Field(default=None, max_length=200)
    selector: str | None = Field(default=None, max_length=500)
    value: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _validate_target(self) -> BrowserInteractRequest:
        if not self.element_ref and not self.selector:
            raise ValueError("browser_interact requires element_ref or selector")
        if self.action in {
            BrowserInteractionAction.FILL,
            BrowserInteractionAction.SELECT,
            BrowserInteractionAction.PRESS,
        }:
            if not self.value:
                raise ValueError(f"browser_interact action {self.action.value} requires value")
        return self


class BrowserInteractResult(BaseModel):
    """Result of one browser interaction."""

    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=120)
    current_url: str = Field(min_length=1, max_length=2000)
    page_title: str = Field(default="", max_length=500)
    interaction_status: str = Field(min_length=1, max_length=80)
    result_summary: str = Field(default="", max_length=500)


class BrowserCloseSessionRequest(BaseModel):
    """Close a governed browser session."""

    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=120)


class BrowserCloseSessionResult(BaseModel):
    """Result of closing a browser session."""

    model_config = ConfigDict(frozen=True)

    session_id: str = Field(min_length=1, max_length=120)
    closed: bool = True
