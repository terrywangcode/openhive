"""Governed change review and application helpers."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import structlog
import yaml

from hive.agent.scope import AgentScope
from hive.db.scoped import ScopedDB
from hive.governance.operational_actions import OperationalActionSchemaError, validate_operational_action_metadata
from hive.governance.operational_execution import (
    BusinessActionExecutionRequest,
    LocalRecordConnector,
    OperationalActionExecutionService,
    OperationalExecutionError,
)
from hive.governance.operational_store import OperationalActionStore
from hive.runtime_workspace import default_projects_root
from hive.skills.evolution import (
    ProjectInstalledSkillEditConflictError,
    ProjectInstalledSkillEvolutionService,
    ProjectInstalledSkillNotFoundError,
    ProjectSkillEvolutionService,
)

logger = structlog.get_logger("hive.governance.change_control")

_CONFIG_PATH = "config.yaml"


class ChangeApplicationError(Exception):
    """Raised when a governed proposal cannot be applied safely."""


@dataclass(frozen=True)
class ChangeApplicationResult:
    """Outcome of applying one governed change proposal."""

    status: Literal["applied", "failed"]
    affected_paths: tuple[str, ...]
    commit_hash: str | None = None
    details: dict[str, Any] | None = None
    error_detail: str | None = None


@dataclass(frozen=True)
class ChangeReviewResult:
    """Outcome of reviewing one proposal row."""

    change_id: int
    status: Literal["rejected", "applied", "failed", "noop"]
    message: str
    commit_hash: str | None = None
    affected_paths: tuple[str, ...] = ()


class ChangeApplicationEngine:
    """Apply persisted change proposals inside one project workspace."""

    def __init__(self, *, project_id: str, workspace: Path | None = None) -> None:
        self.project_id = project_id
        self._workspace = workspace or default_projects_root()

    def apply(
        self,
        *,
        change_id: int,
        change_type: str,
        description: str,
        proposal_metadata: dict[str, Any] | None,
    ) -> ChangeApplicationResult:
        metadata = proposal_metadata if isinstance(proposal_metadata, dict) else {}
        instruction = self._resolve_instruction(change_type=change_type, metadata=metadata)
        if change_type == "config_update":
            return self._apply_config_update(
                change_id=change_id,
                description=description,
                instruction=instruction,
            )
        if change_type == "prompt_update":
            return self._apply_prompt_update(
                change_id=change_id,
                description=description,
                instruction=instruction,
                result_change_type="prompt_update",
            )
        if change_type == "memory_promotion":
            return self._apply_prompt_update(
                change_id=change_id,
                description=description,
                instruction=instruction,
                result_change_type="memory_promotion",
            )
        if change_type == "skill_update":
            return self._apply_skill_update(
                change_id=change_id,
                description=description,
                instruction=instruction,
            )
        if change_type == "business_action":
            return self._apply_business_action(
                change_id=change_id,
                description=description,
                metadata=metadata,
            )
        raise ChangeApplicationError(f"Unsupported proposal change_type {change_type!r}. Manual follow-up is required.")

    def _resolve_instruction(
        self,
        *,
        change_type: str,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        application = metadata.get("application")
        if not isinstance(application, dict):
            raise ChangeApplicationError(
                f"Proposal metadata for {change_type!r} is missing application instructions."
            )

        instruction = dict(application)
        instruction_type = instruction.get("type")
        if instruction_type != change_type:
            raise ChangeApplicationError(
                f"Proposal application type mismatch: expected {change_type!r}, got {instruction_type!r}."
            )
        return instruction

    def _apply_config_update(
        self,
        *,
        change_id: int,
        description: str,
        instruction: dict[str, Any],
    ) -> ChangeApplicationResult:
        key_path = instruction.get("key_path")
        if not isinstance(key_path, str) or not key_path:
            raise ChangeApplicationError("Config proposal is missing a valid key_path.")

        config_path = self._project_dir / _CONFIG_PATH
        if not config_path.exists():
            raise ChangeApplicationError(f"{_CONFIG_PATH} not found for project {self.project_id}.")

        config = _read_yaml(config_path)
        old_value = _get_nested_value(config, key_path)
        if "delta" in instruction:
            if not isinstance(old_value, (int, float)):
                raise ChangeApplicationError(
                    f"Cannot apply numeric delta to config path {key_path!r}: current value is {old_value!r}."
                )
            new_value = float(old_value) + float(instruction["delta"])
            minimum = instruction.get("minimum")
            maximum = instruction.get("maximum")
            if isinstance(minimum, (int, float)):
                new_value = max(float(minimum), new_value)
            if isinstance(maximum, (int, float)):
                new_value = min(float(maximum), new_value)
            new_value = round(new_value, 6)
        elif "value" in instruction:
            new_value = instruction["value"]
        else:
            raise ChangeApplicationError(f"Config proposal for {key_path!r} must provide either `value` or `delta`.")

        _set_nested_value(config, key_path, new_value)
        _write_yaml(config_path, config)
        commit_hash = _git_commit_paths(
            self._project_dir,
            f"governance: apply change #{change_id} ({description})",
            (config_path,),
        )
        return ChangeApplicationResult(
            status="applied",
            affected_paths=(_CONFIG_PATH,),
            commit_hash=commit_hash,
            details={
                "change_type": "config_update",
                "key_path": key_path,
                "old_value": old_value,
                "new_value": new_value,
            },
        )

    def _apply_prompt_update(
        self,
        *,
        change_id: int,
        description: str,
        instruction: dict[str, Any],
        result_change_type: str,
    ) -> ChangeApplicationResult:
        relative_path = instruction.get("path")
        content = instruction.get("content")
        if not isinstance(relative_path, str) or not relative_path:
            raise ChangeApplicationError("Prompt proposal is missing a valid path.")
        if not isinstance(content, str):
            raise ChangeApplicationError("Prompt proposal is missing text content.")

        prompt_path = self._project_dir / relative_path
        mode = instruction.get("mode", "replace")
        existing = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else ""
        if mode == "append":
            separator = "" if not existing or existing.endswith("\n") else "\n"
            updated = f"{existing}{separator}{content}"
        elif mode == "prepend":
            separator = "" if not existing or content.endswith("\n") else "\n"
            updated = f"{content}{separator}{existing}"
        elif mode == "replace":
            updated = content
        else:
            raise ChangeApplicationError(f"Unsupported prompt update mode {mode!r}.")

        prompt_path.parent.mkdir(parents=True, exist_ok=True)
        prompt_path.write_text(updated, encoding="utf-8")
        commit_hash = _git_commit_paths(
            self._project_dir,
            f"governance: apply change #{change_id} ({description})",
            (prompt_path,),
        )
        return ChangeApplicationResult(
            status="applied",
            affected_paths=(relative_path,),
            commit_hash=commit_hash,
            details={
                "change_type": result_change_type,
                "path": relative_path,
                "mode": mode,
            },
        )

    def _apply_skill_update(
        self,
        *,
        change_id: int,
        description: str,
        instruction: dict[str, Any],
    ) -> ChangeApplicationResult:
        action = instruction.get("action", "upgrade")
        if action == "promote_draft":
            skill_name = instruction.get("skill_name")
            if not isinstance(skill_name, str) or not skill_name:
                raise ChangeApplicationError("Skill promotion proposal is missing a skill_name.")
            promotion = ProjectSkillEvolutionService(self._project_dir).promote_draft(skill_name)
            promoted_path = self._project_dir / promotion.promoted_path
            commit_hash = _git_commit_paths(
                self._project_dir,
                f"governance: apply change #{change_id} ({description})",
                (promoted_path,),
            )
            return ChangeApplicationResult(
                status="applied",
                affected_paths=(promotion.promoted_path,),
                commit_hash=commit_hash,
                details={
                    "change_type": "skill_update",
                    "action": action,
                    "skill_name": skill_name,
                },
            )
        if action == "edit_local_copy":
            target_agent_id = instruction.get("target_agent_id")
            skill_name = instruction.get("skill_name")
            skill_markdown = instruction.get("skill_markdown")
            script_content = instruction.get("script_content")
            expected_local_path = instruction.get("local_path")
            if not isinstance(target_agent_id, str) or not target_agent_id:
                raise ChangeApplicationError("Installed skill edit proposal is missing a target_agent_id.")
            if not isinstance(skill_name, str) or not skill_name:
                raise ChangeApplicationError("Installed skill edit proposal is missing a skill_name.")
            if not isinstance(skill_markdown, str):
                raise ChangeApplicationError("Installed skill edit proposal is missing skill_markdown content.")
            if not isinstance(script_content, str):
                raise ChangeApplicationError("Installed skill edit proposal is missing script_content.")
            try:
                updated = ProjectInstalledSkillEvolutionService(self._project_dir).apply_installed_edit(
                    target_agent_id=target_agent_id,
                    skill_name=skill_name,
                    skill_markdown=skill_markdown,
                    script_content=script_content,
                )
            except (
                ProjectInstalledSkillEditConflictError,
                ProjectInstalledSkillNotFoundError,
                ValueError,
                FileNotFoundError,
            ) as exc:
                raise ChangeApplicationError(str(exc)) from exc

            if (
                isinstance(expected_local_path, str)
                and expected_local_path
                and expected_local_path != updated.target.local_path
            ):
                raise ChangeApplicationError(
                    f"Installed skill edit proposal expected local path {expected_local_path!r}, "
                    f"but the current assignment resolves to {updated.target.local_path!r}."
                )

            skill_dir = self._project_dir / updated.target.local_path
            skill_md_path = skill_dir / "SKILL.md"
            script_path = skill_dir / "scripts" / "run.py"
            relative_paths = (
                skill_md_path.relative_to(self._project_dir).as_posix(),
                script_path.relative_to(self._project_dir).as_posix(),
            )
            commit_hash = _git_commit_paths(
                self._project_dir,
                f"governance: apply change #{change_id} ({description})",
                (skill_md_path, script_path),
            )
            return ChangeApplicationResult(
                status="applied",
                affected_paths=relative_paths,
                commit_hash=commit_hash,
                details={
                    "change_type": "skill_update",
                    "action": action,
                    "target_agent_id": updated.target.target_agent_id,
                    "target_agent_role": updated.target.target_agent_role,
                    "group_id": updated.target.group_id,
                    "skill_name": updated.target.skill_name,
                    "template_name": updated.target.template_name,
                    "local_path": updated.target.local_path,
                    "local_state": updated.target.local_state,
                    "risk_level": updated.risk_level,
                    "version": updated.metadata.version,
                },
            )

        group_id = instruction.get("group_id")
        skill_name = instruction.get("skill_name")
        if not isinstance(group_id, str) or not group_id:
            raise ChangeApplicationError("Skill proposal is missing a target group_id.")
        if not isinstance(skill_name, str) or not skill_name:
            raise ChangeApplicationError("Skill proposal is missing a skill_name.")

        group_config_path = self._project_dir / "groups" / group_id / "config.yaml"
        if not group_config_path.exists():
            raise ChangeApplicationError(f"Group config not found for {group_id!r}.")

        config = _read_yaml(group_config_path)
        installed_skills = list(config.get("installed_skills", []))
        entry_index = _find_skill_index(installed_skills, skill_name)
        version = instruction.get("version")

        if action == "install":
            if entry_index is not None:
                raise ChangeApplicationError(f"Skill {skill_name!r} is already installed in group {group_id!r}.")
            skill_entry: dict[str, Any] = {"name": skill_name}
            if isinstance(version, str) and version:
                skill_entry["version"] = version
            source = instruction.get("source")
            if isinstance(source, str) and source in {"builtin", "project-local"}:
                skill_entry["source"] = source
            config_overrides = instruction.get("config_overrides")
            if isinstance(config_overrides, dict) and config_overrides:
                skill_entry["config"] = config_overrides
            installed_skills.append(skill_entry)
        elif action == "upgrade":
            if entry_index is None:
                raise ChangeApplicationError(f"Skill {skill_name!r} is not installed in group {group_id!r}.")
            current_entry = installed_skills[entry_index]
            if isinstance(current_entry, dict):
                updated_entry: dict[str, Any] = dict(current_entry)
            else:
                updated_entry = {"name": skill_name}
            if isinstance(version, str) and version:
                updated_entry["version"] = version
            else:
                raise ChangeApplicationError("Skill upgrade proposal is missing a version.")
            source = instruction.get("source")
            if isinstance(source, str) and source in {"builtin", "project-local"}:
                updated_entry["source"] = source
            config_overrides = instruction.get("config_overrides")
            if isinstance(config_overrides, dict):
                updated_entry["config"] = config_overrides
            installed_skills[entry_index] = updated_entry
        else:
            raise ChangeApplicationError(f"Unsupported skill update action {action!r}.")

        config["installed_skills"] = installed_skills
        _write_yaml(group_config_path, config)
        relative_path = group_config_path.relative_to(self._project_dir).as_posix()
        commit_hash = _git_commit_paths(
            self._project_dir,
            f"governance: apply change #{change_id} ({description})",
            (group_config_path,),
        )
        return ChangeApplicationResult(
            status="applied",
            affected_paths=(relative_path,),
            commit_hash=commit_hash,
            details={
                "change_type": "skill_update",
                "action": action,
                "group_id": group_id,
                "skill_name": skill_name,
                "version": version,
            },
        )

    def _apply_business_action(
        self,
        *,
        change_id: int,
        description: str,
        metadata: dict[str, Any],
    ) -> ChangeApplicationResult:
        try:
            operational_action = validate_operational_action_metadata(metadata)
        except OperationalActionSchemaError as exc:
            raise ChangeApplicationError(f"Invalid business action metadata: {exc}") from exc
        connector = LocalRecordConnector(project_id=self.project_id, workspace=self._workspace)
        try:
            request = BusinessActionExecutionRequest(
                project_id=self.project_id,
                proposal_id=str(change_id),
                change_id=str(change_id),
                connector_id=connector.connector_id,
                action_type=operational_action.proposed_action.type,
                target=operational_action.proposed_action.target.model_dump(mode="json"),
                payload=operational_action.proposed_action.payload,
                idempotency_key=f"engine:{self.project_id}:{change_id}",
                approved_by=str(metadata.get("review", {}).get("approved_by", "unknown"))
                if isinstance(metadata.get("review"), dict)
                else "unknown",
                approved_at=datetime.now(UTC),
                metadata=metadata,
                description=description,
            )
            execution_result = connector.execute(request)
        except OperationalExecutionError as exc:
            raise ChangeApplicationError(str(exc)) from exc
        if execution_result.status != "succeeded":
            raise ChangeApplicationError(
                execution_result.error_detail or execution_result.summary
            )
        return ChangeApplicationResult(
            status="applied",
            affected_paths=tuple(execution_result.affected_paths),
            commit_hash=execution_result.commit_hash,
            details={
                "change_type": "business_action",
                "connector_id": connector.connector_id,
                "action": operational_action.application.action,
                "path": operational_action.application.path,
                "mode": operational_action.application.mode,
            },
        )

    def _resolve_project_relative_path(self, relative_path: str) -> tuple[Path, str]:
        candidate = Path(relative_path)
        clean_parts = [part for part in candidate.parts if part not in {"", "."}]
        if candidate.is_absolute() or not clean_parts or ".." in clean_parts:
            raise ChangeApplicationError("Business action application path must stay inside the project workspace.")
        normalized = Path(*clean_parts)
        resolved_project = self._project_dir.resolve()
        resolved_target = (self._project_dir / normalized).resolve()
        if resolved_target != resolved_project and resolved_project not in resolved_target.parents:
            raise ChangeApplicationError("Business action application path escapes the project workspace.")
        return resolved_target, normalized.as_posix()

    @property
    def _project_dir(self) -> Path:
        return self._workspace / self.project_id


class GovernedChangeService:
    """Coordinate review-state transitions and real proposal application."""

    def __init__(
        self,
        *,
        project_id: str,
        session_factory=None,
        workspace: Path | None = None,
        scope: AgentScope | None = None,
    ) -> None:
        self.scope = scope or AgentScope(project_id=project_id, agent_id=f"governance:{project_id}")
        self.db = ScopedDB(self.scope, session_factory)
        self._operational_store = OperationalActionStore(self.db)
        self._workspace = workspace or default_projects_root()
        self._engine = ChangeApplicationEngine(project_id=project_id, workspace=self._workspace)

    async def review_change(
        self,
        *,
        change_id: int,
        approved: bool,
        approved_by: str,
        comment: str | None = None,
    ) -> ChangeReviewResult:
        row = await self.db.get_by_id("agent_changes", change_id)
        if row is None:
            return ChangeReviewResult(
                change_id=change_id,
                status="noop",
                message=f"Change #{change_id} was not found.",
            )

        existing_status = str(row.get("status") or "pending")
        if approved:
            if existing_status not in {"pending", "failed"}:
                return ChangeReviewResult(
                    change_id=change_id,
                    status="noop",
                    message=f"Change #{change_id} is already {existing_status}.",
                )
            return await self._apply_change(
                row=row,
                change_id=change_id,
                approved_by=approved_by,
                comment=comment,
            )

        if existing_status == "rejected":
            return ChangeReviewResult(
                change_id=change_id,
                status="noop",
                message=f"Change #{change_id} is already rejected.",
            )

        metadata = _merge_review_metadata(
            row.get("proposal_metadata"),
            approved=False,
            approved_by=approved_by,
            comment=comment,
        )
        if str(row.get("change_type") or "") == "business_action":
            try:
                await self._operational_store.materialize_from_change(
                    change_id=change_id,
                    metadata=metadata,
                    status="pending",
                )
            except OperationalActionSchemaError:
                pass
        await self.db.update_one(
            "agent_changes",
            change_id,
            status="rejected",
            approved_by=approved_by,
            proposal_metadata=metadata,
        )
        if str(row.get("change_type") or "") == "business_action":
            await self._operational_store.update_proposals_for_change(
                change_id=change_id,
                status="rejected",
                actor_id=approved_by,
                message=f"Governed change #{change_id} rejected.",
                metadata={"comment": comment} if comment else {},
            )
        return ChangeReviewResult(
            change_id=change_id,
            status="rejected",
            message=f"Change #{change_id} rejected." + (f" PM comment: {comment}" if comment else ""),
        )

    async def _apply_change(
        self,
        *,
        row: dict[str, Any],
        change_id: int,
        approved_by: str,
        comment: str | None,
    ) -> ChangeReviewResult:
        metadata = _merge_review_metadata(
            row.get("proposal_metadata"),
            approved=True,
            approved_by=approved_by,
            comment=comment,
        )
        await self.db.update_one(
            "agent_changes",
            change_id,
            status="approved",
            approved_by=approved_by,
            proposal_metadata=metadata,
        )

        description = str(row.get("description") or f"change #{change_id}")
        change_type = str(row.get("change_type") or "")
        try:
            if change_type == "business_action":
                execution_result = await OperationalActionExecutionService(
                    project_id=self.scope.project_id,
                    workspace=self._workspace,
                    store=self._operational_store,
                ).execute_approved_change(
                    change_id=change_id,
                    description=description,
                    metadata=metadata,
                    approved_by=approved_by,
                )
                result = ChangeApplicationResult(
                    status=execution_result.status,
                    affected_paths=execution_result.affected_paths,
                    commit_hash=execution_result.commit_hash,
                    details=execution_result.details,
                    error_detail=execution_result.error_detail,
                )
            else:
                result = self._engine.apply(
                    change_id=change_id,
                    change_type=change_type,
                    description=description,
                    proposal_metadata=metadata,
                )
        except Exception as exc:
            failed_metadata = _merge_application_metadata(
                metadata,
                status="failed",
                error_detail=str(exc),
                applied_at=None,
                affected_paths=[],
                commit_hash=None,
            )
            await self.db.update_one(
                "agent_changes",
                change_id,
                status="failed",
                approved_by=approved_by,
                proposal_metadata=failed_metadata,
            )
            if change_type == "business_action" and not isinstance(exc, OperationalExecutionError):
                await self._operational_store.update_proposals_for_change(
                    change_id=change_id,
                    status="failed",
                    actor_id=approved_by,
                    message=f"Governed change #{change_id} application failed.",
                    metadata={"error_detail": str(exc)},
                )
            logger.warning(
                "governance.change_application_failed",
                project_id=self.scope.project_id,
                change_id=change_id,
                error=str(exc),
            )
            return ChangeReviewResult(
                change_id=change_id,
                status="failed",
                message=f"Change #{change_id} approval recorded, but application failed: {exc}",
            )

        applied_metadata = _merge_application_metadata(
            metadata,
            status="applied",
            error_detail=None,
            applied_at=datetime.now(UTC).isoformat(),
            affected_paths=list(result.affected_paths),
            commit_hash=result.commit_hash,
            details=result.details or {},
        )
        await self.db.update_one(
            "agent_changes",
            change_id,
            status="applied",
            approved_by=approved_by,
            git_commit_hash=result.commit_hash,
            proposal_metadata=applied_metadata,
        )
        if change_type == "business_action" and result.details and not result.details.get("execution_id"):
            await self._operational_store.update_proposals_for_change(
                change_id=change_id,
                status="applied",
                actor_id=approved_by,
                message=f"Governed change #{change_id} approved and applied.",
                metadata={
                    "affected_paths": list(result.affected_paths),
                    "commit_hash": result.commit_hash,
                },
            )
        message = f"Change #{change_id} approved and applied."
        if result.commit_hash:
            message += f" Commit: {result.commit_hash}."
        if comment:
            message += f" PM comment: {comment}"
        return ChangeReviewResult(
            change_id=change_id,
            status="applied",
            message=message,
            commit_hash=result.commit_hash,
            affected_paths=result.affected_paths,
        )


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _write_yaml(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _get_nested_value(data: dict[str, Any], key_path: str) -> Any:
    node: Any = data
    for key in key_path.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _set_nested_value(data: dict[str, Any], key_path: str, value: Any) -> None:
    keys = key_path.split(".")
    node: dict[str, Any] = data
    for key in keys[:-1]:
        child = node.get(key)
        if not isinstance(child, dict):
            child = {}
            node[key] = child
        node = child
    node[keys[-1]] = value


def _find_skill_index(installed_skills: list[Any], skill_name: str) -> int | None:
    for index, entry in enumerate(installed_skills):
        if isinstance(entry, dict) and entry.get("name") == skill_name:
            return index
        if entry == skill_name:
            return index
    return None


def _merge_review_metadata(
    proposal_metadata: Any,
    *,
    approved: bool,
    approved_by: str,
    comment: str | None,
) -> dict[str, Any]:
    metadata = dict(proposal_metadata) if isinstance(proposal_metadata, dict) else {}
    metadata["review"] = {
        "decision": "approved" if approved else "rejected",
        "approved_by": approved_by,
        "comment": comment,
        "reviewed_at": datetime.now(UTC).isoformat(),
    }
    return metadata


def _merge_application_metadata(
    proposal_metadata: Any,
    **updates: Any,
) -> dict[str, Any]:
    metadata = dict(proposal_metadata) if isinstance(proposal_metadata, dict) else {}
    application_value = metadata.get("application")
    application = dict(application_value) if isinstance(application_value, dict) else {}
    application.update(updates)
    metadata["application"] = application
    return metadata


def _render_business_action_record(
    *,
    change_id: int,
    description: str,
    metadata: dict[str, Any],
) -> str:
    operational_action = validate_operational_action_metadata(metadata)
    review_value = metadata.get("review")
    review = review_value if isinstance(review_value, dict) else {}
    reviewed_by = str(review.get("approved_by") or "unknown")
    reviewed_at = str(review.get("reviewed_at") or datetime.now(UTC).isoformat())
    comment = review.get("comment")
    evidence_lines = [
        f"  - {excerpt.text}" + (f" ({excerpt.sender})" if excerpt.sender else "")
        for excerpt in operational_action.evidence_packet.excerpts
    ]
    refs = [
        f"  - {ref.label}: {ref.ref_type}/{ref.ref_id}"
        for ref in operational_action.evidence_packet.refs
    ]
    lines = [
        f"## Approved business action #{change_id}: {operational_action.proposed_action.title}",
        "",
        f"- Description: {description}",
        f"- Finding: {operational_action.finding.title}",
        f"- Severity: {operational_action.finding.severity}",
        f"- Subject: {operational_action.finding.subject.label}",
        f"- Confidence: {operational_action.finding.confidence:.2f}",
        f"- Proposed action: {operational_action.proposed_action.summary}",
        f"- Why it matters: {operational_action.evidence_packet.why_it_matters}",
        f"- Approved by: {reviewed_by}",
        f"- Approved at: {reviewed_at}",
    ]
    if isinstance(comment, str) and comment:
        lines.append(f"- Review comment: {comment}")
    if refs:
        lines.extend(["", "Evidence refs:", *refs])
    if evidence_lines:
        lines.extend(["", "Evidence excerpts:", *evidence_lines])
    return "\n".join(lines).rstrip() + "\n"


def _git_commit_paths(repo_dir: Path, message: str, paths: tuple[Path, ...]) -> str | None:
    relative_paths = [
        path.relative_to(repo_dir).as_posix() if path.is_absolute() else path.as_posix() for path in paths
    ]
    try:
        subprocess.run(
            ["git", "add", "--", *relative_paths],
            cwd=repo_dir,
            check=True,
            capture_output=True,
        )
        result = subprocess.run(
            ["git", "commit", "-m", message],
            cwd=repo_dir,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError:
        return None

    line = result.stdout.strip().splitlines()[0] if result.stdout.strip() else ""
    if line.startswith("[") and "]" in line:
        prefix = line.split("]", 1)[0].strip("[")
        parts = prefix.split()
        if len(parts) >= 2:
            return parts[-1]
    return None
