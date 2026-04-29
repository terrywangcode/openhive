"""Governed promotion helpers for post-run review candidates."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal, TypedDict, cast

from hive.agent.scope import AgentScope
from hive.db.scoped import ScopedDB
from hive.governance.change_control import GovernedChangeService
from hive.runtime.post_run_review import (
    DurableFactCandidatePayload,
    InstalledSkillPatchCandidatePayload,
    PostRunReviewCandidateStore,
    PostRunReviewCandidateValidationError,
)
from hive.skills.evolution import (
    ProjectInstalledSkillEditConflictError,
    ProjectInstalledSkillEvolutionService,
    ProjectInstalledSkillNotFoundError,
)


class PostRunReviewGovernanceError(RuntimeError):
    """Raised when a post-run review candidate cannot enter the governance lane."""


class _PatchReplacement(TypedDict):
    old: str
    new: str


class _PatchFile(TypedDict):
    path: str
    replacements: list[_PatchReplacement]


class _PatchDocument(TypedDict):
    files: list[_PatchFile]


@dataclass(frozen=True)
class DurableFactCandidateReviewResult:
    """Outcome of reviewing and optionally promoting one durable-fact candidate."""

    candidate_id: str
    candidate_status: Literal["applied", "rejected", "failed", "noop"]
    message: str
    change_id: int | None = None
    change_status: Literal["applied", "rejected", "failed", "noop"] | None = None
    affected_paths: tuple[str, ...] = ()
    commit_hash: str | None = None


@dataclass(frozen=True)
class InstalledSkillPatchCandidateReviewResult:
    """Outcome of reviewing one installed-skill patch candidate end to end."""

    candidate_id: str
    candidate_status: Literal["applied", "rejected", "failed", "noop"]
    message: str
    change_id: int | None = None
    change_status: Literal["applied", "rejected", "failed", "noop"] | None = None
    affected_paths: tuple[str, ...] = ()
    commit_hash: str | None = None


class DurableFactCandidateGovernanceService:
    """Bridge durable-fact candidates into the existing governed change flow."""

    def __init__(
        self,
        *,
        project_id: str,
        session_factory=None,
        workspace: Path | None = None,
        db: ScopedDB | Any | None = None,
        change_service: GovernedChangeService | None = None,
    ) -> None:
        scope = AgentScope(project_id=project_id, agent_id=f"governance:{project_id}")
        self.db = db or ScopedDB(scope, session_factory)
        self._candidate_store = PostRunReviewCandidateStore(self.db)
        self._change_service = change_service or GovernedChangeService(
            project_id=project_id,
            session_factory=session_factory,
            workspace=workspace,
            scope=scope,
        )
        self._change_service.db = self.db

    async def review_candidate(
        self,
        *,
        candidate_id: str,
        approved: bool,
        approved_by: str,
        comment: str | None = None,
    ) -> DurableFactCandidateReviewResult:
        candidate = await self._candidate_store.get_candidate(candidate_id)
        if candidate is None:
            return DurableFactCandidateReviewResult(
                candidate_id=candidate_id,
                candidate_status="noop",
                message=f"Candidate {candidate_id} was not found.",
            )

        if candidate.candidate_type != "durable_fact":
            raise PostRunReviewGovernanceError(
                f"Candidate {candidate_id} is {candidate.candidate_type!r}, not a durable_fact candidate."
            )
        if candidate.status != "pending":
            return DurableFactCandidateReviewResult(
                candidate_id=candidate_id,
                candidate_status="noop",
                message=f"Candidate {candidate_id} is already {candidate.status}.",
            )
        if not isinstance(candidate.detail_payload, DurableFactCandidatePayload):
            raise PostRunReviewGovernanceError(
                f"Candidate {candidate_id} is missing durable-fact payload details."
            )

        destination = _normalize_destination(candidate.detail_payload.suggested_destination)
        memory_entry = _build_memory_entry(
            candidate_id=candidate.candidate_id,
            summary=candidate.summary,
            rationale=candidate.rationale,
            fact_category=candidate.detail_payload.fact_category,
            evidence_refs=candidate.evidence_refs,
        )
        change_row = await self.db.insert(
            "agent_changes",
            agent_id=candidate.agent_id,
            change_type="memory_promotion",
            description=f"Promote durable fact candidate {candidate.candidate_id} into {destination}",
            diff_content=_build_diff_preview(
                candidate_id=candidate.candidate_id,
                run_id=candidate.run_id,
                trace_id=candidate.trace_id,
                destination=destination,
                preview=memory_entry,
            ),
            proposal_risk_level=candidate.detail_payload.promotion_risk,
            proposal_auto_apply=False,
            proposal_application_safe=True,
            proposal_metadata={
                "candidate_id": candidate.candidate_id,
                "candidate_type": candidate.candidate_type,
                "governance_lane": "memory_promotion",
                "target_surface": candidate.target_surface,
                "memory_promotion": {
                    "destination": destination,
                    "fact_category": candidate.detail_payload.fact_category,
                    "target_surface": candidate.target_surface,
                },
                "preview": {
                    "path": destination,
                    "content": memory_entry,
                },
                "application": {
                    "type": "memory_promotion",
                    "path": destination,
                    "mode": "append",
                    "content": memory_entry,
                },
            },
            triggered_by="system",
            status="pending",
        )
        change_id = int(change_row["id"])
        change_result = await self._change_service.review_change(
            change_id=change_id,
            approved=approved,
            approved_by=approved_by,
            comment=comment,
        )
        candidate_status = _candidate_status_from_review(change_result.status)
        if candidate_status != "noop":
            await self._candidate_store.record_review(candidate_id, status=candidate_status)
        return DurableFactCandidateReviewResult(
            candidate_id=candidate.candidate_id,
            candidate_status=candidate_status,
            message=change_result.message,
            change_id=change_id,
            change_status=change_result.status,
            affected_paths=change_result.affected_paths,
            commit_hash=change_result.commit_hash,
        )


class InstalledSkillPatchCandidateGovernanceService:
    """Translate installed local-copy patch candidates into PM-reviewable proposals."""

    def __init__(
        self,
        *,
        project_id: str,
        session_factory=None,
        workspace: Path | None = None,
        db: ScopedDB | Any | None = None,
        change_service: GovernedChangeService | None = None,
    ) -> None:
        scope = AgentScope(project_id=project_id, agent_id=f"governance:{project_id}")
        self.db = db or ScopedDB(scope, session_factory)
        self._candidate_store = PostRunReviewCandidateStore(self.db)
        self._change_service = change_service or GovernedChangeService(
            project_id=project_id,
            session_factory=session_factory,
            workspace=workspace,
            scope=scope,
        )
        self._change_service.db = self.db
        self._project_root = (workspace or Path.cwd()) / project_id

    async def review_candidate(
        self,
        *,
        candidate_id: str,
        approved: bool,
        approved_by: str,
        comment: str | None = None,
    ) -> InstalledSkillPatchCandidateReviewResult:
        candidate = await self._candidate_store.get_candidate(candidate_id)
        if candidate is None:
            return InstalledSkillPatchCandidateReviewResult(
                candidate_id=candidate_id,
                candidate_status="noop",
                message=f"Candidate {candidate_id} was not found.",
            )

        if candidate.candidate_type != "installed_skill_patch":
            raise PostRunReviewGovernanceError(
                f"Candidate {candidate_id} is {candidate.candidate_type!r}, not an installed_skill_patch candidate."
            )
        if candidate.status != "pending":
            return InstalledSkillPatchCandidateReviewResult(
                candidate_id=candidate_id,
                candidate_status="noop",
                message=f"Candidate {candidate_id} is already {candidate.status}.",
            )
        if not isinstance(candidate.detail_payload, InstalledSkillPatchCandidatePayload):
            raise PostRunReviewGovernanceError(
                f"Candidate {candidate_id} is missing installed-skill patch payload details."
            )

        try:
            skill_markdown, script_content = _apply_installed_skill_patch(candidate.detail_payload)
            evaluation = ProjectInstalledSkillEvolutionService(self._project_root).evaluate_installed_edit(
                target_agent_id=candidate.detail_payload.target_agent_id,
                skill_name=candidate.detail_payload.skill_name,
                skill_markdown=skill_markdown,
                script_content=script_content,
            )
        except (
            ProjectInstalledSkillEditConflictError,
            ProjectInstalledSkillNotFoundError,
            PostRunReviewGovernanceError,
            ValueError,
        ) as exc:
            await self._candidate_store.record_review(candidate_id, status="failed")
            return InstalledSkillPatchCandidateReviewResult(
                candidate_id=candidate_id,
                candidate_status="failed",
                message=str(exc),
            )

        metadata = {
            "project_id": candidate.project_id,
            "source_candidate_id": candidate.candidate_id,
            "target_agent_id": evaluation.target.target_agent_id,
            "target_agent_role": evaluation.target.target_agent_role,
            "group_id": evaluation.target.group_id,
            "skill_name": evaluation.target.skill_name,
            "template_name": evaluation.target.template_name,
            "version": evaluation.target.version,
            "source": evaluation.target.source,
            "local_path": evaluation.target.local_path,
            "local_state": evaluation.target.local_state,
            "patch_preview": candidate.detail_payload.patch_preview,
            "evaluation": {
                "status": evaluation.status,
                "risk_level": evaluation.risk_level,
                "ready_to_apply": evaluation.ready_to_apply,
                "evaluated_at": evaluation.evaluated_at.isoformat(),
                "findings": [
                    {
                        "dimension": finding.dimension.value,
                        "severity": finding.severity.value,
                        "file_path": finding.file_path,
                        "line": finding.line,
                        "detail": finding.detail,
                    }
                    for finding in evaluation.findings
                ],
                "metadata": {
                    "name": evaluation.metadata.name,
                    "version": evaluation.metadata.version,
                    "description": evaluation.metadata.description,
                    "skill_type": evaluation.metadata.skill_type,
                    "compatible_agent_roles": list(evaluation.metadata.compatible_agent_roles),
                },
            },
            "application": {
                "type": "skill_update",
                "target_lane": "installed_local_copy",
                "template_mutation": False,
                "action": "edit_local_copy",
                "target_agent_id": evaluation.target.target_agent_id,
                "skill_name": evaluation.target.skill_name,
                "target_agent_role": evaluation.target.target_agent_role,
                "group_id": evaluation.target.group_id,
                "local_path": evaluation.target.local_path,
                "skill_markdown": skill_markdown,
                "script_content": script_content,
            },
        }
        change_row = await self.db.insert(
            "agent_changes",
            agent_id=candidate.agent_id,
            change_type="skill_update",
            description=(
                f"Translate installed local-copy patch candidate {candidate.candidate_id} "
                f"for '{evaluation.target.skill_name}' on '{evaluation.target.target_agent_id}'."
            ),
            diff_content=_build_skill_patch_diff_preview(
                candidate_id=candidate.candidate_id,
                run_id=candidate.run_id,
                trace_id=candidate.trace_id,
                target_agent_id=evaluation.target.target_agent_id,
                skill_name=evaluation.target.skill_name,
                local_path=evaluation.target.local_path,
                patch_preview=candidate.detail_payload.patch_preview,
            ),
            triggered_by="system",
            status="pending",
            proposal_risk_level=evaluation.risk_level.lower(),
            proposal_auto_apply=False,
            proposal_application_safe=evaluation.ready_to_apply,
            proposal_metadata=metadata,
            shadow_test_result={
                "passed": evaluation.ready_to_apply,
                "report": (
                    f"Installed local-copy patch evaluation returned risk {evaluation.risk_level} "
                    f"for {evaluation.target.skill_name!r} on {evaluation.target.target_agent_id!r}."
                ),
                "confidence": 1.0 if evaluation.ready_to_apply else 0.0,
            },
        )
        change_id = int(change_row["id"])

        if approved:
            change_result = await self._change_service.review_change(
                change_id=change_id,
                approved=True,
                approved_by=approved_by,
                comment=comment,
            )
            candidate_status = _candidate_status_from_review(change_result.status)
            if candidate_status != "noop":
                await self._candidate_store.record_review(candidate_id, status=candidate_status)
            return InstalledSkillPatchCandidateReviewResult(
                candidate_id=candidate.candidate_id,
                candidate_status=candidate_status,
                message=change_result.message,
                change_id=change_id,
                change_status=change_result.status,
                affected_paths=change_result.affected_paths,
                commit_hash=change_result.commit_hash,
            )

        change_result = await self._change_service.review_change(
            change_id=change_id,
            approved=False,
            approved_by=approved_by,
            comment=comment,
        )
        await self._candidate_store.record_review(candidate_id, status="rejected")
        return InstalledSkillPatchCandidateReviewResult(
            candidate_id=candidate.candidate_id,
            candidate_status="rejected",
            message=change_result.message,
            change_id=change_id,
            change_status=change_result.status,
        )


def _normalize_destination(value: str) -> str:
    normalized = value.strip() or "MEMORY.md"
    candidate = PurePosixPath(normalized)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise PostRunReviewGovernanceError(f"Unsupported durable-memory destination {value!r}.")
    if candidate.as_posix() == ".":
        raise PostRunReviewGovernanceError("Durable-memory destination must not be empty.")
    return candidate.as_posix()


def _build_memory_entry(
    *,
    candidate_id: str,
    summary: str,
    rationale: str | None,
    fact_category: str,
    evidence_refs: tuple[Any, ...],
) -> str:
    lines = [
        f"- [post-run-review:{candidate_id}] {summary}",
        f"  - fact_category: {fact_category}",
    ]
    if rationale:
        lines.append(f"  - rationale: {rationale}")
    if evidence_refs:
        joined = ", ".join(ref.ref_id for ref in evidence_refs)
        lines.append(f"  - evidence_refs: {joined}")
    return "\n".join(lines) + "\n"


def _build_diff_preview(
    *,
    candidate_id: str,
    run_id: str | None,
    trace_id: str,
    destination: str,
    preview: str,
) -> str:
    lines = [
        f"candidate_id={candidate_id}",
        f"run_id={run_id or ''}",
        f"trace_id={trace_id}",
        f"path={destination}",
        "",
        preview.rstrip(),
    ]
    return "\n".join(lines)


def _candidate_status_from_review(value: str) -> Literal["applied", "rejected", "failed", "noop"]:
    if value == "applied":
        return "applied"
    if value == "rejected":
        return "rejected"
    if value == "failed":
        return "failed"
    if value == "noop":
        return "noop"
    raise PostRunReviewCandidateValidationError(f"Unsupported change review status {value!r}.")


def _apply_installed_skill_patch(payload: InstalledSkillPatchCandidatePayload) -> tuple[str, str]:
    local_root = Path(payload.local_path)
    skill_path = local_root / "SKILL.md"
    script_path = local_root / "scripts" / "run.py"
    if not skill_path.exists() or not script_path.exists():
        raise PostRunReviewGovernanceError(
            f"Installed local copy {payload.local_path!r} is missing SKILL.md or scripts/run.py."
        )

    patch_document = _load_patch_document(payload.patch_preview)
    file_contents = {
        "SKILL.md": skill_path.read_text(encoding="utf-8"),
        "scripts/run.py": script_path.read_text(encoding="utf-8"),
    }
    for file_patch in patch_document["files"]:
        relative_path = file_patch["path"]
        current_content = file_contents.get(relative_path)
        if current_content is None:
            raise PostRunReviewGovernanceError(f"Unsupported patch target {relative_path!r}.")
        updated_content = current_content
        for replacement in file_patch["replacements"]:
            old_text = replacement["old"]
            new_text = replacement["new"]
            occurrences = updated_content.count(old_text)
            if occurrences != 1:
                raise PostRunReviewGovernanceError(
                    f"Patch replacement for {relative_path!r} must match exactly once; found {occurrences}."
                )
            updated_content = updated_content.replace(old_text, new_text, 1)
        file_contents[relative_path] = updated_content
    return file_contents["SKILL.md"], file_contents["scripts/run.py"]


def _load_patch_document(patch_preview: str) -> _PatchDocument:
    try:
        loaded = json.loads(patch_preview)
    except json.JSONDecodeError as exc:
        raise PostRunReviewGovernanceError("patch_preview must be valid JSON.") from exc
    if not isinstance(loaded, dict):
        raise PostRunReviewGovernanceError("patch_preview must decode to an object.")
    files = loaded.get("files")
    if not isinstance(files, list) or not files:
        raise PostRunReviewGovernanceError("patch_preview must include a non-empty files list.")

    normalized_files: list[_PatchFile] = []
    for file_patch in files:
        if not isinstance(file_patch, dict):
            raise PostRunReviewGovernanceError("Each patch file entry must be an object.")
        file_patch_data = cast(dict[str, object], file_patch)
        path = file_patch_data.get("path")
        replacements = file_patch_data.get("replacements")
        if not isinstance(path, str) or not path:
            raise PostRunReviewGovernanceError("Each patch file entry must include a path.")
        if not isinstance(replacements, list) or not replacements:
            raise PostRunReviewGovernanceError(f"Patch entry for {path!r} must include replacements.")
        normalized_replacements: list[_PatchReplacement] = []
        for replacement in replacements:
            if not isinstance(replacement, dict):
                raise PostRunReviewGovernanceError("Patch replacements must be objects.")
            replacement_data = cast(dict[str, object], replacement)
            old_text = replacement_data.get("old")
            new_text = replacement_data.get("new")
            if not isinstance(old_text, str) or not isinstance(new_text, str):
                raise PostRunReviewGovernanceError("Patch replacements must include string old/new values.")
            normalized_replacements.append({"old": old_text, "new": new_text})
        normalized_files.append({"path": path, "replacements": normalized_replacements})
    return {"files": normalized_files}


def _build_skill_patch_diff_preview(
    *,
    candidate_id: str,
    run_id: str | None,
    trace_id: str,
    target_agent_id: str,
    skill_name: str,
    local_path: str,
    patch_preview: str,
) -> str:
    lines = [
        f"candidate_id={candidate_id}",
        f"run_id={run_id or ''}",
        f"trace_id={trace_id}",
        f"target_agent_id={target_agent_id}",
        f"skill_name={skill_name}",
        f"local_path={local_path}",
        "",
        patch_preview[:3000],
    ]
    return "\n".join(lines)
