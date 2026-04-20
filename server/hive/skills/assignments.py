"""Helpers for normalized installed-skill assignments."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

SkillSource = Literal["builtin", "project-local"]
SkillInstallMode = Literal["catalog", "override"]


@dataclass(frozen=True)
class SkillAssignment:
    """One installed skill entry carried through agent runtime config."""

    name: str
    version: str = "latest"
    config: dict[str, Any] = field(default_factory=dict)
    source: SkillSource = "builtin"
    template_name: str | None = None
    local_path: str | None = None
    materialized_fingerprint: str | None = None
    install_mode: SkillInstallMode = "catalog"

    @property
    def effective_template_name(self) -> str:
        return self.template_name or self.name


def normalize_skill_assignment(raw_assignment: object) -> SkillAssignment:
    """Return a normalized assignment from legacy string or dict config data."""
    if isinstance(raw_assignment, SkillAssignment):
        return raw_assignment
    if isinstance(raw_assignment, str):
        return SkillAssignment(name=raw_assignment)
    if not isinstance(raw_assignment, dict):
        raise TypeError(f"Unsupported skill assignment type: {type(raw_assignment)!r}")

    name = raw_assignment.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("Installed skill entries must include a non-empty name.")

    version = raw_assignment.get("version")
    normalized_version = version if isinstance(version, str) and version else "latest"

    config = raw_assignment.get("config")
    normalized_config = dict(config) if isinstance(config, dict) else {}

    source = raw_assignment.get("source") or raw_assignment.get("provenance") or "builtin"
    normalized_source: SkillSource = "project-local" if source == "project-local" else "builtin"
    template_name = raw_assignment.get("template_name")
    normalized_template_name = template_name if isinstance(template_name, str) and template_name else None
    local_path = raw_assignment.get("local_path")
    normalized_local_path = local_path if isinstance(local_path, str) and local_path else None
    materialized_fingerprint = raw_assignment.get("materialized_fingerprint")
    normalized_fingerprint = (
        materialized_fingerprint
        if isinstance(materialized_fingerprint, str) and materialized_fingerprint
        else None
    )
    install_mode = raw_assignment.get("install_mode")
    normalized_install_mode: SkillInstallMode = "override" if install_mode == "override" else "catalog"

    return SkillAssignment(
        name=name,
        version=normalized_version,
        config=normalized_config,
        source=normalized_source,
        template_name=normalized_template_name,
        local_path=normalized_local_path,
        materialized_fingerprint=normalized_fingerprint,
        install_mode=normalized_install_mode,
    )


def normalize_skill_assignments(raw_assignments: Sequence[object] | None) -> list[SkillAssignment]:
    """Normalize a whole installed_skills array while preserving order."""
    if not raw_assignments:
        return []
    return [normalize_skill_assignment(raw_assignment) for raw_assignment in raw_assignments]


def find_skill_assignment(assignments: list[SkillAssignment], skill_name: str) -> SkillAssignment | None:
    """Return the installed assignment for one skill name, if present."""
    for assignment in assignments:
        if assignment.name == skill_name:
            return assignment
    return None


def merge_assignment_input(assignment: SkillAssignment | None, input_data: dict[str, Any]) -> dict[str, Any]:
    """Merge pinned assignment config with one run_skill input payload."""
    if assignment is None:
        return dict(input_data)

    merged = dict(input_data)
    config_payload: dict[str, Any] = dict(assignment.config)
    runtime_config = input_data.get("config")
    if isinstance(runtime_config, dict):
        config_payload.update(runtime_config)
    if config_payload:
        merged["config"] = config_payload
    return merged
