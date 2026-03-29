"""Project template service — load YAML templates, apply to project config.

Templates live in ``server/templates/`` (one YAML per template).  They supply
default values for skills, schedules, pipeline steps, and keeper identity that
a new project gets automatically, saving the PM from manual config editing.

``apply_template`` follows a merge-without-overwrite policy: any key already
set in the base config takes priority over the template default.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import structlog
import yaml

from hive.errors import NotFoundError

logger = structlog.get_logger("hive.gateway.template_service")

# Default templates directory: server/templates/ (sibling of hive/)
_DEFAULT_TEMPLATES_ROOT = Path(__file__).parent.parent.parent / "templates"


@dataclass
class TemplateConfig:
    """Parsed representation of a project template YAML."""

    name: str
    description: str = ""
    keeper_identity: dict = field(default_factory=dict)
    default_skills: list[str] = field(default_factory=list)
    default_schedules: dict = field(default_factory=dict)
    pipeline_steps: list[str] = field(default_factory=list)


def load_templates(templates_root: Path | None = None) -> dict[str, TemplateConfig]:
    """Scan *templates_root* and return all template configs keyed by file stem.

    Returns an empty dict if the directory does not exist or has no YAML files.
    """
    root = templates_root or _DEFAULT_TEMPLATES_ROOT
    if not root.exists():
        logger.debug("template_service.root_missing", path=str(root))
        return {}

    templates: dict[str, TemplateConfig] = {}
    for yaml_path in sorted(root.glob("*.yaml")):
        try:
            raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
            data = raw.get("template", {})
            key = yaml_path.stem
            templates[key] = TemplateConfig(
                name=data.get("name", key),
                description=data.get("description", ""),
                keeper_identity=data.get("keeper_identity", {}),
                default_skills=data.get("default_skills", []),
                default_schedules=data.get("default_schedules", {}),
                pipeline_steps=data.get("pipeline_steps", []),
            )
            logger.debug("template_service.loaded", key=key, name=templates[key].name)
        except Exception as exc:
            logger.warning("template_service.load_failed", path=str(yaml_path), error=str(exc))

    logger.info("template_service.ready", count=len(templates))
    return templates


def get_template(name: str, templates_root: Path | None = None) -> TemplateConfig:
    """Return the template for *name*, raising NotFoundError if absent."""
    templates = load_templates(templates_root)
    if name not in templates:
        available = ", ".join(sorted(templates)) or "(none)"
        raise NotFoundError(
            f"Template {name!r} not found. Available: {available}"
        )
    return templates[name]


def apply_template(base_config: dict, template: TemplateConfig | None) -> dict:
    """Merge *template* defaults into *base_config* without overwriting existing keys.

    Args:
        base_config: The project config dict built so far (will be mutated in place).
        template: Template to apply, or ``None`` to skip (returns base unchanged).

    Returns:
        The updated config dict (same object as *base_config*).
    """
    if template is None:
        return base_config

    # keeper_identity: merge sub-keys without overwriting
    if template.keeper_identity:
        existing = base_config.setdefault("keeper_identity", {})
        for k, v in template.keeper_identity.items():
            existing.setdefault(k, v)

    # default_skills: set only if not already present
    if template.default_skills and "default_skills" not in base_config:
        base_config["default_skills"] = list(template.default_skills)

    # schedules: merge schedule entries without overwriting existing entries
    if template.default_schedules:
        schedules = base_config.setdefault("schedules", {})
        for sched_name, sched_cfg in template.default_schedules.items():
            schedules.setdefault(sched_name, sched_cfg)

    logger.debug("template_service.applied", template=template.name)
    return base_config
