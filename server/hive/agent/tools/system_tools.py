# pyright: reportIncompatibleMethodOverride=false
"""System-level helper tools exposed by ToolRegistry itself."""

from __future__ import annotations

import json
from typing import Any

from hive.agent.tools.base import Tool, register_tool


@register_tool
class DiscoverCapabilitiesTool(Tool):
    """Search discoverable tools and installed skills, then expose matching tools."""

    name = "discover_capabilities"
    description = (
        "Search optional tools and installed skills by intent, keyword, or task. "
        "Use this when the currently visible tools are insufficient. Matching tools "
        "become visible to the model on the next turn."
    )

    def __init__(self, scope, capability_provider=None, **kwargs):
        del kwargs
        self.scope = scope
        self._capability_provider = capability_provider

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "What capability you need, such as 'deploy pipeline' or 'feedback classification'",
                },
                "kind": {
                    "type": "string",
                    "enum": ["all", "tools", "skills"],
                    "description": "Whether to search tools, skills, or both",
                    "default": "all",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of matches to return",
                    "default": 8,
                },
            },
            "required": ["query"],
        }

    async def execute(
        self,
        query: str,
        kind: str = "all",
        limit: int = 8,
        **_: Any,
    ) -> str:
        if self._capability_provider is None:
            return json.dumps({"query": query, "kind": kind, "matched_tools": [], "matched_skills": []})
        result = self._capability_provider.discover_capabilities(
            query=query,
            kind=kind,
            limit=limit,
        )
        return json.dumps(result, ensure_ascii=False)
