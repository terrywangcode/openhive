"""Lazy backfill for legacy installed-skill assignments.

Legacy installed skill entries may only carry `name` / `version` metadata and
rely on template-first execution. The current runtime expects agent-local
materialized copies plus provenance metadata. This module upgrades older
assignments in place the first time a target agent's config is loaded.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from hive.errors import NotFoundError
from hive.skills.assignments import SkillAssignment, normalize_skill_assignments
from hive.skills.materialization import (
    MaterializedSkillSnapshot,
    fingerprint_skill_tree,
    materialize_skill_copy,
    materialized_skill_dir,
)
from hive.skills.registry import SkillRegistry


class InstalledSkillBackfillError(RuntimeError):
    """Raised when one legacy installed skill cannot be backfilled safely."""


@dataclass(frozen=True)
class InstalledSkillBackfillRecord:
    """One normalized installed-skill entry produced by the backfill service."""

    assignment: SkillAssignment
    persisted_entry: object
    changed: bool
    materialized: bool
    adopted_existing_copy: bool
    blocked_reason: str | None = None


@dataclass(frozen=True)
class InstalledSkillBackfillResult:
    """Backfill result for one Keeper or Scout installed-skill config."""

    target_agent_id: str
    target_agent_role: str
    config_path: str
    changed: bool
    records: tuple[InstalledSkillBackfillRecord, ...]

    @property
    def assignment_count(self) -> int:
        return len(self.records)


class InstalledSkillBackfillService:
    """Materialize and persist missing local-copy metadata for legacy installs."""

    def __init__(self, project_root: Path) -> None:
        self._project_root = project_root
        self._registry = SkillRegistry.for_project(project_root)

    def backfill_keeper_assignments(self) -> InstalledSkillBackfillResult:
        config_path = self._project_root / "config.yaml"
        config = _read_yaml(config_path)
        keeper_block = config.get("keeper")
        keeper_config = dict(keeper_block) if isinstance(keeper_block, dict) else {}
        result = self._backfill_entries(
            target_agent_id=f"keeper:{self._project_root.name}",
            target_agent_role="keeper",
            config_path=config_path,
            raw_entries=keeper_config.get("installed_skills"),
        )
        if result.changed:
            keeper_config["installed_skills"] = _serialize_records(result.records)
            config["keeper"] = keeper_config
            _write_yaml(config_path, config)
        return result

    def backfill_scout_assignments(
        self,
        *,
        group_id: str,
        target_agent_id: str,
    ) -> InstalledSkillBackfillResult:
        config_path = self._project_root / "groups" / group_id / "config.yaml"
        config = _read_yaml(config_path)
        result = self._backfill_entries(
            target_agent_id=target_agent_id,
            target_agent_role="scout",
            config_path=config_path,
            raw_entries=config.get("installed_skills"),
        )
        if result.changed:
            config["installed_skills"] = _serialize_records(result.records)
            _write_yaml(config_path, config)
        return result

    def _backfill_entries(
        self,
        *,
        target_agent_id: str,
        target_agent_role: str,
        config_path: Path,
        raw_entries: object,
    ) -> InstalledSkillBackfillResult:
        raw_items = list(raw_entries) if isinstance(raw_entries, list) else []
        assignments = normalize_skill_assignments(raw_items)
        records = tuple(
            self._backfill_assignment(
                target_agent_id=target_agent_id,
                target_agent_role=target_agent_role,
                raw_entry=raw_entry,
                assignment=assignment,
            )
            for raw_entry, assignment in zip(raw_items, assignments, strict=False)
        )
        return InstalledSkillBackfillResult(
            target_agent_id=target_agent_id,
            target_agent_role=target_agent_role,
            config_path=config_path.relative_to(self._project_root).as_posix(),
            changed=any(record.changed for record in records),
            records=records,
        )

    def _backfill_assignment(
        self,
        *,
        target_agent_id: str,
        target_agent_role: str,
        raw_entry: object,
        assignment: SkillAssignment,
    ) -> InstalledSkillBackfillRecord:
        changed = False
        materialized = False
        adopted_existing_copy = False

        template_name = assignment.effective_template_name
        template_name_was_missing = assignment.template_name is None

        local_path = assignment.local_path
        materialized_fingerprint = assignment.materialized_fingerprint

        if local_path:
            skill_dir = _resolve_local_dir(project_root=self._project_root, local_path=local_path)
            if skill_dir.exists():
                if materialized_fingerprint is None:
                    materialized_fingerprint = fingerprint_skill_tree(skill_dir)
                    changed = True
                if template_name_was_missing:
                    changed = True
            else:
                try:
                    snapshot = self._materialize_assignment(
                        target_agent_id=target_agent_id,
                        target_agent_role=target_agent_role,
                        assignment=assignment,
                    )
                except InstalledSkillBackfillError as exc:
                    return self._blocked_record(
                        assignment=assignment,
                        template_name=template_name,
                        local_path=local_path,
                        materialized_fingerprint=materialized_fingerprint,
                        raw_entry=raw_entry,
                        blocked_reason=str(exc),
                    )
                local_path = snapshot.local_path
                materialized_fingerprint = snapshot.fingerprint
                materialized = True
                changed = True
        else:
            expected_dir = materialized_skill_dir(
                project_root=self._project_root,
                agent_id=target_agent_id,
                runtime_name=assignment.name,
            )
            if expected_dir.exists():
                local_path = expected_dir.relative_to(self._project_root).as_posix()
                materialized_fingerprint = fingerprint_skill_tree(expected_dir)
                adopted_existing_copy = True
            else:
                try:
                    snapshot = self._materialize_assignment(
                        target_agent_id=target_agent_id,
                        target_agent_role=target_agent_role,
                        assignment=assignment,
                    )
                except InstalledSkillBackfillError as exc:
                    return self._blocked_record(
                        assignment=assignment,
                        template_name=template_name,
                        local_path=None,
                        materialized_fingerprint=None,
                        raw_entry=raw_entry,
                        blocked_reason=str(exc),
                    )
                local_path = snapshot.local_path
                materialized_fingerprint = snapshot.fingerprint
                materialized = True
            changed = True

        updated_assignment = SkillAssignment(
            name=assignment.name,
            version=assignment.version,
            config=dict(assignment.config),
            source=assignment.source,
            template_name=template_name,
            local_path=local_path,
            materialized_fingerprint=materialized_fingerprint,
            install_mode=assignment.install_mode,
        )
        return InstalledSkillBackfillRecord(
            assignment=updated_assignment,
            persisted_entry=_merge_serialized_assignment(raw_entry, updated_assignment),
            changed=changed,
            materialized=materialized,
            adopted_existing_copy=adopted_existing_copy,
        )

    @staticmethod
    def _blocked_record(
        *,
        assignment: SkillAssignment,
        template_name: str,
        local_path: str | None,
        materialized_fingerprint: str | None,
        raw_entry: object,
        blocked_reason: str,
    ) -> InstalledSkillBackfillRecord:
        return InstalledSkillBackfillRecord(
            assignment=SkillAssignment(
                name=assignment.name,
                version=assignment.version,
                config=dict(assignment.config),
                source=assignment.source,
                template_name=template_name,
                local_path=local_path,
                materialized_fingerprint=materialized_fingerprint,
                install_mode=assignment.install_mode,
            ),
            persisted_entry=raw_entry if isinstance(raw_entry, (str, dict)) else _serialize_assignment(assignment),
            changed=False,
            materialized=False,
            adopted_existing_copy=False,
            blocked_reason=blocked_reason,
        )

    def _materialize_assignment(
        self,
        *,
        target_agent_id: str,
        target_agent_role: str,
        assignment: SkillAssignment,
    ) -> MaterializedSkillSnapshot:
        template_name = assignment.effective_template_name
        try:
            skill_meta = self._registry.get_for_agent_role(
                template_name,
                agent_role=target_agent_role,
                version=assignment.version,
                provenance=assignment.source,
            )
        except NotFoundError as exc:
            raise InstalledSkillBackfillError(
                f"Cannot backfill installed skill {assignment.name!r} for {target_agent_id!r}: "
                f"template {template_name!r} version {assignment.version!r} provenance {assignment.source!r} "
                "is unavailable."
            ) from exc

        return materialize_skill_copy(
            project_root=self._project_root,
            agent_id=target_agent_id,
            runtime_name=assignment.name,
            source_dir=skill_meta.script_path.parent.parent,
        )


def _resolve_local_dir(*, project_root: Path, local_path: str) -> Path:
    candidate = (project_root / local_path).resolve(strict=False)
    resolved_project_root = project_root.resolve(strict=False)
    if not candidate.is_relative_to(resolved_project_root):
        raise InstalledSkillBackfillError(
            f"Installed skill local_path {local_path!r} escapes the project workspace."
        )
    return candidate


def _serialize_records(records: tuple[InstalledSkillBackfillRecord, ...]) -> list[object]:
    serialized: list[object] = []
    for record in records:
        if isinstance(record.persisted_entry, dict):
            serialized.append(dict(record.persisted_entry))
            continue
        if isinstance(record.persisted_entry, str):
            serialized.append(record.persisted_entry)
            continue
        serialized.append(_serialize_assignment(record.assignment))
    return serialized


def _serialize_assignment(assignment: SkillAssignment) -> dict[str, object]:
    entry: dict[str, object] = {
        "name": assignment.name,
        "version": assignment.version,
        "source": assignment.source,
        "template_name": assignment.effective_template_name,
        "local_path": assignment.local_path,
        "materialized_fingerprint": assignment.materialized_fingerprint,
        "install_mode": assignment.install_mode,
    }
    if assignment.config:
        entry["config"] = dict(assignment.config)
    return entry


def _merge_serialized_assignment(raw_entry: object, assignment: SkillAssignment) -> dict[str, object]:
    """Update normalized fields without dropping extension-management metadata."""
    entry = dict(raw_entry) if isinstance(raw_entry, dict) else {}
    entry.update(_serialize_assignment(assignment))
    return entry


def _read_yaml(path: Path) -> dict[str, object]:
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open(encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle) or {}
    if not isinstance(loaded, dict):
        raise InstalledSkillBackfillError(f"Expected mapping data in {path}.")
    return dict(loaded)


def _write_yaml(path: Path, payload: dict[str, object]) -> None:
    path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
