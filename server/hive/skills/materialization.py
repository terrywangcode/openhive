"""Agent-local skill materialization helpers.

Builtin and promoted project-local skills are templates. Installing a skill to
one agent materializes a working copy under that agent's runtime workspace so
later edits and governed evolution mutate the local copy rather than the
template.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MaterializedSkillSnapshot:
    """One materialized runtime skill copy plus its fingerprint."""

    local_path: str
    fingerprint: str


def sanitize_agent_id_for_path(agent_id: str) -> str:
    """Return a filesystem-safe directory name for one agent id."""
    return agent_id.replace(":", "__")


def agent_runtime_dir(*, project_root: Path, agent_id: str) -> Path:
    """Return the runtime directory for one agent under a project workspace."""
    return project_root / "agents" / sanitize_agent_id_for_path(agent_id)


def agent_skills_root(*, project_root: Path, agent_id: str) -> Path:
    """Return the skill root for one agent-local runtime workspace."""
    return agent_runtime_dir(project_root=project_root, agent_id=agent_id) / "skills"


def materialized_skill_dir(*, project_root: Path, agent_id: str, runtime_name: str) -> Path:
    """Return the directory for one materialized local skill copy."""
    return agent_skills_root(project_root=project_root, agent_id=agent_id) / runtime_name


def snapshot_skill_tree(skill_dir: Path) -> dict[str, str]:
    """Return per-file fingerprints for one skill directory."""
    fingerprints: dict[str, str] = {}
    if not skill_dir.exists():
        return fingerprints

    for file_path in sorted(path for path in skill_dir.rglob("*") if path.is_file()):
        relative_path = file_path.relative_to(skill_dir).as_posix()
        fingerprints[relative_path] = hashlib.sha256(file_path.read_bytes()).hexdigest()
    return fingerprints


def fingerprint_skill_tree(skill_dir: Path) -> str:
    """Return a stable fingerprint for one skill directory tree."""
    payload = json.dumps(snapshot_skill_tree(skill_dir), ensure_ascii=True, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def materialize_skill_copy(
    *,
    project_root: Path,
    agent_id: str,
    runtime_name: str,
    source_dir: Path,
) -> MaterializedSkillSnapshot:
    """Copy one template skill into the agent-local runtime workspace."""
    target_dir = materialized_skill_dir(
        project_root=project_root,
        agent_id=agent_id,
        runtime_name=runtime_name,
    )
    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(source_dir, target_dir)
    return MaterializedSkillSnapshot(
        local_path=target_dir.relative_to(project_root).as_posix(),
        fingerprint=fingerprint_skill_tree(target_dir),
    )


def remove_materialized_skill_copy(
    *,
    project_root: Path,
    agent_id: str,
    runtime_name: str,
) -> None:
    """Delete one materialized agent-local skill copy when present."""
    target_dir = materialized_skill_dir(
        project_root=project_root,
        agent_id=agent_id,
        runtime_name=runtime_name,
    )
    if target_dir.exists():
        shutil.rmtree(target_dir)


def detect_local_skill_state(
    *,
    project_root: Path,
    local_path: str | None,
    expected_fingerprint: str | None,
) -> str | None:
    """Return the current local state for one materialized skill copy."""
    if not local_path:
        return None
    skill_dir = project_root / local_path
    if not skill_dir.exists():
        return "missing"
    if not expected_fingerprint:
        return "clean"
    current = fingerprint_skill_tree(skill_dir)
    return "clean" if current == expected_fingerprint else "dirty"
