"""Helpers for normalized installed-skill assignments."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

SkillSource = Literal["builtin", "project-local"]


@dataclass(frozen=True)
class SkillAssignment:
    """One installed skill entry carried through Scout runtime config."""

    name: str
    version: str = "latest"
    config: dict[str, Any] = field(default_factory=dict)
    source: SkillSource = "builtin"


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

    return SkillAssignment(
        name=name,
        version=normalized_version,
        config=normalized_config,
        source=normalized_source,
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
