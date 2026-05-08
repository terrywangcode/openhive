"""Helpers for extension-managed installed-skill activation and cleanup."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol, cast

import yaml
from sqlalchemy import select

from hive.db.models import Agent, ExtensionAssignment
from hive.extensions.catalog import InstalledExtensionRecord, InstallState
from hive.extensions.hub import (
    LocalExtensionMarketplaceService,
    _load_manifest_from_path,
)
from hive.extensions.models import BundleManifest, ExtensionManifestModel, SkillPackManifest
from hive.skills.registry import SkillRegistry

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


class ExtensionActivationError(RuntimeError):
    """Raised when extension-managed runtime activation cannot be completed."""


class _ExtensionAssignmentRow(Protocol):
    project_id: str
    extension_id: str
    version: str
    assignment_type: str
    agent_id: str
    enabled: bool


class _AgentRow(Protocol):
    id: str
    role: str
    group_id: str | None


@dataclass(frozen=True)
class ResolvedExtensionSkill:
    """One skill name reached by resolving an extension manifest recursively."""

    skill_name: str
    resolution_path: tuple[str, ...]


@dataclass(frozen=True)
class DerivedSkillOrigin:
    """One active extension assignment contributing a managed skill."""

    extension_id: str
    extension_version: str
    assignment_type: Literal["project", "agent"]
    resolved_path: tuple[str, ...]


@dataclass(frozen=True)
class TargetSkillSyncResult:
    """One keeper or scout config sync outcome."""

    target_kind: Literal["keeper", "scout"]
    target_id: str
    added_skills: tuple[str, ...]
    updated_skills: tuple[str, ...]
    removed_skills: tuple[str, ...]
    skipped_manual_skills: tuple[str, ...]
    active_managed_skills: tuple[str, ...]


@dataclass(frozen=True)
class ExtensionActivationSyncResult:
    """Project-scoped summary of extension-managed skill materialization."""

    project_id: str
    keeper: TargetSkillSyncResult
    scouts: tuple[TargetSkillSyncResult, ...]


def build_catalog_manifest_index(
    service: LocalExtensionMarketplaceService,
) -> dict[str, ExtensionManifestModel]:
    """Load a deterministic extension-id -> manifest index from the local catalog."""
    manifests: dict[str, ExtensionManifestModel] = {}
    for entry in service.list_catalog_entries():
        if entry.extension_id in manifests or entry.install_ref is None:
            continue
        manifest_path = Path(entry.install_ref)
        if not manifest_path.exists():
            raise ExtensionActivationError(
                f"Catalog manifest for extension {entry.extension_id!r} is missing at {manifest_path}."
            )
        manifests[entry.extension_id] = _load_manifest_from_path(manifest_path)
    return manifests


def resolve_extension_skill_names(
    extension_id: str,
    manifest_index: dict[str, ExtensionManifestModel],
) -> tuple[ResolvedExtensionSkill, ...]:
    """Resolve one skill_pack or bundle into stable skill names."""
    return _resolve_extension_skill_names(
        extension_id=extension_id,
        manifest_index=manifest_index,
        traversal_path=(),
        active_stack=(),
    )


async def sync_extension_managed_skills_for_project(
    *,
    session: AsyncSession,
    workspace: Path,
    service: LocalExtensionMarketplaceService,
    project_id: str,
) -> ExtensionActivationSyncResult:
    """Recompute and materialize extension-managed skills for one project."""
    manifest_index = build_catalog_manifest_index(service)
    installed_lookup = {
        record.extension_id: record
        for record in service.list_installed_extensions()
        if record.install_state == InstallState.INSTALLED
    }
    assignment_rows = await _list_project_extension_assignments(session=session, project_id=project_id)
    desired_keeper = _build_desired_skill_origins(
        assignments=assignment_rows,
        installed_lookup=installed_lookup,
        manifest_index=manifest_index,
        target_kind="keeper",
        target_id=project_id,
    )
    active_keeper_extensions = _build_active_extension_ids(
        assignments=assignment_rows,
        installed_lookup=installed_lookup,
        target_kind="keeper",
        target_id=project_id,
    )
    keeper_result = _sync_keeper_config(
        workspace=workspace,
        project_id=project_id,
        desired_skill_origins=desired_keeper,
        active_extension_ids=active_keeper_extensions,
    )

    scout_results: list[TargetSkillSyncResult] = []
    scout_agents = await _list_project_scout_agents(session=session, project_id=project_id)
    for scout in scout_agents:
        scout_row = _as_agent_row(scout)
        if scout_row.role != "scout":
            continue
        if not isinstance(scout_row.id, str) or not scout_row.id:
            continue
        group_id = scout_row.group_id
        if not isinstance(group_id, str) or not group_id:
            continue
        desired_scout = _build_desired_skill_origins(
            assignments=assignment_rows,
            installed_lookup=installed_lookup,
            manifest_index=manifest_index,
            target_kind="scout",
            target_id=scout_row.id,
        )
        active_scout_extensions = _build_active_extension_ids(
            assignments=assignment_rows,
            installed_lookup=installed_lookup,
            target_kind="scout",
            target_id=scout_row.id,
        )
        scout_results.append(
            _sync_scout_config(
                workspace=workspace,
                project_id=project_id,
                agent_id=scout_row.id,
                group_id=group_id,
                desired_skill_origins=desired_scout,
                active_extension_ids=active_scout_extensions,
            )
        )

    return ExtensionActivationSyncResult(
        project_id=project_id,
        keeper=keeper_result,
        scouts=tuple(scout_results),
    )


async def _list_project_extension_assignments(
    *,
    session: AsyncSession,
    project_id: str,
) -> tuple[ExtensionAssignment, ...]:
    result = await session.execute(
        select(ExtensionAssignment).where(
            ExtensionAssignment.project_id == project_id,
            ExtensionAssignment.enabled.is_(True),
        )
    )
    return tuple(result.scalars().all())


async def _list_project_scout_agents(
    *,
    session: AsyncSession,
    project_id: str,
) -> tuple[Agent, ...]:
    result = await session.execute(
        select(Agent).where(
            Agent.project_id == project_id,
            Agent.role == "scout",
            Agent.deleted_at.is_(None),
        )
    )
    return tuple(result.scalars().all())


def _build_desired_skill_origins(
    *,
    assignments: tuple[ExtensionAssignment, ...],
    installed_lookup: dict[str, InstalledExtensionRecord],
    manifest_index: dict[str, ExtensionManifestModel],
    target_kind: Literal["keeper", "scout"],
    target_id: str,
) -> dict[str, tuple[DerivedSkillOrigin, ...]]:
    desired: dict[str, list[DerivedSkillOrigin]] = {}
    expected_assignment_type: Literal["project", "agent"] = "project" if target_kind == "keeper" else "agent"

    for assignment in assignments:
        row = _as_extension_assignment_row(assignment)
        if row.assignment_type != expected_assignment_type:
            continue
        if target_kind == "scout" and row.agent_id != target_id:
            continue

        installed_record = installed_lookup.get(row.extension_id)
        if installed_record is None or not installed_record.enabled or installed_record.version != row.version:
            continue

        for resolved in resolve_extension_skill_names(row.extension_id, manifest_index):
            desired.setdefault(resolved.skill_name, []).append(
                DerivedSkillOrigin(
                    extension_id=row.extension_id,
                    extension_version=row.version,
                    assignment_type=expected_assignment_type,
                    resolved_path=resolved.resolution_path,
                )
            )

    return {
        skill_name: tuple(sorted(origins, key=lambda item: (item.extension_id, item.extension_version)))
        for skill_name, origins in desired.items()
    }


def _build_active_extension_ids(
    *,
    assignments: tuple[ExtensionAssignment, ...],
    installed_lookup: dict[str, InstalledExtensionRecord],
    target_kind: Literal["keeper", "scout"],
    target_id: str,
) -> tuple[str, ...]:
    active_extension_ids: set[str] = set()
    expected_assignment_type: Literal["project", "agent"] = "project" if target_kind == "keeper" else "agent"

    for assignment in assignments:
        row = _as_extension_assignment_row(assignment)
        if row.assignment_type != expected_assignment_type:
            continue
        if target_kind == "scout" and row.agent_id != target_id:
            continue

        installed_record = installed_lookup.get(row.extension_id)
        if installed_record is None or not installed_record.enabled or installed_record.version != row.version:
            continue
        active_extension_ids.add(row.extension_id)

    return tuple(sorted(active_extension_ids))


def _resolve_extension_skill_names(
    *,
    extension_id: str,
    manifest_index: dict[str, ExtensionManifestModel],
    traversal_path: tuple[str, ...],
    active_stack: tuple[str, ...],
) -> tuple[ResolvedExtensionSkill, ...]:
    if extension_id in active_stack:
        cycle = " -> ".join((*active_stack, extension_id))
        raise ExtensionActivationError(f"Found an extension include cycle while resolving skills: {cycle}")

    manifest = manifest_index.get(extension_id)
    if manifest is None:
        raise ExtensionActivationError(
            f"Extension {extension_id!r} was referenced during activation, but no manifest was loaded for it."
        )

    current_path = (*traversal_path, extension_id)
    if isinstance(manifest, SkillPackManifest):
        return tuple(
            ResolvedExtensionSkill(skill_name=skill_name, resolution_path=current_path)
            for skill_name in manifest.skill_names
        )
    if isinstance(manifest, BundleManifest):
        resolved: list[ResolvedExtensionSkill] = []
        for child_extension_id in manifest.included_extensions:
            resolved.extend(
                _resolve_extension_skill_names(
                    extension_id=child_extension_id,
                    manifest_index=manifest_index,
                    traversal_path=current_path,
                    active_stack=(*active_stack, extension_id),
                )
            )
        return tuple(resolved)
    return ()


def _sync_keeper_config(
    *,
    workspace: Path,
    project_id: str,
    desired_skill_origins: dict[str, tuple[DerivedSkillOrigin, ...]],
    active_extension_ids: tuple[str, ...],
) -> TargetSkillSyncResult:
    config_path = workspace / project_id / "config.yaml"
    config = _read_yaml_required(config_path)
    keeper_config = config.setdefault("keeper", {})
    entries = keeper_config.get("installed_skills", [])
    synced_entries, result = _sync_installed_skill_entries(
        raw_entries=entries,
        desired_skill_origins=desired_skill_origins,
        agent_role="keeper",
        managed_assignment_type="project",
        target_id=project_id,
    )
    keeper_config["installed_skills"] = synced_entries
    keeper_config["enabled_extensions"] = list(active_extension_ids)
    config["keeper"] = keeper_config
    _write_yaml(config_path, config)
    return result


def _sync_scout_config(
    *,
    workspace: Path,
    project_id: str,
    agent_id: str,
    group_id: str,
    desired_skill_origins: dict[str, tuple[DerivedSkillOrigin, ...]],
    active_extension_ids: tuple[str, ...],
) -> TargetSkillSyncResult:
    config_path = workspace / project_id / "groups" / group_id / "config.yaml"
    config = _read_yaml_required(config_path)
    entries = config.get("installed_skills", [])
    synced_entries, result = _sync_installed_skill_entries(
        raw_entries=entries,
        desired_skill_origins=desired_skill_origins,
        agent_role="scout",
        managed_assignment_type="agent",
        target_id=agent_id,
    )
    config["installed_skills"] = synced_entries
    config["enabled_extensions"] = list(active_extension_ids)
    _write_yaml(config_path, config)
    return result


def _sync_installed_skill_entries(
    *,
    raw_entries: object,
    desired_skill_origins: dict[str, tuple[DerivedSkillOrigin, ...]],
    agent_role: Literal["keeper", "scout"],
    managed_assignment_type: Literal["project", "agent"],
    target_id: str,
) -> tuple[list[object], TargetSkillSyncResult]:
    existing_entries = list(raw_entries) if isinstance(raw_entries, list) else []
    manual_entries: list[object] = []
    adoptable_entries_by_name: dict[str, object] = {}
    managed_entries_by_name: dict[str, dict[str, object]] = {}
    manual_skill_names: set[str] = set()

    for entry in existing_entries:
        skill_name = _entry_skill_name(entry)
        if skill_name is None:
            manual_entries.append(entry)
            continue
        if _is_extension_managed_entry(entry):
            managed_entries_by_name[skill_name] = dict(entry)
            continue
        if _is_adoptable_extension_skill_entry(entry):
            adoptable_entries_by_name[skill_name] = entry
            continue
        manual_entries.append(entry)
        manual_skill_names.add(skill_name)

    desired_entries_by_name: dict[str, dict[str, object]] = {}
    skipped_manual: list[str] = []
    for skill_name, origins in desired_skill_origins.items():
        if skill_name in manual_skill_names:
            skipped_manual.append(skill_name)
            continue
        desired_entry = _build_managed_skill_entry(
            skill_name=skill_name,
            origins=origins,
            agent_role=agent_role,
            managed_assignment_type=managed_assignment_type,
            target_id=target_id,
        )
        existing_adoptable_entry = adoptable_entries_by_name.get(skill_name)
        if existing_adoptable_entry is not None:
            desired_entry = _merge_skill_entry_metadata(existing_adoptable_entry, desired_entry)
        desired_entries_by_name[skill_name] = desired_entry

    added: list[str] = []
    updated: list[str] = []
    removed: list[str] = []
    active_managed = sorted(desired_entries_by_name)

    next_entries = list(manual_entries)
    for skill_name in sorted(adoptable_entries_by_name):
        if skill_name not in desired_entries_by_name:
            next_entries.append(adoptable_entries_by_name[skill_name])

    for skill_name in sorted(desired_entries_by_name):
        desired_entry = desired_entries_by_name[skill_name]
        existing_entry = managed_entries_by_name.get(skill_name)
        if existing_entry is not None:
            desired_entry = _merge_skill_entry_metadata(existing_entry, desired_entry)
        if existing_entry is None:
            added.append(skill_name)
        elif existing_entry != desired_entry:
            updated.append(skill_name)
        next_entries.append(desired_entry)

    for skill_name in managed_entries_by_name:
        if skill_name not in desired_entries_by_name:
            removed.append(skill_name)

    return next_entries, TargetSkillSyncResult(
        target_kind=agent_role,
        target_id=target_id,
        added_skills=tuple(sorted(added)),
        updated_skills=tuple(sorted(updated)),
        removed_skills=tuple(sorted(removed)),
        skipped_manual_skills=tuple(sorted(skipped_manual)),
        active_managed_skills=tuple(active_managed),
    )


def _build_managed_skill_entry(
    *,
    skill_name: str,
    origins: tuple[DerivedSkillOrigin, ...],
    agent_role: Literal["keeper", "scout"],
    managed_assignment_type: Literal["project", "agent"],
    target_id: str,
) -> dict[str, object]:
    skill_registry = SkillRegistry()
    try:
        meta = skill_registry.get_for_agent_role(
            skill_name,
            version="latest",
            provenance="builtin",
            agent_role=agent_role,
        )
    except Exception as exc:  # pragma: no cover - exercised through higher-level failure paths
        raise ExtensionActivationError(
            f"Built-in skill {skill_name!r} could not be resolved for {agent_role}: {exc}"
        ) from exc

    managed_by_extensions = sorted(origin.extension_id for origin in origins)
    managed_extension_versions = {origin.extension_id: origin.extension_version for origin in origins}
    managed_resolution_paths = {origin.extension_id: list(origin.resolved_path) for origin in origins}

    entry: dict[str, object] = {
        "name": skill_name,
        "version": meta.version,
        "source": "builtin",
        "managed_assignment_source": "extension",
        "managed_assignment_type": managed_assignment_type,
        "managed_target_id": target_id,
        "managed_by_extensions": managed_by_extensions,
        "managed_extension_versions": managed_extension_versions,
        "managed_resolution_paths": managed_resolution_paths,
    }
    return entry


def _entry_skill_name(entry: object) -> str | None:
    if isinstance(entry, dict):
        name = entry.get("name")
        return name if isinstance(name, str) and name else None
    if isinstance(entry, str) and entry:
        return entry
    return None


def _is_extension_managed_entry(entry: object) -> bool:
    return isinstance(entry, dict) and entry.get("managed_assignment_source") == "extension"


def _is_adoptable_extension_skill_entry(entry: object) -> bool:
    """Return true for catalog-installed entries that extension sync may take over."""
    if isinstance(entry, str):
        return bool(entry)
    if not isinstance(entry, dict):
        return False
    source = entry.get("source") or entry.get("provenance") or "builtin"
    install_mode = entry.get("install_mode") or "catalog"
    return source == "builtin" and install_mode == "catalog"


def _merge_skill_entry_metadata(
    existing_entry: object,
    desired_entry: dict[str, object],
) -> dict[str, object]:
    if not isinstance(existing_entry, dict):
        return dict(desired_entry)
    merged = dict(existing_entry)
    merged.update(desired_entry)
    return merged


def _read_yaml_required(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ExtensionActivationError(f"Expected config file was not found: {path}")
    with path.open(encoding="utf-8") as handle:
        return cast(dict[str, Any], yaml.safe_load(handle) or {})


def _write_yaml(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _as_extension_assignment_row(row: ExtensionAssignment) -> _ExtensionAssignmentRow:
    return cast(_ExtensionAssignmentRow, row)


def _as_agent_row(row: Agent) -> _AgentRow:
    return cast(_AgentRow, row)
