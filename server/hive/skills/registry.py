"""SkillRegistry -- layered skill lookup for builtin and project-local skills.

Skills are discovered from one or more roots. By default the registry scans the
builtin ``server/skills`` tree. Project-aware runtimes can add a project-local
``projects/<id>/skills/promoted`` layer so the same skill name can exist in both
places while staying source-aware at execution time.

Version handling
----------------
Each SKILL.md declares a ``version`` field (semver). Multiple directories may
declare the same skill name with different versions -- and even the same version
from different provenances -- so the cache is keyed by ``(name, version,
provenance)``.

``get(name)``                               -> highest version using layer order
``get(name, version=X)``                    -> exact version using layer order
``get(name, version=X, provenance=Y)``      -> exact source/version lookup
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog
import yaml
from packaging.version import Version

from hive.errors import NotFoundError, SkillError

logger = structlog.get_logger("hive.skills.registry")

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---", re.DOTALL)
_DEFAULT_PROVENANCE = "builtin"
_PROJECT_LOCAL_PROVENANCE = "project-local"
_DEFAULT_USAGE_HINT_MAX_LINES = 12
_DEFAULT_USAGE_HINT_MAX_CHARS = 600


@dataclass(frozen=True)
class SkillSearchLayer:
    """One filesystem layer participating in skill resolution."""

    root: Path
    provenance: str


@dataclass
class SkillMeta:
    """Parsed metadata from a skill's SKILL.md frontmatter."""

    name: str
    version: str
    description: str
    skill_type: str
    script_path: Path
    metadata_version: int = 1
    config_schema: dict = field(default_factory=dict)
    pipeline_stage: str | None = None
    compatible_group_types: list[str] = field(default_factory=lambda: ["internal", "client"])
    compatible_agent_roles: list[str] = field(default_factory=lambda: ["scout"])
    trigger_intent: str = "*"
    network_access: bool = False
    required_credentials: list[str] = field(default_factory=list)
    required_tools: list[str] = field(default_factory=list)
    timeout_seconds: int | None = None
    safe_for_parallel: bool = False
    estimated_cost: str = "unknown"
    preferred_model: str | None = None
    produces_artifacts: bool = False
    artifact_types: list[str] = field(default_factory=list)
    capabilities: list[str] = field(default_factory=list)
    provenance: str = _DEFAULT_PROVENANCE

    def effective_timeout_seconds(self, default_timeout: int) -> int:
        """Return the configured timeout hint or the pipeline default."""
        return self.timeout_seconds if self.timeout_seconds is not None else default_timeout

    def supports_agent_role(self, agent_role: str) -> bool:
        """Return True when this skill explicitly supports the given agent role."""
        return agent_role in self.compatible_agent_roles


@dataclass(frozen=True)
class SkillUsageHint:
    """Bounded usage guidance loaded from the SKILL.md body on demand."""

    text: str
    truncated: bool


