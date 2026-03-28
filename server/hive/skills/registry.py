"""SkillRegistry — loads SKILL.md metadata and resolves skill script paths.

Skills are discovered from the skills/ directory at the server root.
The registry is shared by Scout (interactive) and Forager (pipeline) callers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import structlog
import yaml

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
    config_schema: dict = field(default_factory=dict)
    compatible_group_types: list[str] = field(default_factory=lambda: ["internal", "client"])
    trigger_intent: str = "*"
    network_access: bool = False              # True → skip unshare --net isolation


class SkillRegistry:
    """Discovers and loads skill metadata from the skills/ directory.

    Skills are NOT imported — they are always run as subprocesses.
    """

    def __init__(self, skills_root: Path | None = None):
        # Default: server/skills/ (sibling of hive/)
        self._root = skills_root or (Path(__file__).parent.parent.parent / "skills")
        self._cache: dict[str, SkillMeta] = {}

    def load_all(self) -> dict[str, SkillMeta]:
        """Scan the skills root and load all SKILL.md files. Returns name → SkillMeta."""
        self._cache.clear()
        if not self._root.exists():
            logger.warning("skills.root_missing", path=str(self._root))
            return {}

        for skill_md in self._root.rglob("SKILL.md"):
            try:
                meta = self._parse_skill_md(skill_md)
                self._cache[meta.name] = meta
                logger.debug("skills.loaded", name=meta.name, type=meta.skill_type)
            except Exception as exc:
                logger.warning("skills.load_failed", path=str(skill_md), error=str(exc))

        logger.info("skills.registry_loaded", count=len(self._cache))
        return self._cache

    def get(self, skill_name: str) -> SkillMeta:
        """Return SkillMeta for *skill_name*, loading from disk if not cached.

        Raises:
            NotFoundError: if the skill does not exist.
        """
        if skill_name in self._cache:
            return self._cache[skill_name]

        # Lazy search: find SKILL.md that declares this name
        if not self._root.exists():
            raise NotFoundError(f"Skill not found: {skill_name!r} (skills root missing)")

        for skill_md in self._root.rglob("SKILL.md"):
            try:
                meta = self._parse_skill_md(skill_md)
                self._cache[meta.name] = meta
                if meta.name == skill_name:
                    return meta
            except Exception:
                pass

        raise NotFoundError(f"Skill not found: {skill_name!r}")

    def list_names(self) -> list[str]:
        """Return all discovered skill names (triggers a full scan if cache is empty)."""
        if not self._cache:
            self.load_all()
        return list(self._cache.keys())

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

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

        return SkillMeta(
            name=name,
            version=str(data.get("version", "1.0.0")),
            description=data.get("description", ""),
            skill_type=data.get("skill_type", "handler"),
            script_path=script_path,
            config_schema=data.get("config_schema", {}),
            compatible_group_types=data.get("compatible_group_types", ["internal", "client"]),
            trigger_intent=data.get("trigger_intent", "*"),
            network_access=bool(data.get("network_access", False)),
        )
