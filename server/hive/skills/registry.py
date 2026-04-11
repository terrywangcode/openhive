"""SkillRegistry — loads SKILL.md metadata and resolves skill script paths.

Skills are discovered from the skills/ directory at the server root.
The registry is shared by Scout (interactive) and Forager (pipeline) callers.

Version handling
----------------
Each SKILL.md declares a ``version`` field (semver).  Multiple directories
may declare the same skill name with different versions — they coexist in the
cache keyed by ``(name, version)``.

``get(name)``              → returns the highest semver available ("latest")
``get(name, version=X)``   → returns exactly that version, or NotFoundError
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

# Regex to extract YAML frontmatter from SKILL.md
_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---", re.DOTALL)


@dataclass
class SkillMeta:
    """Parsed metadata from a skill's SKILL.md frontmatter."""

    name: str
    version: str
    description: str
    skill_type: str                          # classifier | detector | handler | core
    script_path: Path                         # absolute path to scripts/run.py
    metadata_version: int = 1
    config_schema: dict = field(default_factory=dict)
    pipeline_stage: str | None = None
    compatible_group_types: list[str] = field(default_factory=lambda: ["internal", "client"])
    trigger_intent: str = "*"
    network_access: bool = False              # True → skip unshare --net isolation
    required_credentials: list[str] = field(default_factory=list)
    required_tools: list[str] = field(default_factory=list)
    timeout_seconds: int | None = None
    safe_for_parallel: bool = False
    estimated_cost: str = "unknown"
    preferred_model: str | None = None
    produces_artifacts: bool = False
    artifact_types: list[str] = field(default_factory=list)
    capabilities: list[str] = field(default_factory=list)
    provenance: str = "local"

    def effective_timeout_seconds(self, default_timeout: int) -> int:
        """Return the configured timeout hint or the pipeline default."""
        return self.timeout_seconds if self.timeout_seconds is not None else default_timeout


class SkillRegistry:
    """Discovers and loads skill metadata from the skills/ directory.

    Skills are NOT imported — they are always run as subprocesses.

    The internal cache is keyed by ``(name, version)`` to support multiple
    versions of the same skill coexisting on disk.
    """

    def __init__(self, skills_root: Path | None = None):
        # Default: server/skills/ (sibling of hive/)
        self._root = skills_root or (Path(__file__).parent.parent.parent / "skills")
        self._cache: dict[tuple[str, str], SkillMeta] = {}

    def load_all(self) -> dict[tuple[str, str], SkillMeta]:
        """Scan the skills root and load all SKILL.md files.

        Returns:
            Mapping of ``(name, version)`` → SkillMeta.
        """
        self._cache.clear()
        if not self._root.exists():
            logger.warning("skills.root_missing", path=str(self._root))
            return {}

        for skill_md in self._root.rglob("SKILL.md"):
            try:
                meta = self._parse_skill_md(skill_md)
                self._cache[(meta.name, meta.version)] = meta
                logger.debug("skills.loaded", name=meta.name, version=meta.version, type=meta.skill_type)
            except Exception as exc:
                logger.warning("skills.load_failed", path=str(skill_md), error=str(exc))

        logger.info("skills.registry_loaded", count=len(self._cache))
        return self._cache

    def get(self, skill_name: str, version: str = "latest") -> SkillMeta:
        """Return SkillMeta for *skill_name* at *version*.

        Args:
            skill_name: Skill name as declared in SKILL.md.
            version: Exact semver string, or ``"latest"`` (default) to resolve
                     the highest available version.

        Raises:
            NotFoundError: if the skill (or requested version) is not found.
        """
        # Populate cache lazily on first access
        if not self._cache:
            self._lazy_scan()

        if version == "latest":
            return self._resolve_latest(skill_name)

        key = (skill_name, version)
        if key in self._cache:
            return self._cache[key]

        # Not found in cache — do a fresh lazy scan in case new skills appeared
        if self._root.exists():
            for skill_md in self._root.rglob("SKILL.md"):
                try:
                    meta = self._parse_skill_md(skill_md)
                    self._cache[(meta.name, meta.version)] = meta
                    if meta.name == skill_name and meta.version == version:
                        return meta
                except Exception:
                    pass

        raise NotFoundError(f"Skill not found: {skill_name!r} version={version!r}")

    def list_names(self) -> list[str]:
        """Return unique skill names (triggers a full scan if cache is empty)."""
        if not self._cache:
            self.load_all()
        seen: set[str] = set()
        result: list[str] = []
        for name, _ver in self._cache:
            if name not in seen:
                seen.add(name)
                result.append(name)
        return result

    @classmethod
    def parse_skill_file(cls, skill_md_path: Path) -> SkillMeta:
        """Parse one SKILL.md file without scanning an entire root."""
        return cls(skills_root=skill_md_path.parent)._parse_skill_md(skill_md_path)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _lazy_scan(self) -> None:
        """Scan disk without clearing existing cache entries."""
        if not self._root.exists():
            return
        for skill_md in self._root.rglob("SKILL.md"):
            try:
                meta = self._parse_skill_md(skill_md)
                self._cache.setdefault((meta.name, meta.version), meta)
            except Exception:
                pass

    def _resolve_latest(self, skill_name: str) -> SkillMeta:
        """Return the SkillMeta with the highest semver for *skill_name*."""
        candidates = [
            meta for (name, _ver), meta in self._cache.items()
            if name == skill_name
        ]
        if not candidates:
            raise NotFoundError(f"Skill not found: {skill_name!r}")

        def _sort_key(m: SkillMeta) -> Version:
            try:
                return Version(m.version)
            except Exception:
                return Version("0.0.0")

        return max(candidates, key=_sort_key)

    def _parse_skill_md(self, skill_md_path: Path) -> SkillMeta:
        """Parse YAML frontmatter from a SKILL.md file."""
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
        timeout_seconds = self._parse_optional_int(data, "timeout_seconds")
        estimated_cost = self._parse_optional_string(data, "estimated_cost") or "unknown"
        preferred_model = self._parse_optional_string(data, "preferred_model")
        artifact_types = self._parse_string_list(data, "artifact_types")
        capabilities = self._parse_string_list(data, "capabilities")
        provenance = self._parse_optional_string(data, "provenance") or "local"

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
            provenance=provenance,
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
