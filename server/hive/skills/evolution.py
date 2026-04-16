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

from hive.security.skill_scanner import SecurityFinding, Severity, scan_skill
from hive.skills.registry import SkillMeta, SkillRegistry

_SKILL_NAME_RE: Pattern[str] = re_compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$")
_EVALUATION_REPORT_NAME = ".evaluation.json"


class ProjectSkillEvolutionError(Exception):
    """Base error for project-local skill evolution operations."""


class ProjectSkillDraftNotFoundError(ProjectSkillEvolutionError):
    """Raised when a requested draft skill does not exist."""


class ProjectSkillPromotionConflictError(ProjectSkillEvolutionError):
    """Raised when promotion is attempted without a current passing evaluation."""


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


def _require_evaluation_str(evaluation: dict[str, object], key: str) -> str:
    value = evaluation.get(key)
    if not isinstance(value, str) or not value:
        raise ProjectSkillPromotionConflictError(f"Draft skill evaluation is missing a valid {key!r} field.")
    return value
