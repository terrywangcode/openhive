# pyright: reportIncompatibleMethodOverride=false
"""Governed first-class live-search tool for Scout internet retrieval."""

from __future__ import annotations

import inspect
from typing import Any

from hive.agent.tools.base import Tool, register_tool
from hive.search.errors import LiveSearchError
from hive.search.service import LiveSearchService, get_live_search_service
from hive.search.types import LiveSearchRequest, LiveSearchToolErrorPayload


class _SearchToolBase(Tool):
    def __init__(
        self,
        scope,
        search_service: LiveSearchService | None = None,
        runtime_event_sink=None,
        **kwargs: object,
    ) -> None:
        del kwargs
        self.scope = scope
        self._search_service = search_service or get_live_search_service()
        self._runtime_event_sink = runtime_event_sink

    async def _emit_audit(self, *, payload: dict[str, object]) -> None:
        if self._runtime_event_sink is None:
            return
        maybe_awaitable = self._runtime_event_sink(
            "search_tool_action",
            {
                "agent_id": self.scope.agent_id,
                "project_id": self.scope.project_id,
                "provider": payload.get("provider", ""),
                "query": payload.get("query", ""),
                "result_count": self._coerce_result_count(payload.get("result_count")),
                "success": bool(payload.get("success", False)),
                "error_code": payload.get("error_code", ""),
            },
        )
        if inspect.isawaitable(maybe_awaitable):
            await maybe_awaitable

    @staticmethod
    def _coerce_result_count(value: object) -> int:
        if isinstance(value, (str, int, float)):
            return int(value)
        return 0

    @staticmethod
    def _serialize_error(exc: LiveSearchError) -> str:
        return LiveSearchToolErrorPayload(
            error_code=exc.code.value,
            message=exc.message,
        ).model_dump_json()


@register_tool
class SearchLiveTool(_SearchToolBase):
    name = "search_live"
    description = (
        "Query the configured governed live-search provider for fresh source-backed results. "
        "Use this for internet retrieval instead of memory or workspace search."
    )

    def parameters_schema(self) -> dict:
        return LiveSearchRequest.model_json_schema()

    async def execute(self, **params: Any) -> str:
        request = LiveSearchRequest.model_validate(params)
        try:
            result = await self._search_service.search(request)
        except LiveSearchError as exc:
            await self._emit_audit(
                payload={
                    "query": request.query,
                    "success": False,
                    "error_code": exc.code.value,
                }
            )
            return self._serialize_error(exc)
        await self._emit_audit(
            payload={
                "provider": result.provider,
                "query": result.query,
                "result_count": len(result.results),
                "success": True,
            }
        )
        return result.model_dump_json()
