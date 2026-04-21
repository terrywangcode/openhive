"""Governed project-local skill draft/evaluate/promote flow."""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from re import Pattern
from re import compile as re_compile
from tempfile import TemporaryDirectory

import yaml

from hive.security.skill_scanner import SecurityFinding, Severity, scan_skill
from hive.skills.assignments import SkillAssignment, find_skill_assignment, normalize_skill_assignments
from hive.skills.materialization import detect_local_skill_state, write_materialized_skill_content
from hive.skills.registry import SkillMeta, SkillRegistry

_SKILL_NAME_RE: Pattern[str] = re_compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$")
_EVALUATION_REPORT_NAME = ".evaluation.json"


class ProjectSkillEvolutionError(Exception):
    """Base error for project-local skill evolution operations."""


class ProjectSkillDraftNotFoundError(ProjectSkillEvolutionError):
    """Raised when a requested draft skill does not exist."""


class ProjectSkillPromotionConflictError(ProjectSkillEvolutionError):
    """Raised when promotion is attempted without a current passing evaluation."""


class ProjectInstalledSkillNotFoundError(ProjectSkillEvolutionError):
    """Raised when a requested installed local skill copy does not exist."""


class ProjectInstalledSkillEditConflictError(ProjectSkillEvolutionError):
    """Raised when a proposed installed-skill edit cannot be applied safely."""


@dataclass(frozen=True)
class ProjectSkillDraftRecord:
    """Stored project-local skill draft metadata."""

    skill_name: str
    draft_path: str
    status: str
    updated_at: datetime
    evaluation_path: str | None = None
    promotion_ready: bool = False


@dataclass(frozen=True)
class ProjectSkillEvaluationRecord:
    """Persisted evaluation result for one project-local skill draft."""

    skill_name: str
    draft_path: str
    evaluation_path: str
    status: str
    risk_level: str
    promotion_ready: bool
    evaluated_at: datetime
    findings: tuple[SecurityFinding, ...]
    metadata: SkillMeta


@dataclass(frozen=True)
class ProjectSkillPromotionRecord:
    """Promotion result for one project-local skill draft."""

    skill_name: str
    promoted_path: str
    status: str
    promoted_at: datetime
    evaluated_at: datetime
    risk_level: str


@dataclass(frozen=True)
class ProjectInstalledSkillTargetRecord:
    """Resolved installed local skill target metadata."""

    target_agent_id: str
    target_agent_role: str
    group_id: str | None
    skill_name: str
    template_name: str
    version: str
    source: str
    local_path: str
    local_state: str
    materialized_fingerprint: str | None


@dataclass(frozen=True)
class ProjectInstalledSkillEvaluationRecord:
    """Evaluation result for one proposed installed local-skill edit."""

    target: ProjectInstalledSkillTargetRecord
    status: str
    risk_level: str
    ready_to_apply: bool
    evaluated_at: datetime
    findings: tuple[SecurityFinding, ...]
    metadata: SkillMeta


@dataclass(frozen=True)
class ProjectInstalledSkillEditRecord:
    """Applied edit result for one installed local skill copy."""

    target: ProjectInstalledSkillTargetRecord
    applied_at: datetime
    risk_level: str
    metadata: SkillMeta


@dataclass(frozen=True)
class _ProjectSkillPaths:
    project_root: Path
    skill_name: str
    draft_dir: Path
    draft_skill_md: Path
    draft_script: Path
    evaluation_report: Path
    promoted_dir: Path


