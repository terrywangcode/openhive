"""Typed browser errors with stable failure codes."""

from __future__ import annotations

from enum import StrEnum

from hive.errors import HiveError


class BrowserErrorCode(StrEnum):
    """Stable browser failure codes surfaced to tools and tests."""

    POLICY_BLOCKED = "browser_policy_blocked"
    SESSION_NOT_FOUND = "browser_session_not_found"
    ORIGIN_NOT_ALLOWED = "browser_origin_not_allowed"
    TIMEOUT = "browser_timeout"
    ELEMENT_REF_STALE = "browser_element_ref_stale"
    ELEMENT_NOT_INTERACTABLE = "browser_element_not_interactable"
    RUNTIME_UNAVAILABLE = "browser_runtime_unavailable"


class BrowserError(HiveError):
    """Base class for governed browser runtime failures."""

    def __init__(self, code: BrowserErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class BrowserPolicyBlockedError(BrowserError):
    def __init__(self, message: str) -> None:
        super().__init__(BrowserErrorCode.POLICY_BLOCKED, message)


class BrowserSessionNotFoundError(BrowserError):
    def __init__(self, session_id: str) -> None:
        super().__init__(BrowserErrorCode.SESSION_NOT_FOUND, f"Browser session not found: {session_id}")


class BrowserOriginNotAllowedError(BrowserError):
    def __init__(self, origin: str) -> None:
        super().__init__(BrowserErrorCode.ORIGIN_NOT_ALLOWED, f"Browser origin not allowed: {origin}")


class BrowserTimeoutError(BrowserError):
    def __init__(self, message: str) -> None:
        super().__init__(BrowserErrorCode.TIMEOUT, message)


class BrowserElementRefStaleError(BrowserError):
    def __init__(self, element_ref: str) -> None:
        super().__init__(BrowserErrorCode.ELEMENT_REF_STALE, f"Browser element ref is stale: {element_ref}")


class BrowserElementNotInteractableError(BrowserError):
    def __init__(self, target: str) -> None:
        super().__init__(BrowserErrorCode.ELEMENT_NOT_INTERACTABLE, f"Browser element is not interactable: {target}")


class BrowserRuntimeUnavailableError(BrowserError):
    def __init__(self, message: str) -> None:
        super().__init__(BrowserErrorCode.RUNTIME_UNAVAILABLE, message)
