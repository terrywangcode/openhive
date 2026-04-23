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
    skills_root = agent_skills_root(project_root=project_root, agent_id=agent_id)
    target_dir = materialized_skill_dir(
        project_root=project_root,
        agent_id=agent_id,
        runtime_name=runtime_name,
    )
    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(source_dir, target_dir)
    _materialize_shared_skill_support(source_dir=source_dir, target_skills_root=skills_root)
    return MaterializedSkillSnapshot(
        local_path=target_dir.relative_to(project_root).as_posix(),
        fingerprint=fingerprint_skill_tree(target_dir),
    )


def _materialize_shared_skill_support(*, source_dir: Path, target_skills_root: Path) -> None:
    """Mirror shared helper modules needed by materialized runtime skills.

    Skill scripts commonly import helper modules from a sibling ``_shared``
    package at the skills-root level. When an individual skill is copied into an
    agent-local runtime workspace, mirror that helper tree as well so the
    subprocess keeps the same import surface as the source template.
    """
    shared_source = source_dir.parent.parent / "_shared"
    if not shared_source.exists() or not shared_source.is_dir():
        return

    shared_target = target_skills_root / "_shared"
    shutil.copytree(shared_source, shared_target, dirs_exist_ok=True)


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


def _resolve_materialized_skill_dir(*, project_root: Path, local_path: str) -> Path:
    """Resolve one stored local skill path inside the project root."""
    candidate = (project_root / local_path).resolve(strict=False)
    resolved_project_root = project_root.resolve(strict=False)
    if not candidate.is_relative_to(resolved_project_root):
        raise ValueError(f"Local skill path {local_path!r} escapes the project workspace.")
    return candidate


def read_materialized_skill_content(
    *,
    project_root: Path,
    local_path: str,
) -> tuple[str, str]:
    """Return the editable content for one materialized local skill copy."""
    skill_dir = _resolve_materialized_skill_dir(project_root=project_root, local_path=local_path)
    skill_md_path = skill_dir / "SKILL.md"
    script_path = skill_dir / "scripts" / "run.py"
    if not skill_dir.exists():
        raise FileNotFoundError(f"Materialized skill directory {local_path!r} does not exist.")
    if not skill_md_path.exists():
        raise FileNotFoundError(f"Materialized skill {local_path!r} is missing SKILL.md.")
    if not script_path.exists():
        raise FileNotFoundError(f"Materialized skill {local_path!r} is missing scripts/run.py.")
    return (
        skill_md_path.read_text(encoding="utf-8"),
        script_path.read_text(encoding="utf-8"),
    )


def write_materialized_skill_content(
    *,
    project_root: Path,
    local_path: str,
    skill_markdown: str,
    script_content: str,
) -> None:
    """Persist edited content for one materialized local skill copy."""
    skill_dir = _resolve_materialized_skill_dir(project_root=project_root, local_path=local_path)
    if not skill_dir.exists():
        raise FileNotFoundError(f"Materialized skill directory {local_path!r} does not exist.")
    skill_md_path = skill_dir / "SKILL.md"
    script_path = skill_dir / "scripts" / "run.py"
    script_path.parent.mkdir(parents=True, exist_ok=True)
    skill_md_path.write_text(skill_markdown, encoding="utf-8")
    script_path.write_text(script_content, encoding="utf-8")