class ProjectSkillEvolutionService:
    """Manage governed project-local skill drafts inside one project workspace."""

    def __init__(self, project_root: Path) -> None:
        self._project_root = project_root

    def upsert_draft(
        self,
        *,
        skill_name: str,
        skill_markdown: str,
        script_content: str,
    ) -> ProjectSkillDraftRecord:
        paths = self._paths_for(skill_name)
        paths.draft_script.parent.mkdir(parents=True, exist_ok=True)
        paths.draft_skill_md.write_text(skill_markdown, encoding="utf-8")
        paths.draft_script.write_text(script_content, encoding="utf-8")
        if paths.evaluation_report.exists():
            paths.evaluation_report.unlink()
        updated_at = datetime.now(UTC)
        return ProjectSkillDraftRecord(
            skill_name=skill_name,
            draft_path=self._relative_to_project(paths.draft_dir),
            status="draft",
            updated_at=updated_at,
        )

    def evaluate_draft(self, skill_name: str) -> ProjectSkillEvaluationRecord:
        paths = self._paths_for(skill_name)
        self._require_draft(paths)

        metadata = SkillRegistry.parse_skill_file(paths.draft_skill_md)
        if metadata.name != skill_name:
            raise ValueError(
                f"Draft skill metadata declares name {metadata.name!r}; expected {skill_name!r}."
            )

        report = scan_skill(paths.draft_dir, network_access=metadata.network_access)
        evaluated_at = datetime.now(UTC)
        promotion_ready = report.risk_level not in {Severity.HIGH, Severity.CRITICAL}
        status = "ready" if promotion_ready else "blocked"
        payload = {
            "skill_name": skill_name,
            "draft_path": self._relative_to_project(paths.draft_dir),
            "evaluation_path": self._relative_to_project(paths.evaluation_report),
            "status": status,
            "risk_level": report.risk_level.value,
            "promotion_ready": promotion_ready,
            "evaluated_at": evaluated_at.isoformat(),
            "metadata": {
                "name": metadata.name,
                "version": metadata.version,
                "description": metadata.description,
                "skill_type": metadata.skill_type,
                "network_access": metadata.network_access,
                "provenance": metadata.provenance,
            },
            "fingerprints": self._snapshot_directory(paths.draft_dir),
            "findings": [
                {
                    "dimension": finding.dimension.value,
                    "severity": finding.severity.value,
                    "file_path": finding.file_path,
                    "line": finding.line,
                    "detail": finding.detail,
                }
                for finding in report.findings
            ],
        }
        paths.evaluation_report.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        return ProjectSkillEvaluationRecord(
            skill_name=skill_name,
            draft_path=payload["draft_path"],
            evaluation_path=payload["evaluation_path"],
            status=status,
            risk_level=report.risk_level.value,
            promotion_ready=promotion_ready,
            evaluated_at=evaluated_at,
            findings=tuple(report.findings),
            metadata=metadata,
        )

    def promote_draft(self, skill_name: str) -> ProjectSkillPromotionRecord:
        paths = self._paths_for(skill_name)
        self._require_draft(paths)
        evaluation = self._load_evaluation(paths)
        current_fingerprints = self._snapshot_directory(paths.draft_dir)

        if evaluation["status"] != "ready" or not evaluation["promotion_ready"]:
            raise ProjectSkillPromotionConflictError(
                f"Draft skill {skill_name!r} is not ready for promotion."
            )
        if evaluation["fingerprints"] != current_fingerprints:
            raise ProjectSkillPromotionConflictError(
                f"Draft skill {skill_name!r} changed after its last evaluation. Re-evaluate before promoting."
            )

        if paths.promoted_dir.exists():
            shutil.rmtree(paths.promoted_dir)
        self._copy_promoted_tree(paths.draft_dir, paths.promoted_dir)
        promoted_at = datetime.now(UTC)
        return ProjectSkillPromotionRecord(
            skill_name=skill_name,
            promoted_path=self._relative_to_project(paths.promoted_dir),
            status="promoted",
            promoted_at=promoted_at,
            evaluated_at=datetime.fromisoformat(_require_evaluation_str(evaluation, "evaluated_at")),
            risk_level=str(evaluation["risk_level"]),
        )

    def _paths_for(self, skill_name: str) -> _ProjectSkillPaths:
        if not _SKILL_NAME_RE.match(skill_name):
            raise ValueError(f"Invalid skill name {skill_name!r}.")
        skills_root = self._project_root / "skills"
        draft_dir = skills_root / "drafts" / skill_name
        return _ProjectSkillPaths(
            project_root=self._project_root,
            skill_name=skill_name,
            draft_dir=draft_dir,
            draft_skill_md=draft_dir / "SKILL.md",
            draft_script=draft_dir / "scripts" / "run.py",
            evaluation_report=draft_dir / _EVALUATION_REPORT_NAME,
            promoted_dir=skills_root / "promoted" / skill_name,
        )

    def _require_draft(self, paths: _ProjectSkillPaths) -> None:
        if not paths.draft_skill_md.exists() or not paths.draft_script.exists():
            raise ProjectSkillDraftNotFoundError(
                f"Draft skill {paths.skill_name!r} was not found in the project workspace."
            )

    def _load_evaluation(self, paths: _ProjectSkillPaths) -> dict[str, object]:
        if not paths.evaluation_report.exists():
            raise ProjectSkillPromotionConflictError(
                f"Draft skill {paths.skill_name!r} must be evaluated before promotion."
            )
        return json.loads(paths.evaluation_report.read_text(encoding="utf-8"))

    def _copy_promoted_tree(self, source_dir: Path, target_dir: Path) -> None:
        for source_path in source_dir.rglob("*"):
            if source_path.name == _EVALUATION_REPORT_NAME:
                continue
            relative_path = source_path.relative_to(source_dir)
            target_path = target_dir / relative_path
            if source_path.is_dir():
                target_path.mkdir(parents=True, exist_ok=True)
                continue
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, target_path)

    def _snapshot_directory(self, draft_dir: Path) -> dict[str, str]:
        fingerprints: dict[str, str] = {}
        for file_path in sorted(path for path in draft_dir.rglob("*") if path.is_file()):
            if file_path.name == _EVALUATION_REPORT_NAME:
                continue
            relative_path = file_path.relative_to(draft_dir).as_posix()
            fingerprints[relative_path] = hashlib.sha256(file_path.read_bytes()).hexdigest()
        return fingerprints

    def _relative_to_project(self, path: Path) -> str:
        return path.relative_to(self._project_root).as_posix()


