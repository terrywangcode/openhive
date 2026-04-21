# pyright: reportIncompatibleMethodOverride=false
"""System-level helper tools exposed by ToolRegistry itself."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from hive.agent.tools.base import Tool, register_tool
from hive.config import load_group_config, load_project_config
from hive.db.scoped import ScopedDB
from hive.runtime_workspace import default_projects_root
from hive.skills.assignments import normalize_skill_assignments
from hive.skills.registry import SkillRegistry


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
                    "description": "What capability you need, such as 'deploy pipeline' or 'signal classification'",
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


@register_tool
class ListAssignedSkillsTool(Tool):
    """Return installed skill assignments for the current agent scope."""

    name = "list_assigned_skills"
    description = (
        "Return the installed or assigned skills for the current agent. "
        "Keeper sees its own skills plus all Scout assignments in the current project. "
        "Scout sees its own installed skills. Use this when asked what skills are installed, assigned, or available."
    )

    def __init__(
        self,
        scope,
        session_factory=None,
        installed_skills=None,
        workspace: Path | None = None,
        **kwargs,
    ):
        del kwargs
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)
        self._installed_skills = normalize_skill_assignments(installed_skills)
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        }

    async def execute(self, **_: Any) -> str:
        project_root = self._workspace / self.scope.project_id
        registry = SkillRegistry.for_project(project_root)

        if self.scope.group_id:
            payload = self._build_scout_payload(project_root=project_root, registry=registry)
        else:
            payload = await self._build_keeper_payload(project_root=project_root, registry=registry)
        return json.dumps(payload, ensure_ascii=False)

    async def _build_keeper_payload(self, *, project_root: Path, registry: SkillRegistry) -> dict[str, object]:
        project_config = self._load_project_config(project_root)
        keeper_section = project_config.get("keeper")
        keeper_config = keeper_section if isinstance(keeper_section, dict) else {}
        keeper_entries = keeper_config.get("installed_skills", [])
        if not isinstance(keeper_entries, list):
            keeper_entries = []
        if not keeper_entries:
            keeper_entries = list(self._installed_skills)
        keeper_assignments = self._serialize_assignments(
            keeper_entries,
            registry=registry,
        )

        scout_agent_ids = await self._load_project_scout_agent_ids()
        scouts: list[dict[str, object]] = []
        scout_skill_count = 0
        groups_root = project_root / "groups"
        if groups_root.exists():
            for group_dir in sorted(path for path in groups_root.iterdir() if path.is_dir()):
                group_id = group_dir.name
                group_config = self._load_group_config(project_root, group_id)
                scout_entries = group_config.get("installed_skills", [])
                scout_assignments = self._serialize_assignments(
                    scout_entries if isinstance(scout_entries, list) else [],
                    registry=registry,
                )
                scout_skill_count += len(scout_assignments)
                group_section = group_config.get("group")
                group_info = group_section if isinstance(group_section, dict) else {}
                scouts.append(
                    {
                        "agent_id": scout_agent_ids.get(group_id, f"scout:{self.scope.project_id}:{group_id}"),
                        "group_id": group_info.get("id", group_id),
                        "group_name": group_info.get("name", group_id),
                        "group_type": group_info.get("type", "unknown"),
                        "installed_skills": scout_assignments,
                    }
                )

        return {
            "viewer_role": "keeper",
            "project_id": self.scope.project_id,
            "keeper": {
                "agent_id": self.scope.agent_id,
                "installed_skills": keeper_assignments,
            },
            "scouts": scouts,
            "summary": {
                "keeper_skill_count": len(keeper_assignments),
                "scout_count": len(scouts),
                "scout_skill_count": scout_skill_count,
            },
        }

    def _build_scout_payload(self, *, project_root: Path, registry: SkillRegistry) -> dict[str, object]:
        current_assignments = self._installed_skills
        if self.scope.group_id:
            group_config = self._load_group_config(project_root, self.scope.group_id)
            installed_entries = group_config.get("installed_skills", [])
            if isinstance(installed_entries, list):
                current_assignments = normalize_skill_assignments(installed_entries)
            group_section = group_config.get("group")
            group_info = group_section if isinstance(group_section, dict) else {}
        else:
            group_info = {}

        serialized = self._serialize_assignments(current_assignments, registry=registry)
        return {
            "viewer_role": "scout",
            "project_id": self.scope.project_id,
            "current_agent": {
                "agent_id": self.scope.agent_id,
                "group_id": self.scope.group_id,
                "group_name": group_info.get("name", self.scope.group_id),
                "group_type": group_info.get("type", "unknown"),
                "installed_skills": serialized,
            },
            "summary": {
                "skill_count": len(serialized),
            },
        }

    async def _load_project_scout_agent_ids(self) -> dict[str, str]:
        try:
            rows = await self.db.query("agents", role="scout")
        except Exception:
            return {}
        mapping: dict[str, str] = {}
        for row in rows:
            group_id = row.get("group_id")
            agent_id = row.get("id")
            if isinstance(group_id, str) and group_id and isinstance(agent_id, str) and agent_id:
                mapping[group_id] = agent_id
        return mapping

    def _load_project_config(self, project_root: Path) -> dict[str, object]:
        try:
            return load_project_config(self.scope.project_id, workspace=self._workspace)
        except Exception:
            config_path = project_root / "config.yaml"
            if not config_path.exists():
                return {}
            try:
                import yaml

                return yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
            except Exception:
                return {}

    def _load_group_config(self, project_root: Path, group_id: str) -> dict[str, object]:
        try:
            return load_group_config(self.scope.project_id, group_id, workspace=self._workspace)
        except Exception:
            config_path = project_root / "groups" / group_id / "config.yaml"
            if not config_path.exists():
                return {}
            try:
                import yaml

                return yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
            except Exception:
                return {}

    def _serialize_assignments(
        self,
        raw_assignments: Sequence[object],
        *,
        registry: SkillRegistry,
    ) -> list[dict[str, object]]:
        serialized: list[dict[str, object]] = []
        for assignment in normalize_skill_assignments(raw_assignments):
            description = ""
            capabilities: list[str] = []
            try:
                meta = registry.get(
                    assignment.name,
                    version=assignment.version,
                    provenance=assignment.source,
                )
                description = meta.description
                capabilities = list(meta.capabilities)
            except Exception:
                pass
            serialized.append(
                {
                    "name": assignment.name,
                    "version": assignment.version,
                    "source": assignment.source,
                    "template_name": assignment.template_name,
                    "local_path": assignment.local_path,
                    "install_mode": assignment.install_mode,
                    "has_config_overrides": bool(assignment.config),
                    "description": description,
                    "capabilities": capabilities,
                }
            )
        return serialized
