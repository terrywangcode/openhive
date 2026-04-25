# pyright: reportIncompatibleMethodOverride=false
"""Governed first-class browser tools for deterministic browser workflows."""

from __future__ import annotations

import inspect
from typing import Any

from hive.agent.tools.base import Tool, register_tool
from hive.browser.errors import BrowserError
from hive.browser.service import BrowserService, get_browser_service
from hive.browser.types import (
    BrowserCloseSessionRequest,
    BrowserInteractRequest,
    BrowserNavigateRequest,
    BrowserOpenSessionRequest,
    BrowserSnapshotRequest,
    BrowserToolErrorPayload,
    BrowserWaitForRequest,
)


class _BrowserToolBase(Tool):
    def __init__(
        self,
        scope,
        browser_service: BrowserService | None = None,
        runtime_event_sink=None,
        **kwargs: object,
    ) -> None:
        del kwargs
        self.scope = scope
        self._browser_service = browser_service or get_browser_service()
        self._runtime_event_sink = runtime_event_sink

    async def _emit_audit(self, *, action: str, payload: dict[str, object]) -> None:
        if self._runtime_event_sink is None:
            return
        maybe_awaitable = self._runtime_event_sink(
            "browser_tool_action",
            {
                "agent_id": self.scope.agent_id,
                "project_id": self.scope.project_id,
                "session_id": payload.get("session_id", ""),
                "action": action,
                "origin": payload.get("origin", ""),
                "target_ref": payload.get("target_ref", ""),
                "selector_supplied": bool(payload.get("selector_supplied", False)),
                "success": bool(payload.get("success", False)),
                "error_code": payload.get("error_code", ""),
            },
        )
        if inspect.isawaitable(maybe_awaitable):
            await maybe_awaitable

    @staticmethod
    def _serialize_error(exc: BrowserError) -> str:
        payload = BrowserToolErrorPayload(
            error_code=exc.code.value,
            message=exc.message,
        )
        return payload.model_dump_json()


@register_tool
class BrowserOpenSessionTool(_BrowserToolBase):
    name = "browser_open_session"
    description = (
        "Open a governed browser session against an allowed origin or named local fixture. "
        "Use this before snapshotting or interacting with a page."
    )

    def parameters_schema(self) -> dict:
        return BrowserOpenSessionRequest.model_json_schema()

    async def execute(self, **params: Any) -> str:
        request = BrowserOpenSessionRequest.model_validate(params)
        try:
            result = await self._browser_service.open_session(request)
        except BrowserError as exc:
            await self._emit_audit(action=self.name, payload={"success": False, "error_code": exc.code.value})
            return self._serialize_error(exc)
        await self._emit_audit(
            action=self.name,
            payload={
                "session_id": result.session_id,
                "origin": result.origin,
                "success": True,
            },
        )
        return result.model_dump_json()


@register_tool
class BrowserNavigateTool(_BrowserToolBase):
    name = "browser_navigate"
    description = "Navigate an existing browser session to a new allowed URL."

    def parameters_schema(self) -> dict:
        return BrowserNavigateRequest.model_json_schema()

    async def execute(self, **params: Any) -> str:
        request = BrowserNavigateRequest.model_validate(params)
        try:
            result = await self._browser_service.navigate(request)
        except BrowserError as exc:
            await self._emit_audit(
                action=self.name,
                payload={
                    "session_id": request.session_id,
                    "success": False,
                    "error_code": exc.code.value,
                },
            )
            return self._serialize_error(exc)
        await self._emit_audit(
            action=self.name,
            payload={"session_id": result.session_id, "success": True},
        )
        return result.model_dump_json()


@register_tool
class BrowserWaitForTool(_BrowserToolBase):
    name = "browser_wait_for"
    description = "Wait for a bounded browser state change such as a URL change, visible element, or text."

    def parameters_schema(self) -> dict:
        return BrowserWaitForRequest.model_json_schema()

    async def execute(self, **params: Any) -> str:
        request = BrowserWaitForRequest.model_validate(params)
        try:
            result = await self._browser_service.wait_for(request)
        except BrowserError as exc:
            await self._emit_audit(
                action=self.name,
                payload={
                    "session_id": request.session_id,
                    "target_ref": request.element_ref or "",
                    "success": False,
                    "error_code": exc.code.value,
                },
            )
            return self._serialize_error(exc)
        await self._emit_audit(
            action=self.name,
            payload={
                "session_id": result.session_id,
                "target_ref": request.element_ref or "",
                "success": True,
            },
        )
        return result.model_dump_json()


@register_tool
class BrowserSnapshotTool(_BrowserToolBase):
    name = "browser_snapshot"
    description = (
        "Capture a compact snapshot of the current browser page, including stable "
        "element_ref values for interactive elements."
    )

    def parameters_schema(self) -> dict:
        return BrowserSnapshotRequest.model_json_schema()

    async def execute(self, **params: Any) -> str:
        request = BrowserSnapshotRequest.model_validate(params)
        try:
            result = await self._browser_service.snapshot(request)
        except BrowserError as exc:
            await self._emit_audit(
                action=self.name,
                payload={
                    "session_id": request.session_id,
                    "success": False,
                    "error_code": exc.code.value,
                },
            )
            return self._serialize_error(exc)
        await self._emit_audit(
            action=self.name,
            payload={"session_id": result.session_id, "success": True},
        )
        return result.model_dump_json()


@register_tool
class BrowserInteractTool(_BrowserToolBase):
    name = "browser_interact"
    description = (
        "Interact with the current page using a fresh element_ref from "
        "browser_snapshot whenever possible; raw selectors are fallback only."
    )

    def parameters_schema(self) -> dict:
        return BrowserInteractRequest.model_json_schema()

    async def execute(self, **params: Any) -> str:
        request = BrowserInteractRequest.model_validate(params)
        try:
            result = await self._browser_service.interact(request)
        except BrowserError as exc:
            await self._emit_audit(
                action=self.name,
                payload={
                    "session_id": request.session_id,
                    "target_ref": request.element_ref or "",
                    "selector_supplied": bool(request.selector),
                    "success": False,
                    "error_code": exc.code.value,
                },
            )
            return self._serialize_error(exc)
        await self._emit_audit(
            action=self.name,
            payload={
                "session_id": result.session_id,
                "target_ref": request.element_ref or "",
                "selector_supplied": bool(request.selector),
                "success": True,
            },
        )
        return result.model_dump_json()


@register_tool
class BrowserCloseSessionTool(_BrowserToolBase):
    name = "browser_close_session"
    description = "Close a governed browser session once the browser task is complete."

    def parameters_schema(self) -> dict:
        return BrowserCloseSessionRequest.model_json_schema()

    async def execute(self, **params: Any) -> str:
        request = BrowserCloseSessionRequest.model_validate(params)
        try:
            result = await self._browser_service.close_session(request)
        except BrowserError as exc:
            await self._emit_audit(
                action=self.name,
                payload={
                    "session_id": request.session_id,
                    "success": False,
                    "error_code": exc.code.value,
                },
            )
            return self._serialize_error(exc)
        await self._emit_audit(
            action=self.name,
            payload={"session_id": result.session_id, "success": True},
        )
        return result.model_dump_json()