class SkillRegistry:
    """Discover and resolve versioned skills across ordered search layers."""

    def __init__(
        self,
        skills_root: Path | None = None,
        *,
        search_layers: tuple[SkillSearchLayer, ...] | None = None,
    ):
        builtin_root = skills_root or self._default_builtin_root()
        self._layers = search_layers or (SkillSearchLayer(root=builtin_root, provenance=_DEFAULT_PROVENANCE),)
        self._priority_by_provenance = {layer.provenance: index for index, layer in enumerate(self._layers)}
        self._cache: dict[tuple[str, str, str], SkillMeta] = {}

    @classmethod
    def for_project(
        cls,
        project_root: Path,
        *,
        builtin_root: Path | None = None,
    ) -> SkillRegistry:
        """Return a registry that resolves project-local promoted skills first."""
        builtin = builtin_root or (project_root.parent.parent / "skills")
        return cls(
            search_layers=(
                SkillSearchLayer(root=project_root / "skills" / "promoted", provenance=_PROJECT_LOCAL_PROVENANCE),
                SkillSearchLayer(root=builtin, provenance=_DEFAULT_PROVENANCE),
            )
        )

    def load_all(self) -> dict[tuple[str, str, str], SkillMeta]:
        """Scan all configured roots and populate the cache."""
        self._cache.clear()
        for layer in self._layers:
            self._scan_layer(layer, replace_existing=True)

        logger.info("skills.registry_loaded", count=len(self._cache))
        return self._cache

    def get(
        self,
        skill_name: str,
        version: str = "latest",
        *,
        provenance: str | None = None,
    ) -> SkillMeta:
        """Return SkillMeta for one skill, version, and optional provenance."""
        if not self._cache:
            self._lazy_scan()

        if version == "latest":
            return self._resolve_latest(skill_name, provenance=provenance)

        match = self._resolve_exact(skill_name, version, provenance=provenance)
        if match is not None:
            return match

        self._lazy_scan(force=True)
        match = self._resolve_exact(skill_name, version, provenance=provenance)
        if match is not None:
            return match

        raise NotFoundError(f"Skill not found: {skill_name!r} version={version!r} provenance={provenance!r}")

    def get_for_agent_role(
        self,
        skill_name: str,
        *,
        agent_role: str,
        version: str = "latest",
        provenance: str | None = None,
    ) -> SkillMeta:
        """Return the best skill candidate that supports the requested agent role."""
        if not self._cache:
            self._lazy_scan()

        if version == "latest":
            return self._resolve_latest_for_agent_role(skill_name, agent_role=agent_role, provenance=provenance)

        match = self._resolve_exact_for_agent_role(
            skill_name,
            version,
            agent_role=agent_role,
            provenance=provenance,
        )
        if match is not None:
            return match

        self._lazy_scan(force=True)
        match = self._resolve_exact_for_agent_role(
            skill_name,
            version,
            agent_role=agent_role,
            provenance=provenance,
        )
        if match is not None:
            return match

        raise NotFoundError(
            f"Skill not found for agent role: {skill_name!r} version={version!r} "
            f"provenance={provenance!r} agent_role={agent_role!r}"
        )

    def get_usage_hint(
        self,
        skill_name: str,
        version: str = "latest",
        *,
        provenance: str | None = None,
        max_lines: int = _DEFAULT_USAGE_HINT_MAX_LINES,
        max_chars: int = _DEFAULT_USAGE_HINT_MAX_CHARS,
    ) -> SkillUsageHint:
        """Return a bounded excerpt from the skill markdown body on explicit request."""
        meta = self.get(skill_name, version=version, provenance=provenance)
        skill_md_path = meta.script_path.parent.parent / "SKILL.md"
        body = self._extract_skill_body(skill_md_path.read_text(encoding="utf-8"))
        return self._build_usage_hint(body, max_lines=max_lines, max_chars=max_chars)

    def list_names(self) -> list[str]:
        """Return unique skill names across all configured roots."""
        if not self._cache:
            self.load_all()
        seen: set[str] = set()
        names: list[str] = []
        for name, _, _ in self._cache:
            if name not in seen:
                seen.add(name)
                names.append(name)
        return names

    @classmethod
    def parse_skill_file(
        cls,
        skill_md_path: Path,
        *,
        provenance: str = _DEFAULT_PROVENANCE,
    ) -> SkillMeta:
        """Parse one SKILL.md file without scanning an entire root."""
        return cls(skills_root=skill_md_path.parent)._parse_skill_md(skill_md_path, provenance=provenance)

    @staticmethod
    def _default_builtin_root() -> Path:
        return Path(__file__).parent.parent.parent / "skills"

    def _lazy_scan(self, *, force: bool = False) -> None:
        if self._cache and not force:
            return
        for layer in self._layers:
            self._scan_layer(layer, replace_existing=False)

    def _scan_layer(self, layer: SkillSearchLayer, *, replace_existing: bool) -> None:
        if not layer.root.exists():
            logger.debug("skills.root_missing", path=str(layer.root), provenance=layer.provenance)
            return

        for skill_md in layer.root.rglob("SKILL.md"):
            try:
                meta = self._parse_skill_md(skill_md, provenance=layer.provenance)
                cache_key = (meta.name, meta.version, meta.provenance)
                if replace_existing:
                    self._cache[cache_key] = meta
                else:
                    self._cache.setdefault(cache_key, meta)
                logger.debug(
                    "skills.loaded",
                    name=meta.name,
                    version=meta.version,
                    provenance=meta.provenance,
                    type=meta.skill_type,
                )
            except Exception as exc:
                logger.warning("skills.load_failed", path=str(skill_md), error=str(exc))

    def _resolve_exact(self, skill_name: str, version: str, *, provenance: str | None) -> SkillMeta | None:
        candidates = [
            meta
            for (name, cached_version, cached_provenance), meta in self._cache.items()
            if name == skill_name
            and cached_version == version
            and (provenance is None or cached_provenance == provenance)
        ]
        if not candidates:
            return None
        return self._pick_preferred_candidate(candidates)

    def _resolve_latest(self, skill_name: str, *, provenance: str | None) -> SkillMeta:
        candidates = [
            meta
            for (name, _, cached_provenance), meta in self._cache.items()
            if name == skill_name and (provenance is None or cached_provenance == provenance)
        ]
        if not candidates:
            raise NotFoundError(f"Skill not found: {skill_name!r}")

        def _sort_key(meta: SkillMeta) -> tuple[Version, int]:
            try:
                parsed = Version(meta.version)
            except Exception:
                parsed = Version("0.0.0")
            return parsed, -self._priority_by_provenance.get(meta.provenance, len(self._layers))

        return max(candidates, key=_sort_key)

    def _resolve_exact_for_agent_role(
        self,
        skill_name: str,
        version: str,
        *,
        agent_role: str,
        provenance: str | None,
    ) -> SkillMeta | None:
        candidates = [
            meta
            for (name, cached_version, cached_provenance), meta in self._cache.items()
            if name == skill_name
            and cached_version == version
            and (provenance is None or cached_provenance == provenance)
            and meta.supports_agent_role(agent_role)
        ]
        if not candidates:
            return None
        return self._pick_preferred_candidate(candidates)

    def _resolve_latest_for_agent_role(
        self,
        skill_name: str,
        *,
        agent_role: str,
        provenance: str | None,
    ) -> SkillMeta:
        candidates = [
            meta
            for (name, _, cached_provenance), meta in self._cache.items()
            if name == skill_name
            and (provenance is None or cached_provenance == provenance)
            and meta.supports_agent_role(agent_role)
        ]
        if not candidates:
            raise NotFoundError(f"Skill not found for agent role: {skill_name!r} role={agent_role!r}")

        def _sort_key(meta: SkillMeta) -> tuple[Version, int]:
            try:
                parsed = Version(meta.version)
            except Exception:
                parsed = Version("0.0.0")
            return parsed, -self._priority_by_provenance.get(meta.provenance, len(self._layers))

        return max(candidates, key=_sort_key)

    def _pick_preferred_candidate(self, candidates: list[SkillMeta]) -> SkillMeta:
        return min(
            candidates,
            key=lambda meta: self._priority_by_provenance.get(meta.provenance, len(self._layers)),
        )

    @staticmethod
    def _extract_skill_body(content: str) -> str:
        match = _FRONTMATTER_RE.match(content)
        if not match:
            raise SkillError("No YAML frontmatter found while extracting skill body.")
        return content[match.end() :].strip()

    @classmethod
    def _build_usage_hint(cls, body: str, *, max_lines: int, max_chars: int) -> SkillUsageHint:
        if max_lines <= 0 or max_chars <= 0:
            raise SkillError("Usage hint limits must be positive integers.")

        trimmed_body = body.strip()
        if not trimmed_body:
            return SkillUsageHint(text="", truncated=False)

        normalized_lines = cls._normalize_usage_lines(trimmed_body.splitlines())
        truncated = len(normalized_lines) > max_lines
        excerpt_lines = normalized_lines[:max_lines]
        hint_text = "\n".join(excerpt_lines).strip()

        if len(hint_text) > max_chars:
            hint_text = hint_text[: max_chars - 1].rstrip() + "…"
            truncated = True
        elif truncated:
            hint_text = hint_text.rstrip()
            if not hint_text.endswith("…"):
                hint_text += "…"

        return SkillUsageHint(text=hint_text, truncated=truncated)

    @staticmethod
    def _normalize_usage_lines(lines: list[str]) -> list[str]:
        normalized: list[str] = []
        previous_blank = False
        for raw_line in lines:
            line = raw_line.rstrip()
            if not line.strip():
                if normalized and not previous_blank:
                    normalized.append("")
                previous_blank = True
                continue
            normalized.append(line)
            previous_blank = False
        while normalized and normalized[0] == "":
            normalized.pop(0)
        while normalized and normalized[-1] == "":
            normalized.pop()
        return normalized

    def _parse_skill_md(self, skill_md_path: Path, *, provenance: str) -> SkillMeta:
        content = skill_md_path.read_text(encoding="utf-8")
        match = _FRONTMATTER_RE.match(content)
        if not match:
            raise SkillError(f"No YAML frontmatter in {skill_md_path}")

        data = yaml.safe_load(match.group(1)) or {}
        name = data.get("name") or skill_md_path.parent.name

        script_path = skill_md_path.parent / "scripts" / "run.py"
        if not script_path.exists():
            raise SkillError(f"Missing script: {script_path}")

        metadata_version = self._parse_int(data, "metadata_version", default=1)
        pipeline_stage = self._parse_optional_string(data, "pipeline_stage")
        required_credentials = self._parse_string_list(data, "required_credentials")
        required_tools = self._parse_string_list(data, "required_tools")
        compatible_agent_roles = self._parse_string_list(data, "compatible_agent_roles") or ["scout"]
        timeout_seconds = self._parse_optional_int(data, "timeout_seconds")
        estimated_cost = self._parse_optional_string(data, "estimated_cost") or "unknown"
        preferred_model = self._parse_optional_string(data, "preferred_model")
        artifact_types = self._parse_string_list(data, "artifact_types")
        capabilities = self._parse_string_list(data, "capabilities")
        declared_provenance = self._parse_optional_string(data, "provenance")

        return SkillMeta(
            name=name,
            metadata_version=metadata_version,
            version=str(data.get("version", "1.0.0")),
            description=data.get("description", ""),
            skill_type=data.get("skill_type", "handler"),
            script_path=script_path,
            config_schema=data.get("config_schema", {}),
            pipeline_stage=pipeline_stage,
            compatible_group_types=data.get("compatible_group_types", ["internal", "client"]),
            compatible_agent_roles=compatible_agent_roles,
            trigger_intent=data.get("trigger_intent", "*"),
            network_access=bool(data.get("network_access", False)),
            required_credentials=required_credentials,
            required_tools=required_tools,
            timeout_seconds=timeout_seconds,
            safe_for_parallel=bool(data.get("safe_for_parallel", False)),
            estimated_cost=estimated_cost,
            preferred_model=preferred_model,
            produces_artifacts=bool(data.get("produces_artifacts", False)),
            artifact_types=artifact_types,
            capabilities=capabilities,
            provenance=declared_provenance or provenance,
        )

    @staticmethod
    def _parse_string_list(data: dict[str, Any], key: str) -> list[str]:
        raw_value = data.get(key)
        if raw_value is None:
            return []
        if isinstance(raw_value, str):
            return [raw_value]
        if isinstance(raw_value, list):
            values: list[str] = []
            for item in raw_value:
                if not isinstance(item, str):
                    raise SkillError(f"Field '{key}' must contain only strings")
                values.append(item)
            return values
        raise SkillError(f"Field '{key}' must be a string or list of strings")

    @staticmethod
    def _parse_optional_string(data: dict[str, Any], key: str) -> str | None:
        raw_value = data.get(key)
        if raw_value is None:
            return None
        if not isinstance(raw_value, str):
            raise SkillError(f"Field '{key}' must be a string")
        return raw_value

    @staticmethod
    def _parse_int(data: dict[str, Any], key: str, *, default: int) -> int:
        raw_value = data.get(key, default)
        if isinstance(raw_value, bool) or not isinstance(raw_value, int):
            raise SkillError(f"Field '{key}' must be an integer")
        return raw_value

    @staticmethod
    def _parse_optional_int(data: dict[str, Any], key: str) -> int | None:
        raw_value = data.get(key)
        if raw_value is None:
            return None
        if isinstance(raw_value, bool) or not isinstance(raw_value, int):
            raise SkillError(f"Field '{key}' must be an integer")
        return raw_value