class ProjectInstalledSkillEvolutionService:
    """Evaluate and apply governed edits to one installed local skill copy."""

    def __init__(self, project_root: Path) -> None:
        self._project_root = project_root

    def evaluate_installed_edit(
        self,
        *,
        target_agent_id: str,
        skill_name: str,
        skill_markdown: str,
        script_content: str,
    ) -> ProjectInstalledSkillEvaluationRecord:
        target = self._resolve_target(target_agent_id=target_agent_id, skill_name=skill_name)
        metadata, findings, ready_to_apply = self._evaluate_candidate(
            target=target,
            skill_markdown=skill_markdown,
            script_content=script_content,
        )
        evaluated_at = datetime.now(UTC)
        return ProjectInstalledSkillEvaluationRecord(
            target=target,
            status="ready" if ready_to_apply else "blocked",
            risk_level=self._risk_level_for(findings),
            ready_to_apply=ready_to_apply,
            evaluated_at=evaluated_at,
            findings=findings,
            metadata=metadata,
        )

    def apply_installed_edit(
        self,
        *,
        target_agent_id: str,
        skill_name: str,
        skill_markdown: str,
        script_content: str,
    ) -> ProjectInstalledSkillEditRecord:
        evaluation = self.evaluate_installed_edit(
            target_agent_id=target_agent_id,
            skill_name=skill_name,
            skill_markdown=skill_markdown,
            script_content=script_content,
        )
        if not evaluation.ready_to_apply:
            raise ProjectInstalledSkillEditConflictError(
                f"Installed skill {skill_name!r} on {target_agent_id!r} is blocked by "
                f"{evaluation.risk_level} risk findings."
            )

        write_materialized_skill_content(
            project_root=self._project_root,
            local_path=evaluation.target.local_path,
            skill_markdown=skill_markdown,
            script_content=script_content,
        )
        applied_at = datetime.now(UTC)
        refreshed_target = self._resolve_target(target_agent_id=target_agent_id, skill_name=skill_name)
        return ProjectInstalledSkillEditRecord(
            target=refreshed_target,
            applied_at=applied_at,
            risk_level=evaluation.risk_level,
            metadata=evaluation.metadata,
        )

    def _resolve_target(
        self,
        *,
        target_agent_id: str,
        skill_name: str,
    ) -> ProjectInstalledSkillTargetRecord:
        target_role, group_id, assignments = self._load_assignments_for_target(target_agent_id)
        assignment = find_skill_assignment(assignments, skill_name)
        if assignment is None:
            raise ProjectInstalledSkillNotFoundError(
                f"Installed skill {skill_name!r} was not found on target agent {target_agent_id!r}."
            )
        if assignment.local_path is None:
            raise ProjectInstalledSkillNotFoundError(
                f"Installed skill {skill_name!r} on target agent {target_agent_id!r} does not have a local copy."
            )
        local_state = detect_local_skill_state(
            project_root=self._project_root,
            local_path=assignment.local_path,
            expected_fingerprint=assignment.materialized_fingerprint,
        )
        if local_state == "missing":
            raise ProjectInstalledSkillNotFoundError(
                f"Installed skill {skill_name!r} on target agent {target_agent_id!r} is missing its local copy."
            )
        if local_state is None:
            raise ProjectInstalledSkillNotFoundError(
                f"Installed skill {skill_name!r} on target agent {target_agent_id!r} does not expose local state."
            )
        return ProjectInstalledSkillTargetRecord(
            target_agent_id=target_agent_id,
            target_agent_role=target_role,
            group_id=group_id,
            skill_name=assignment.name,
            template_name=assignment.effective_template_name,
            version=assignment.version,
            source=assignment.source,
            local_path=assignment.local_path,
            local_state=local_state,
            materialized_fingerprint=assignment.materialized_fingerprint,
        )

    def _load_assignments_for_target(
        self,
        target_agent_id: str,
    ) -> tuple[str, str | None, list[SkillAssignment]]:
        if target_agent_id == f"keeper:{self._project_root.name}":
            config = _read_yaml(self._project_root / "config.yaml")
            keeper_block = config.get("keeper")
            keeper_config = keeper_block if isinstance(keeper_block, dict) else {}
            installed = keeper_config.get("installed_skills")
            installed_items = installed if isinstance(installed, list) else []
            return "keeper", None, normalize_skill_assignments(installed_items)

        agent_parts = target_agent_id.split(":")
        if len(agent_parts) != 3 or agent_parts[0] != "scout":
            raise ValueError(f"Unsupported target agent id {target_agent_id!r}.")
        if agent_parts[1] != self._project_root.name:
            raise ValueError(
                f"Target agent {target_agent_id!r} does not belong to project {self._project_root.name!r}."
            )
        group_id = agent_parts[2]
        group_config = _read_yaml(self._project_root / "groups" / group_id / "config.yaml")
        installed = group_config.get("installed_skills")
        installed_items = installed if isinstance(installed, list) else []
        return "scout", group_id, normalize_skill_assignments(installed_items)

    def _evaluate_candidate(
        self,
        *,
        target: ProjectInstalledSkillTargetRecord,
        skill_markdown: str,
        script_content: str,
    ) -> tuple[SkillMeta, tuple[SecurityFinding, ...], bool]:
        with TemporaryDirectory(prefix="installed-skill-edit-") as tmpdir:
            candidate_dir = Path(tmpdir) / "candidate"
            script_path = candidate_dir / "scripts" / "run.py"
            script_path.parent.mkdir(parents=True, exist_ok=True)
            (candidate_dir / "SKILL.md").write_text(skill_markdown, encoding="utf-8")
            script_path.write_text(script_content, encoding="utf-8")

            metadata = SkillRegistry.parse_skill_file(
                candidate_dir / "SKILL.md",
                provenance=target.source,
            )
            allowed_names = {target.template_name, target.skill_name}
            if metadata.name not in allowed_names:
                raise ValueError(
                    "Installed skill metadata declares name "
                    f"{metadata.name!r}; expected one of {sorted(allowed_names)!r}."
                )
            if not metadata.supports_agent_role(target.target_agent_role):
                raise ValueError(
                    f"Installed skill metadata is not compatible with target role {target.target_agent_role!r}."
                )

            report = scan_skill(candidate_dir, network_access=metadata.network_access)
            findings = tuple(report.findings)
            ready_to_apply = report.risk_level not in {Severity.HIGH, Severity.CRITICAL}
            return metadata, findings, ready_to_apply

    @staticmethod
    def _risk_level_for(findings: tuple[SecurityFinding, ...]) -> str:
        if not findings:
            return Severity.LOW.value
        severities = {finding.severity for finding in findings}
        if Severity.CRITICAL in severities:
            return Severity.CRITICAL.value
        if Severity.HIGH in severities:
            return Severity.HIGH.value
        if Severity.MEDIUM in severities:
            return Severity.MEDIUM.value
        return Severity.LOW.value


def _read_yaml(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle) or {}
    if not isinstance(loaded, dict):
        raise ValueError(f"Expected mapping data in {path}.")
    return loaded


def _require_evaluation_str(evaluation: dict[str, object], key: str) -> str:
    value = evaluation.get(key)
    if not isinstance(value, str) or not value:
        raise ProjectSkillPromotionConflictError(f"Draft skill evaluation is missing a valid {key!r} field.")
    return value
