# pyright: reportIncompatibleMethodOverride=false
"""Keeper tool implementations — all registered via @register_tool.

These tools give Keeper the ability to manage Scouts, install Skills,
deploy pipelines, update configuration, and communicate with the PM.

All DB operations go through the scope-bound ScopedDB on the tool's scope.
All filesystem writes are within the project directory (projects/{project_id}/).
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import json
import os
import re
import subprocess
import uuid
from asyncio import to_thread
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Protocol, cast

import httpx
import structlog
import yaml

from hive.agent.ai_settings import llm_config_from_effective_settings, resolve_scout_ai_settings
from hive.agent.config import build_scout_config
from hive.agent.profiles import build_worker_config
from hive.agent.tools.base import Tool, register_tool
from hive.db.scoped import ScopedDB
from hive.errors import NotFoundError
from hive.governance.change_control import GovernedChangeService
from hive.plugins.base import ChangeProposal
from hive.pool.base import ChildAgentTaskStatus, DelegationContext
from hive.runtime_workspace import default_projects_root, render_runtime_template
from hive.security.command_executor import (
    CommandExecutionError,
    ControlledCommandExecutor,
)
from hive.skills.assignment_policy import decide_skill_assignment
from hive.skills.evolution import (
    ProjectInstalledSkillEditConflictError,
    ProjectInstalledSkillEvolutionService,
    ProjectInstalledSkillNotFoundError,
    ProjectSkillDraftNotFoundError,
    ProjectSkillEvolutionService,
    ProjectSkillPromotionConflictError,
)
from hive.skills.materialization import (
    detect_local_skill_state,
    materialize_skill_copy,
    remove_materialized_skill_copy,
)
from hive.skills.registry import SkillMeta, SkillRegistry
from hive.tracing import get_run_id

logger = structlog.get_logger("hive.agent.tools.keeper")

_DEV_TASK_STATUS_FAST_POLL_ATTEMPTS = 6
_DEV_TASK_STATUS_FAST_POLL_DELAY_SECONDS = 0.05
_DEV_TASK_STATUS_WAIT_POLL_SECONDS = 1.0
_DEV_TASK_STATUS_WAIT_MAX_SECONDS = 300

if TYPE_CHECKING:
    from hive.security.skill_scanner import SecurityReport


class _GroupRow(Protocol):
    id: str
    chat_id: str
    config_path: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _project_dir(project_id: str, workspace: Path | None = None) -> Path:
    base = workspace or default_projects_root()
    return base / project_id


def _write_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _read_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _read_skill_version(skill_dir: Path, skill_name: str, requested: str | None) -> str:
    """Return the version to pin for a skill install.

    If *requested* is provided it is used as-is.  Otherwise, parse SKILL.md
    from *skill_dir* and return the declared version (falls back to "1.0.0").
    """
    import re as _re

    import yaml as _yaml

    _fm = _re.compile(r"^---\s*\n(.*?)\n---", _re.DOTALL)
    if requested:
        return requested
    # Check for SKILL.md directly in skill_dir (most common case)
    skill_md = (skill_dir / "SKILL.md") if skill_dir.is_dir() else skill_dir
    if not skill_md.exists():
        return "1.0.0"
    try:
        content = skill_md.read_text(encoding="utf-8")
        m = _fm.match(content)
        if m:
            data = _yaml.safe_load(m.group(1)) or {}
            return str(data.get("version", "1.0.0"))
    except Exception:
        pass
    return "1.0.0"


def _resolve_installable_skill(
    *,
    project_root: Path,
    skill_name: str,
    version: str | None,
    source: str | None,
    agent_role: str | None = None,
) -> SkillMeta | None:
    """Resolve one installable skill from builtin or project-local layers.

    When an agent role is provided, prefer the best compatible candidate but
    fall back to the generic lookup so callers can return a precise
    compatibility error instead of a misleading "not found" message.
    """
    registry = SkillRegistry.for_project(project_root)
    requested_version = version or "latest"
    provenance = source if source in {"builtin", "project-local"} else None
    if agent_role is not None:
        try:
            return registry.get_for_agent_role(
                skill_name,
                version=requested_version,
                provenance=provenance,
                agent_role=agent_role,
            )
        except NotFoundError:
            pass
    try:
        return registry.get(skill_name, version=requested_version, provenance=provenance)
    except NotFoundError:
        return None


def _ensure_skill_role_compatible(skill_meta: SkillMeta, *, agent_role: str, skill_name: str) -> str | None:
    """Return a user-facing denial when a skill does not support the target agent role."""
    if skill_meta.supports_agent_role(agent_role):
        return None
    compatible_roles = ", ".join(skill_meta.compatible_agent_roles) or "(none)"
    role_label = "Keeper" if agent_role == "keeper" else "Scout"
    return f"Skill '{skill_name}' is not compatible with {role_label}. Compatible agent roles: {compatible_roles}."


def _scan_skill_for_install(skill_meta: SkillMeta) -> tuple[SecurityReport, Path]:
    """Run the governed security scan for one installable skill."""
    from hive.security.skill_scanner import scan_skill

    skill_dir = skill_meta.script_path.parent.parent
    report = scan_skill(skill_dir, network_access=skill_meta.network_access)
    return report, skill_dir


def _assignment_policy_error(
    project_config: dict,
    *,
    actor_role: str,
    target_agent_role: str,
    skill_name: str,
    mode: str,
    override_reason: str | None,
) -> str | None:
    """Return a user-facing denial when assignment policy blocks the change."""
    if actor_role not in {"pm", "admin", "system"}:
        return f"Policy denied: unsupported actor_role '{actor_role}'."
    if target_agent_role not in {"keeper", "scout"}:
        return f"Policy denied: unsupported target_agent_role '{target_agent_role}'."
    if mode not in {"catalog", "override"}:
        return f"Policy denied: unsupported assignment mode '{mode}'."

    allowed, reason = decide_skill_assignment(
        project_config,
        actor_role=cast(Any, actor_role),
        target_agent_role=cast(Any, target_agent_role),
        skill_name=skill_name,
        mode=cast(Any, mode),
        override_reason=override_reason,
    )
    return None if allowed else reason


def _normalize_installed_skill_name(entry: object) -> str | None:
    if isinstance(entry, dict):
        name = entry.get("name")
        return name if isinstance(name, str) and name else None
    if isinstance(entry, str) and entry:
        return entry
    return None


def _resolve_materialized_local_state(project_root: Path, entry: dict[str, Any]) -> str | None:
    local_path = entry.get("local_path")
    materialized_fingerprint = entry.get("materialized_fingerprint")
    return detect_local_skill_state(
        project_root=project_root,
        local_path=local_path if isinstance(local_path, str) and local_path else None,
        expected_fingerprint=(
            materialized_fingerprint if isinstance(materialized_fingerprint, str) and materialized_fingerprint else None
        ),
    )


def _build_materialized_skill_entry(
    *,
    project_root: Path,
    agent_id: str,
    runtime_name: str,
    template_name: str,
    version: str,
    source: str,
    source_dir: Path,
    config_overrides: dict[str, Any] | None,
    install_mode: str,
) -> dict[str, Any]:
    snapshot = materialize_skill_copy(
        project_root=project_root,
        agent_id=agent_id,
        runtime_name=runtime_name,
        source_dir=source_dir,
    )
    entry: dict[str, Any] = {
        "name": runtime_name,
        "template_name": template_name,
        "version": version,
        "source": "project-local" if source == "project-local" else "builtin",
        "local_path": snapshot.local_path,
        "materialized_fingerprint": snapshot.fingerprint,
        "install_mode": "override" if install_mode == "override" else "catalog",
    }
    if config_overrides:
        entry["config"] = config_overrides
    return entry


def _sandbox_base_url() -> str:
    """Return the internal sandbox API base URL."""
    return os.getenv("HIVE_SANDBOX_URL", "http://127.0.0.1:8091").rstrip("/")


def _format_dev_task_summary(task: dict[str, Any]) -> str:
    """Return a concise text summary for one dev task payload."""
    latest_event = task.get("latest_event")
    latest_text = ""
    if isinstance(latest_event, dict):
        latest_text = f" Latest event: {latest_event.get('event_type', 'unknown')}."
    runtime_text = ""
    runtime = task.get("runtime")
    if isinstance(runtime, dict):
        backend_run_id = runtime.get("backend_run_id")
        runtime_status = runtime.get("status")
        execution_class = runtime.get("execution_class")
        if isinstance(backend_run_id, str) and backend_run_id:
            runtime_text = f" Runtime {backend_run_id}"
            if isinstance(runtime_status, str) and runtime_status:
                runtime_text += f" is {runtime_status}"
            if isinstance(execution_class, str) and execution_class:
                runtime_text += f" via {execution_class}"
            runtime_text += "."
    recipe_text = ""
    recipe_id = task.get("recipe_id")
    execution_profile_id = task.get("execution_profile_id")
    if isinstance(recipe_id, str) and recipe_id:
        recipe_text = f" Recipe: {recipe_id}"
        if isinstance(execution_profile_id, str) and execution_profile_id:
            recipe_text += f" via {execution_profile_id}"
        recipe_text += "."
    return (
        f"Dev task {task.get('id', 'unknown')} is {task.get('status', 'unknown')} "
        f"using backend {task.get('backend', 'unknown')} for {task.get('task_type', 'unknown')}."
        f"{recipe_text}"
        f"{runtime_text}"
        f"{latest_text}"
    )


def _format_dev_task_review(task: dict[str, Any]) -> str:
    """Return PM-facing review details for one dev task payload."""
    patch_manifest = task.get("patch_manifest")
    changed_files: list[str] = []
    if isinstance(patch_manifest, dict):
        raw_changed_files = patch_manifest.get("changed_files")
        if isinstance(raw_changed_files, list):
            changed_files = [str(item) for item in raw_changed_files if isinstance(item, str)]

    test_summary = task.get("test_summary")
    test_text = "No test summary reported."
    if isinstance(test_summary, dict):
        test_text = str(test_summary.get("summary") or "Test summary available.")

    risks: list[str] = []
    if not changed_files:
        risks.append("No changed-file summary was reported.")
    if not isinstance(test_summary, dict):
        risks.append("Patch review should verify tests manually before approval.")
    if task.get("status") == "awaiting_approval":
        risks.append("Patch is not applied yet.")

    changed_files_text = ", ".join(changed_files) if changed_files else "(none reported)"
    risks_text = "; ".join(risks) if risks else "No additional risks reported."
    return f" Changed files: {changed_files_text}. Tests: {test_text} Risks: {risks_text}."


_PRESENTATION_TARGET_PATH_PATTERN = re.compile(r"(?P<path>(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+\.(?:py|pptx))")
_RESEARCH_INTENT_PATTERN = re.compile(
    r"\b(research|current|latest|roadmap|comparison|competitor|market|thoroughly)\b",
    re.IGNORECASE,
)
_PRESENTATION_PHASE_PLAN: tuple[dict[str, object], ...] = (
    {
        "phase": "plan",
        "phase_label": "Plan deck structure",
        "progress_percent": 10,
        "summary": "Confirm the deck outline, inputs, target files, and acceptance checks.",
    },
    {
        "phase": "research",
        "phase_label": "Collect source evidence",
        "progress_percent": 30,
        "summary": "Use provided sources or governed research before writing slide content.",
    },
    {
        "phase": "author",
        "phase_label": "Author deck",
        "progress_percent": 65,
        "summary": "Generate the presentation artifact and supporting notes.",
    },
    {
        "phase": "validate",
        "phase_label": "Validate deliverable",
        "progress_percent": 85,
        "summary": "Run acceptance checks and repair issues before handing off.",
    },
    {
        "phase": "handoff",
        "phase_label": "Package review evidence",
        "progress_percent": 100,
        "summary": "Publish artifacts, changed files, and review notes for the PM.",
    },
)


def _normalize_dev_task_target_paths(
    *,
    task_type: str,
    prompt: str,
    target_paths: list[str] | str | None,
) -> list[str]:
    normalized = _normalize_string_list_argument(target_paths, split_commas=True)
    if normalized or task_type != "build_presentation":
        return normalized

    inferred: list[str] = []
    for match in _PRESENTATION_TARGET_PATH_PATTERN.finditer(prompt):
        candidate = match.group("path").lstrip("./")
        if candidate.startswith("/") or candidate.startswith("../"):
            continue
        relative = PurePosixPath(candidate).as_posix()
        if relative.startswith("scripts/") and relative.endswith(".py") and "/validate_" not in relative:
            inferred.append(relative)
        elif relative.startswith("deliverables/") and relative.endswith(".pptx"):
            inferred.append(relative)

    # Preserve prompt order while removing duplicates.
    seen: set[str] = set()
    return [item for item in inferred if not (item in seen or seen.add(item))]


def _normalize_acceptance_criteria(
    acceptance_criteria: list[str] | str | None,
) -> list[str]:
    return _normalize_string_list_argument(acceptance_criteria, split_commas=False)


def _normalize_execution_intent(
    *,
    task_type: str,
    prompt: str,
    execution_intent: dict[str, object] | str | None,
) -> dict[str, object]:
    parsed_intent: dict[str, object] = {}
    if isinstance(execution_intent, dict):
        parsed_intent = dict(execution_intent)
    elif isinstance(execution_intent, str) and execution_intent.strip():
        try:
            parsed = json.loads(execution_intent)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            parsed_intent = dict(parsed)
    if task_type != "build_presentation":
        return parsed_intent
    requires_research = bool(_RESEARCH_INTENT_PATTERN.search(prompt))
    defaults: dict[str, object] = {
        "requires_research": requires_research,
        "requires_fresh_external_data": requires_research,
        "requires_artifact_generation": True,
        "artifact_kind": "presentation",
        "expected_duration_class": "long",
        "runtime_budget_seconds": 3600,
        "checkpoint_interval_seconds": 300,
        "acceptable_fallbacks": ["provided_sources", "governed_web_research", "model_background_only"],
        "research_policy": {
            "mode": "auto",
            "allowed_domains": [],
            "citation_required": requires_research,
        },
        "phase_plan": [dict(phase) for phase in _PRESENTATION_PHASE_PLAN],
    }
    normalized = {**defaults, **parsed_intent}
    if not isinstance(normalized.get("phase_plan"), list):
        normalized["phase_plan"] = [dict(phase) for phase in _PRESENTATION_PHASE_PLAN]
    return normalized


def _normalize_string_list_argument(
    raw_value: list[str] | str | None,
    *,
    split_commas: bool,
) -> list[str]:
    if raw_value is None:
        return []

    raw_items: list[object]
    if isinstance(raw_value, list):
        raw_items = list(raw_value)
    elif isinstance(raw_value, str):
        stripped = raw_value.strip()
        if not stripped:
            return []
        parsed_items = _parse_string_list_literal(stripped)
        if parsed_items is not None:
            raw_items = parsed_items
        elif split_commas and "," in stripped:
            raw_items = [item.strip() for item in stripped.split(",")]
        else:
            raw_items = [stripped]
    else:
        return []

    normalized: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        if not isinstance(item, str):
            continue
        candidate = item.strip().strip("\"'")
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        normalized.append(candidate)
    return normalized


def _parse_string_list_literal(value: str) -> list[object] | None:
    if not value.startswith("[") or not value.endswith("]"):
        return None

    for loader in (json.loads, ast.literal_eval):
        try:
            parsed = loader(value)
        except (json.JSONDecodeError, SyntaxError, ValueError):
            continue
        if isinstance(parsed, list):
            return list(parsed)
    return None


def _git_commit(repo_dir: Path, message: str) -> str | None:
    """Stage all changes in *repo_dir* and commit. Returns commit hash or None."""
    try:
        subprocess.run(["git", "add", "-A"], cwd=repo_dir, check=True, capture_output=True)
        result = subprocess.run(
            ["git", "commit", "-m", message],
            cwd=repo_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        # Extract short hash from output like "[main abc1234] message"
        line = result.stdout.strip().split("\n")[0]
        return line.split("]")[0].split(" ")[-1] if "]" in line else None
    except subprocess.CalledProcessError:
        return None


def _workspace_path(project_id: str, relative_path: str, workspace: Path | None = None) -> Path:
    project_root = _project_dir(project_id, workspace)
    normalized = relative_path.removeprefix("projects/").lstrip("/")
    if normalized.startswith(f"{project_id}/"):
        normalized = normalized[len(project_id) + 1 :]
    return project_root / normalized


def _format_child_task_status(
    status: ChildAgentTaskStatus,
    *,
    waited: bool,
) -> str:
    action = "completed" if waited else "queued"
    parts = [
        f"Delegation {action}: task_id={status.task_id}.",
        f"child_agent_id={status.child_agent_id}.",
        f"status={status.status}.",
    ]
    if status.profile_name:
        parts.append(f"profile={status.profile_name}.")
    if status.last_output:
        parts.append(f"last_output={status.last_output[:240]}")
    elif status.last_error:
        parts.append(f"last_error={status.last_error[:240]}")
    return " ".join(parts).strip()


# ---------------------------------------------------------------------------
# start_dev_task / get_dev_task_status / apply_dev_task_patch
# ---------------------------------------------------------------------------


@register_tool
class StartDevTaskTool(Tool):
    """Create one sandbox development task."""

    name = "start_dev_task"
    description = (
        "Create a sandbox development task for scoped coding work. "
        "Use this when Keeper should ask the sandbox to modify project assets. "
        "For governed deck requests, use task_type=build_presentation with "
        "recipe_id=recipe.presentation_authoring instead of claiming a direct PPTX tool. "
        "For presentation work, include the concrete prompt plus the explicit target_paths the user named. "
        "Start one task, then use get_dev_task_status to wait for review readiness rather than starting duplicates."
    )

    def __init__(self, scope, **kwargs):
        self.scope = scope

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "requested_by": {
                    "type": "string",
                    "description": "User or PM identifier requesting the dev task.",
                },
                "backend": {
                    "type": "string",
                    "enum": ["codex"],
                    "description": "Coding backend to use inside sandbox.",
                    "default": "codex",
                },
                "task_type": {
                    "type": "string",
                    "description": "Task category such as modify_skill, analysis, build_site, or build_presentation.",
                    "default": "modify_project_asset",
                },
                "target_paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Project-relative paths the task should touch. "
                        "Pass a real array, not a quoted string."
                    ),
                    "default": [],
                },
                "prompt": {
                    "type": "string",
                    "description": "Natural-language implementation request for the sandbox backend.",
                },
                "acceptance_criteria": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Acceptance checks the sandbox should satisfy, such as "
                        "`python scripts/validate_launch_deck.py exits 0` for presentation work. "
                        "Pass a real array, not a quoted string."
                    ),
                    "default": [],
                },
                "execution_intent": {
                    "type": "object",
                    "description": (
                        "Agent-declared execution contract inferred from the user request. "
                        "For research decks, include requires_research=true and artifact_kind=presentation. "
                        "For long artifact jobs, include runtime_budget_seconds and checkpoint_interval_seconds "
                        "so the sandbox can enforce a bounded job budget and present progress expectations. "
                        "If the user explicitly accepts model-background knowledge only, include "
                        "user_confirmed_fallback=model_background_only."
                    ),
                    "default": {},
                },
                "network_mode": {
                    "type": "string",
                    "enum": ["disabled", "allowlisted"],
                    "description": "Outbound network policy for the task.",
                    "default": "disabled",
                },
                "recipe_id": {
                    "type": "string",
                    "description": (
                        "Optional governed recipe id such as recipe.tabular_analysis, "
                        "recipe.web_dashboard_builder, or recipe.presentation_authoring."
                    ),
                },
                "execution_profile_id": {
                    "type": "string",
                    "description": (
                        "Optional execution profile id. Defaults from the selected recipe, such as "
                        "profile.presentation_deck_builder for governed deck generation."
                    ),
                },
                "workspace_path": {
                    "type": "string",
                    "description": "Optional sandbox workspace path override.",
                },
            },
            "required": ["requested_by", "prompt"],
        }

    async def execute(
        self,
        requested_by: str,
        prompt: str,
        backend: str = "codex",
        task_type: str = "modify_project_asset",
        target_paths: list[str] | str | None = None,
        acceptance_criteria: list[str] | str | None = None,
        execution_intent: dict[str, object] | str | None = None,
        network_mode: str = "disabled",
        recipe_id: str | None = None,
        execution_profile_id: str | None = None,
        workspace_path: str | None = None,
        **_: Any,
    ) -> str:
        normalized_target_paths = _normalize_dev_task_target_paths(
            task_type=task_type,
            prompt=prompt,
            target_paths=target_paths,
        )
        payload = {
            "project_id": self.scope.project_id,
            "requested_by": requested_by,
            "requested_via_agent_id": self.scope.agent_id,
            "backend": backend,
            "task_type": task_type,
            "network_mode": network_mode,
            "recipe_id": recipe_id,
            "execution_profile_id": execution_profile_id,
            "target_paths": normalized_target_paths,
            "prompt": prompt,
            "acceptance_criteria": _normalize_acceptance_criteria(acceptance_criteria),
            "execution_intent": _normalize_execution_intent(
                task_type=task_type,
                prompt=prompt,
                execution_intent=execution_intent,
            ),
            "workspace_path": workspace_path,
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    f"{_sandbox_base_url()}/dev-tasks",
                    headers={"X-Project-Id": self.scope.project_id},
                    json=payload,
                )
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:200]
            return f"Failed to create dev task: sandbox returned {exc.response.status_code}. {detail}"
        except httpx.HTTPError as exc:
            return f"Failed to create dev task: sandbox unavailable ({exc})."

        task = response.json()
        summary = f"{_format_dev_task_summary(task)} Prompt: {prompt[:120]}"
        if task_type == "build_presentation":
            task_id = task.get("id", "unknown")
            summary += (
                " Next: call get_dev_task_status with "
                f"task_id={task_id}, wait_for_status=awaiting_approval, and max_wait_seconds=300."
                " Do not call start_dev_task or discover_capabilities again for this same presentation request."
            )
        return summary


@register_tool
class GetDevTaskStatusTool(Tool):
    """Fetch one sandbox development task status."""

    name = "get_dev_task_status"
    description = (
        "Fetch the latest status for one sandbox development task. "
        "Use wait_for_status=awaiting_approval for long-running reviewable work when you need to stop once the "
        "task is ready for PM review."
    )

    @classmethod
    def is_concurrency_safe(cls, arguments: dict) -> bool:
        return True

    def __init__(self, scope, **kwargs):
        self.scope = scope

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "task_id": {
                    "type": "string",
                    "description": "The dev task id returned by start_dev_task.",
                },
                "wait_for_status": {
                    "type": "string",
                    "description": (
                        "Optional status to wait for before returning, such as awaiting_approval for reviewable "
                        "presentation tasks."
                    ),
                },
                "max_wait_seconds": {
                    "type": "integer",
                    "description": (
                        "Optional maximum wait time when wait_for_status is set. "
                        "Pass an integer, not a quoted string."
                    ),
                    "minimum": 1,
                    "maximum": _DEV_TASK_STATUS_WAIT_MAX_SECONDS,
                },
            },
            "required": ["task_id"],
        }

    async def execute(
        self,
        task_id: str,
        wait_for_status: str | None = None,
        max_wait_seconds: int | str | None = None,
        **_: Any,
    ) -> str:
        wait_seconds = _normalize_max_wait_seconds(max_wait_seconds)
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = None
                task: dict[str, Any] | None = None
                for attempt in range(_DEV_TASK_STATUS_FAST_POLL_ATTEMPTS):
                    response = await client.get(
                        f"{_sandbox_base_url()}/dev-tasks/{task_id}",
                        headers={"X-Project-Id": self.scope.project_id},
                    )
                    response.raise_for_status()
                    task = cast(dict[str, Any], response.json())
                    current_status = _string_or_empty(task.get("status"))
                    if wait_for_status:
                        if current_status == wait_for_status or current_status in {
                            "awaiting_approval",
                            "applied",
                            "rejected",
                            "failed",
                            "cancelled",
                        }:
                            break
                    elif current_status not in {"queued", "running"}:
                        break
                    if attempt + 1 < _DEV_TASK_STATUS_FAST_POLL_ATTEMPTS:
                        # Give the sandbox runtime a short window to publish a freshly completed state.
                        await asyncio.sleep(_DEV_TASK_STATUS_FAST_POLL_DELAY_SECONDS)

                if task is not None and wait_for_status and _string_or_empty(task.get("status")) not in {
                    wait_for_status,
                    "awaiting_approval",
                    "applied",
                    "rejected",
                    "failed",
                    "cancelled",
                }:
                    deadline = asyncio.get_running_loop().time() + wait_seconds
                    while asyncio.get_running_loop().time() < deadline:
                        await asyncio.sleep(_DEV_TASK_STATUS_WAIT_POLL_SECONDS)
                        response = await client.get(
                            f"{_sandbox_base_url()}/dev-tasks/{task_id}",
                            headers={"X-Project-Id": self.scope.project_id},
                        )
                        response.raise_for_status()
                        task = cast(dict[str, Any], response.json())
                        current_status = _string_or_empty(task.get("status"))
                        if current_status == wait_for_status or current_status in {
                            "awaiting_approval",
                            "applied",
                            "rejected",
                            "failed",
                            "cancelled",
                        }:
                            break
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:200]
            return f"Failed to fetch dev task {task_id}: sandbox returned {exc.response.status_code}. {detail}"
        except httpx.HTTPError as exc:
            return f"Failed to fetch dev task {task_id}: sandbox unavailable ({exc})."

        if task is None:
            return f"Failed to fetch dev task {task_id}: sandbox returned an empty response."
        summary = _format_dev_task_summary(task)
        if task.get("status") in {"awaiting_approval", "applied", "rejected"}:
            summary += _format_dev_task_review(task)
        if task.get("status") == "awaiting_approval":
            summary += " Task is ready for PM review. Stop polling unless the user asked you to approve or reject it."
        return summary


def _normalize_max_wait_seconds(raw_value: int | str | None) -> int:
    if raw_value is None:
        return _DEV_TASK_STATUS_WAIT_MAX_SECONDS
    if isinstance(raw_value, str):
        stripped = raw_value.strip()
        if not stripped:
            return _DEV_TASK_STATUS_WAIT_MAX_SECONDS
        try:
            raw_value = int(stripped)
        except ValueError:
            return _DEV_TASK_STATUS_WAIT_MAX_SECONDS
    return max(1, min(raw_value, _DEV_TASK_STATUS_WAIT_MAX_SECONDS))


def _string_or_empty(value: Any) -> str:
    return value if isinstance(value, str) else ""


@register_tool
class ApplyDevTaskPatchTool(Tool):
    """Approve or reject one sandbox dev-task patch."""

    name = "apply_dev_task_patch"
    description = (
        "Approve or reject a sandbox dev task patch after PM review. "
        "Use approved=true to apply the patch, or approved=false to reject it."
    )

    def __init__(self, scope, **kwargs):
        self.scope = scope

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "task_id": {
                    "type": "string",
                    "description": "The dev task id awaiting approval.",
                },
                "approved": {
                    "type": "boolean",
                    "description": "Whether to apply the patch (true) or reject it (false).",
                },
                "comment": {
                    "type": "string",
                    "description": "Optional PM review note recorded in the audit trail.",
                },
            },
            "required": ["task_id", "approved"],
        }

    async def execute(self, task_id: str, approved: bool, comment: str | None = None, **_: Any) -> str:
        payload = {
            "approved": approved,
            "approved_by": self.scope.agent_id,
            "comment": comment,
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    f"{_sandbox_base_url()}/dev-tasks/{task_id}/approval",
                    headers={"X-Project-Id": self.scope.project_id},
                    json=payload,
                )
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:200]
            return (
                f"Failed to {'apply' if approved else 'reject'} dev task {task_id}: "
                f"sandbox returned {exc.response.status_code}. {detail}"
            )
        except httpx.HTTPError as exc:
            return f"Failed to update dev task {task_id} approval: sandbox unavailable ({exc})."

        task = response.json()
        summary = _format_dev_task_summary(task)
        return summary + _format_dev_task_review(task)


# ---------------------------------------------------------------------------
# create_scout
# ---------------------------------------------------------------------------


@register_tool
class CreateScoutTool(Tool):
    """Create a Scout (group assistant) for a Feishu group."""

    name = "create_scout"
    description = (
        "Create a Scout (group assistant) for a specified Feishu group. "
        "Provide the group ID, group name, group type, and a role description for the Scout."
    )

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "group_id": {
                    "type": "string",
                    "description": "Feishu group chat_id (e.g. oc_xxxxxxxx)",
                },
                "group_name": {
                    "type": "string",
                    "description": "Human-readable group name",
                },
                "group_type": {
                    "type": "string",
                    "enum": ["internal", "client"],
                    "description": "Group type: internal (team) or client",
                },
                "role_description": {
                    "type": "string",
                    "description": "Scout role definition and communication style",
                },
                "channel_id": {
                    "type": "string",
                    "description": (
                        "ID of the ProjectChannel (Feishu App) that serves this Scout. "
                        "Optional when the project has exactly one channel."
                    ),
                },
            },
            "required": ["group_id", "group_name", "group_type", "role_description"],
        }

    async def execute(
        self,
        group_id: str,
        group_name: str,
        group_type: str,
        role_description: str,
        channel_id: str | None = None,
        **_: Any,
    ) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)

        # Guard: check whether a scout already exists for this chat_id (any channel).
        existing_groups = await self.db.query("groups", chat_id=group_id)
        existing_agent_rows = await self.db.query("agents", group_id=group_id, role="scout")
        existing_agent = existing_agent_rows[0] if existing_agent_rows else None
        if existing_groups and existing_agent:
            name = existing_groups[0].get("name", group_id) if existing_groups else group_id
            return (
                f"Scout for group '{group_id}' already exists "
                f"(name: {name}). "
                f"No action taken. To add a Scout for a different group, provide a different group_id."
            )
        if existing_groups and not existing_agent:
            # Partial-failure recovery: group record exists but agent record is missing.
            existing_group_uuid = existing_groups[0].get("id", group_id)
            await self.db.insert(
                "agents",
                id=f"scout:{project_id}:{existing_group_uuid}",
                group_id=group_id,
                role="scout",
                config_path=f"projects/{project_id}/groups/{group_id}/config.yaml",
                status="active",
            )
            logger.info(
                "keeper_tool.create_scout_agent_recovered",
                project_id=project_id,
                group_id=group_id,
            )
            return (
                f"Scout agent record for group '{group_id}' has been registered "
                f"(config and files were already present)."
            )

        # Resolve channel_id: if not provided, use the project's single channel.
        feishu_app_id: str = ""
        if not channel_id:
            channels = await self.db.query("project_channels")
            if not channels:
                return (
                    "No Feishu channel is configured for this project. "
                    "Ask the PM to add a channel in Dashboard → Settings before creating a Scout."
                )
            if len(channels) > 1:
                channel_ids = ", ".join(c["id"] for c in channels)
                return (
                    f"This project has {len(channels)} channels. "
                    f"Specify channel_id explicitly. Available: {channel_ids}"
                )
            channel_id = channels[0]["id"]
            feishu_app_id = channels[0].get("feishu_app_id", "")
        else:
            # channel_id provided explicitly — look up feishu_app_id
            channels = await self.db.query("project_channels", id=channel_id)
            if channels:
                feishu_app_id = channels[0].get("feishu_app_id", "")

        group_uuid = uuid.uuid4().hex

        # 1. Write to groups table (UUID PK, chat_id stored separately)
        await self.db.insert(
            "groups",
            id=group_uuid,
            chat_id=group_id,
            channel_id=channel_id,
            name=group_name,
            group_type=group_type,
            config_path=f"projects/{project_id}/groups/{group_id}/config.yaml",
        )

        # 1b. Register the Scout in the agents table so the Dashboard can display it.
        # Use group_uuid (not group_id/chat_id) so the agent_id is unique even when
        # two bots share the same Feishu group (same chat_id, different channels).
        await self.db.insert(
            "agents",
            id=f"scout:{project_id}:{group_uuid}",
            group_id=group_id,
            role="scout",
            config_path=f"projects/{project_id}/groups/{group_id}/config.yaml",
            status="active",
        )

        # 2. Generate groups/{group_id}/config.yaml
        group_dir = proj_dir / "groups" / group_id
        group_dir.mkdir(parents=True, exist_ok=True)

        group_config = {
            "group": {"id": group_id, "name": group_name, "type": group_type},
            "scout": {"role": role_description},
            "installed_skills": [],
        }
        _write_yaml(group_dir / "config.yaml", group_config)

        # 3. Initialise groups/{group_id}/MEMORY.md
        (group_dir / "MEMORY.md").write_text(
            render_runtime_template("group/MEMORY.md.tpl", {"group_name": group_name}),
            encoding="utf-8",
        )

        # 4. Update SCOUTS_REGISTRY.md
        registry_path = proj_dir / "SCOUTS_REGISTRY.md"
        existing = registry_path.read_text(encoding="utf-8") if registry_path.exists() else ""
        entry = (
            f"\n### Scout: {group_name}\n"
            f"- agent_id: scout:{project_id}:{group_id}\n"
            f"- group_id: {group_id}\n"
            f"- group_name: {group_name}\n"
            f"- group_type: {group_type}\n"
            f"- created_at: {datetime.now(UTC).date().isoformat()}\n"
            f"- installed_skills: (none)\n"
            f"- status: active\n"
        )
        # Remove placeholder line if present
        updated = existing.replace("> No Scouts created yet.\n", "")
        registry_path.write_text(updated + entry, encoding="utf-8")

        # 5. git commit the new files
        _git_commit(
            proj_dir,
            f"feat(scout): create Scout for group {group_id} ({group_name})",
        )

        logger.info(
            "keeper_tool.create_scout",
            project_id=project_id,
            group_id=group_id,
        )
        invite_step = (
            (
                f"\n\nNext step: invite the project bot (app_id: {feishu_app_id}) "
                f"to Feishu group '{group_name}' (chat_id: {group_id}). "
                "Once the bot is a member of the group, Scout will start responding automatically."
            )
            if feishu_app_id
            else (
                f"\n\nNext step: invite the project bot to Feishu group '{group_name}' "
                f"(chat_id: {group_id}) so Scout can start responding."
            )
        )
        return (
            f"Scout created for group '{group_name}' (id: {group_id}, type: {group_type}). "
            f"config.yaml and MEMORY.md initialised. SCOUTS_REGISTRY.md updated." + invite_step
        )


# ---------------------------------------------------------------------------
# delegate_task / wait_for_delegation / list_delegations / close_delegation
# ---------------------------------------------------------------------------


@register_tool
class DelegateTaskTool(Tool):
    """Delegate one bounded task to a worker profile or an existing Scout."""

    name = "delegate_task"
    description = (
        "Delegate one bounded task to either a governed worker profile or one existing Scout "
        "inside the current project. Use this for traceable child-agent execution."
    )

    def __init__(self, scope, pool=None, session_factory=None, workspace: Path | None = None, **kwargs):
        self.scope = scope
        self._pool = pool
        self._session_factory = session_factory
        self._workspace = workspace or default_projects_root()
        self.db = ScopedDB(scope, session_factory)

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "Bounded task description for the child agent.",
                },
                "worker_profile": {
                    "type": "string",
                    "enum": ["general_worker", "explorer", "verifier"],
                    "description": "Optional governed worker profile to spawn for this task.",
                },
                "group_id": {
                    "type": "string",
                    "description": "Optional Scout group chat_id to delegate to.",
                },
                "scout_agent_id": {
                    "type": "string",
                    "description": "Optional explicit Scout agent_id when the group_id is ambiguous.",
                },
                "wait_for_completion": {
                    "type": "boolean",
                    "description": "Whether to wait for the delegated child to finish before returning.",
                    "default": True,
                },
                "timeout_seconds": {
                    "type": "number",
                    "description": "Optional wait timeout in seconds when wait_for_completion is true.",
                    "default": 60,
                },
            },
            "required": ["task"],
        }

    async def execute(
        self,
        task: str,
        worker_profile: str | None = None,
        group_id: str | None = None,
        scout_agent_id: str | None = None,
        wait_for_completion: bool = True,
        timeout_seconds: float = 60,
        tool_use_id: str | None = None,
        **_: Any,
    ) -> str:
        if self._pool is None:
            return "Delegation is unavailable because no AgentPool is wired into this Keeper."

        if bool(worker_profile) == bool(group_id or scout_agent_id):
            return (
                "Choose exactly one delegation target: either worker_profile "
                "or one Scout target (group_id or scout_agent_id)."
            )

        session_id = f"delegation:{get_run_id() or uuid.uuid4().hex}"
        if worker_profile:
            child_config = self._build_worker_config(task=task, profile_name=worker_profile)
            target_kind = "worker_profile"
            target_ref = worker_profile
        else:
            child_config = await self._build_scout_config(group_id=group_id, scout_agent_id=scout_agent_id)
            target_kind = "scout"
            target_ref = child_config.agent_id

        status = await self._pool.spawn_child(
            parent_agent_id=self.scope.agent_id,
            config=child_config,
            initial_input=task.strip(),
            sender=self.scope.agent_id,
            session_id=session_id,
            delegation=DelegationContext(
                parent_agent_id=self.scope.agent_id,
                parent_run_id=get_run_id() or "",
                child_task_id="",
                target_kind=target_kind,
                target_ref=target_ref,
                parent_tool_use_id=tool_use_id,
                profile_name=child_config.profile_name,
            ),
        )
        if wait_for_completion:
            status = await self._pool.wait_for_result(status.task_id, timeout_seconds=timeout_seconds)
        logger.info(
            "keeper_tool.delegate_task",
            project_id=self.scope.project_id,
            target_kind=target_kind,
            target_ref=target_ref,
            child_task_id=status.task_id,
            child_agent_id=status.child_agent_id,
            waited=wait_for_completion,
        )
        return _format_child_task_status(status, waited=wait_for_completion)

    def _build_worker_config(self, *, task: str, profile_name: str):
        worker_id = f"worker:{self.scope.project_id}:{profile_name}:{uuid.uuid4().hex[:8]}"
        prompt_suffix = (
            "Delegation contract:\n"
            f"- Parent agent: {self.scope.agent_id}\n"
            "- Operate only on the delegated task below\n"
            "- Return a bounded result that the parent can review directly\n"
            f"- Task: {task.strip()}"
        )
        return build_worker_config(
            profile_name,
            parent_scope=self.scope,
            worker_id=worker_id,
            system_prompt_suffix=prompt_suffix,
        )

    async def _build_scout_config(self, *, group_id: str | None, scout_agent_id: str | None):
        group_row = await self._resolve_group_row(group_id=group_id, scout_agent_id=scout_agent_id)
        project_config = _read_yaml(_project_dir(self.scope.project_id, self._workspace) / "config.yaml")
        group_config = _read_yaml(_workspace_path(self.scope.project_id, group_row.config_path, self._workspace))

        llm = None
        profile_name = None
        llm_source = None
        if self._session_factory is not None:
            async with self._session_factory() as session:
                resolved = await resolve_scout_ai_settings(
                    session,
                    project_id=self.scope.project_id,
                    group_id=group_row.chat_id,
                    group_uuid=group_row.id,
                    group_config=group_config,
                    project_config=project_config,
                )
            llm = llm_config_from_effective_settings(resolved)
            profile_name = resolved.effective_profile
            llm_source = resolved.effective_source

        return build_scout_config(
            self.scope.project_id,
            group_row.chat_id,
            group_config,
            group_uuid=group_row.id,
            project_config=project_config,
            project_root=_project_dir(self.scope.project_id, self._workspace),
            llm=llm,
            profile_name=profile_name,
            llm_source=llm_source,
        )

    async def _resolve_group_row(self, *, group_id: str | None, scout_agent_id: str | None) -> _GroupRow:
        if scout_agent_id:
            parts = scout_agent_id.split(":")
            if len(parts) < 3:
                raise NotFoundError(f"Invalid scout_agent_id: {scout_agent_id!r}")
            rows = await self.db.query("groups", id=parts[-1])
            if not rows:
                raise NotFoundError(f"Scout not found: {scout_agent_id!r}")
            return cast(_GroupRow, rows[0])

        assert group_id is not None
        rows = await self.db.query("groups", chat_id=group_id)
        if not rows:
            raise NotFoundError(f"Scout group not found: {group_id!r}")
        if len(rows) > 1:
            raise NotFoundError(f"Multiple Scouts match group_id {group_id!r}; use scout_agent_id to choose one.")
        return cast(_GroupRow, rows[0])


@register_tool
class WaitForDelegationTool(Tool):
    """Wait for one delegated child task to finish."""

    name = "wait_for_delegation"
    description = "Wait for one delegated child-agent task to finish and return its latest status."

    def __init__(self, scope, pool=None, **kwargs):
        self.scope = scope
        self._pool = pool

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "child_task_id": {
                    "type": "string",
                    "description": "Delegated child task identifier returned by delegate_task.",
                },
                "timeout_seconds": {
                    "type": "number",
                    "description": "Optional wait timeout in seconds.",
                    "default": 60,
                },
            },
            "required": ["child_task_id"],
        }

    async def execute(self, child_task_id: str, timeout_seconds: float = 60, **_: Any) -> str:
        if self._pool is None:
            return "Delegation is unavailable because no AgentPool is wired into this Keeper."
        status = await self._pool.wait_for_result(child_task_id, timeout_seconds=timeout_seconds)
        return _format_child_task_status(status, waited=True)


@register_tool
class ListDelegationsTool(Tool):
    """List currently tracked child-agent tasks for one parent Keeper."""

    name = "list_delegations"
    description = "List the current delegated child-agent tasks for this Keeper."

    def __init__(self, scope, pool=None, **kwargs):
        self.scope = scope
        self._pool = pool

    @classmethod
    def is_concurrency_safe(cls, arguments: dict) -> bool:
        return True

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {},
            "required": [],
        }

    async def execute(self, **_: Any) -> str:
        if self._pool is None:
            return "Delegation is unavailable because no AgentPool is wired into this Keeper."
        rows = await self._pool.list_child_tasks(parent_agent_id=self.scope.agent_id)
        if not rows:
            return "No delegated child-agent tasks are currently tracked for this Keeper."
        return "\n".join(
            [
                f"- task_id={row.task_id} child_agent_id={row.child_agent_id} "
                f"status={row.status} pending={row.pending_messages}"
                for row in rows
            ]
        )


@register_tool
class CloseDelegationTool(Tool):
    """Close one delegated child-agent task."""

    name = "close_delegation"
    description = "Close one delegated child-agent task and release its underlying agent."

    def __init__(self, scope, pool=None, **kwargs):
        self.scope = scope
        self._pool = pool

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "child_task_id": {
                    "type": "string",
                    "description": "Delegated child task identifier returned by delegate_task.",
                },
            },
            "required": ["child_task_id"],
        }

    async def execute(self, child_task_id: str, **_: Any) -> str:
        if self._pool is None:
            return "Delegation is unavailable because no AgentPool is wired into this Keeper."
        await self._pool.close_child(child_task_id)
        return f"Delegated child task {child_task_id} closed."


# ---------------------------------------------------------------------------
# install_skill
# ---------------------------------------------------------------------------


@register_tool
class InstallSkillTool(Tool):
    """Install a Skill into a Scout's group configuration."""

    name = "install_skill"
    description = (
        "Install a Skill into a Scout (group assistant). "
        "Provide the group ID, skill name, and optional config overrides."
    )

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        del kwargs
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "group_id": {
                    "type": "string",
                    "description": "Target group chat_id",
                },
                "target_agent_id": {
                    "type": "string",
                    "description": "Concrete Scout agent_id. Preferred over group_id when available.",
                },
                "skill_name": {
                    "type": "string",
                    "description": "Template skill name as it appears in the skills/ directory",
                },
                "runtime_name": {
                    "type": "string",
                    "description": "Installed runtime name for the local copy. Defaults to skill_name.",
                },
                "version": {
                    "type": "string",
                    "description": "Skill version to pin (e.g. '1.2.0'). Omit to pin the latest available version.",
                },
                "source": {
                    "type": "string",
                    "enum": ["builtin", "project-local"],
                    "description": "Optional skill source. Use 'project-local' for promoted project skills.",
                },
                "config_overrides": {
                    "type": "object",
                    "description": "Optional skill configuration overrides",
                },
                "actor_role": {
                    "type": "string",
                    "enum": ["pm", "admin", "system"],
                    "description": "Actor role requesting the assignment. Defaults to 'pm'.",
                },
                "install_mode": {
                    "type": "string",
                    "enum": ["catalog", "override"],
                    "description": "Use 'override' for auditable installs outside the normal catalog grant set.",
                },
                "override_reason": {
                    "type": "string",
                    "description": "Required when install_mode='override'. Explains why the override was needed.",
                },
            },
            "required": ["skill_name"],
        }

    async def execute(
        self,
        skill_name: str,
        group_id: str | None = None,
        target_agent_id: str | None = None,
        runtime_name: str | None = None,
        version: str | None = None,
        source: str | None = None,
        config_overrides: dict | None = None,
        actor_role: str = "pm",
        install_mode: str = "catalog",
        override_reason: str | None = None,
        **_: Any,
    ) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)
        project_config = _read_yaml(proj_dir / "config.yaml")

        # 1. Resolve the skill from builtin or project-local promoted layers.
        skill_meta = _resolve_installable_skill(
            project_root=proj_dir,
            skill_name=skill_name,
            version=version,
            source=source,
            agent_role="scout",
        )
        if skill_meta is None:
            return (
                f"Skill '{skill_name}' not found in the skills library. Available skills: check the skills/ directory."
            )

        compatibility_error = _ensure_skill_role_compatible(skill_meta, agent_role="scout", skill_name=skill_name)
        if compatibility_error is not None:
            return compatibility_error

        policy_error = _assignment_policy_error(
            project_config,
            actor_role=actor_role,
            target_agent_role="scout",
            skill_name=skill_name,
            mode=install_mode,
            override_reason=override_reason,
        )
        if policy_error is not None:
            return policy_error

        # 1b. Security scan before installation
        from hive.security.skill_scanner import Severity

        report, skill_dir = _scan_skill_for_install(skill_meta)

        if report.risk_level == Severity.CRITICAL:
            finding_details = "; ".join(f.detail for f in report.findings if f.severity == Severity.CRITICAL)
            logger.warning(
                "keeper_tool.install_skill.blocked",
                skill=skill_name,
                risk=report.risk_level.value,
                findings=finding_details,
            )
            return (
                f"Skill '{skill_name}' blocked: CRITICAL security risk detected. "
                f"Findings: {finding_details}. "
                "Fix the security issues and try again."
            )

        if report.risk_level == Severity.HIGH:
            logger.warning(
                "keeper_tool.install_skill.high_risk",
                skill=skill_name,
                risk=report.risk_level.value,
            )
            # Warn but proceed
            logger.info("keeper_tool.install_skill.proceeding_with_warning", skill=skill_name)

        # 2. Read SKILL.md to resolve actual version
        resolved_version = _read_skill_version(skill_dir, skill_name, version) if version else skill_meta.version

        resolved_group_id = group_id
        resolved_agent_id = target_agent_id
        if resolved_agent_id and not resolved_group_id:
            parts = resolved_agent_id.split(":")
            if len(parts) < 3:
                return f"Invalid scout agent id '{resolved_agent_id}'."
            rows = await self.db.query("groups", id=parts[-1])
            if not rows:
                return f"Scout '{resolved_agent_id}' not found."
            resolved_group_id = str(rows[0].get("chat_id") or "")
        if not resolved_group_id:
            return "group_id or target_agent_id is required for Scout skill installs."
        if not resolved_agent_id:
            rows = await self.db.query("agents", project_id=project_id, role="scout", group_id=resolved_group_id)
            if not rows:
                return f"Scout group {resolved_group_id} not found. Create the Scout first with create_scout."
            resolved_agent_id = str(rows[0].get("id") or "")

        installed_runtime_name = runtime_name or skill_name

        # 3. Update groups/{group_id}/config.yaml
        group_config_path = proj_dir / "groups" / resolved_group_id / "config.yaml"
        if not group_config_path.exists():
            return f"Group {resolved_group_id} not found. Create the Scout first with create_scout."

        config = _read_yaml(group_config_path)
        installed: list = config.get("installed_skills", [])

        next_installed: list[Any] = []
        replaced = False
        for entry in installed:
            if _normalize_installed_skill_name(entry) == installed_runtime_name:
                replaced = True
                continue
            next_installed.append(entry)

        skill_entry = _build_materialized_skill_entry(
            project_root=proj_dir,
            agent_id=resolved_agent_id,
            runtime_name=installed_runtime_name,
            template_name=skill_name,
            version=resolved_version,
            source=skill_meta.provenance,
            source_dir=skill_dir,
            config_overrides=config_overrides,
            install_mode=install_mode,
        )
        next_installed.append(skill_entry)
        installed = next_installed
        config["installed_skills"] = installed
        _write_yaml(group_config_path, config)

        # 4. Update SCOUTS_REGISTRY.md skill list
        registry_path = proj_dir / "SCOUTS_REGISTRY.md"
        if registry_path.exists():
            text = registry_path.read_text(encoding="utf-8")
            # Find the group entry and update its skills line
            old_line = f"- agent_id: {resolved_agent_id}"
            if old_line in text:
                lines = text.split("\n")
                for i, line in enumerate(lines):
                    if f"- agent_id: {resolved_agent_id}" in line:
                        # Look for the installed_skills line nearby
                        for j in range(i, min(i + 10, len(lines))):
                            if "installed_skills:" in lines[j]:
                                current = lines[j].split(": ", 1)[1] if ": " in lines[j] else "(none)"
                                existing_skills = [
                                    s.strip() for s in current.split(",") if s.strip() and s.strip() != "(none)"
                                ]
                                existing_skills = [name for name in existing_skills if name != installed_runtime_name]
                                existing_skills.append(installed_runtime_name)
                                lines[j] = f"- installed_skills: {', '.join(existing_skills)}"
                                break
                        break
                registry_path.write_text("\n".join(lines), encoding="utf-8")

        # 5. git commit
        _git_commit(
            proj_dir,
            f"feat(skill): install {installed_runtime_name} into group {resolved_group_id}",
        )

        logger.info(
            "keeper_tool.install_skill",
            project_id=project_id,
            group_id=resolved_group_id,
            skill=installed_runtime_name,
        )
        if replaced:
            return (
                f"Skill '{installed_runtime_name}' reinstalled from template '{skill_name}' into group "
                f"{resolved_group_id}. config.yaml updated."
            )
        return (
            f"Skill '{installed_runtime_name}' installed from template '{skill_name}' into group "
            f"{resolved_group_id}. config.yaml updated."
        )


# ---------------------------------------------------------------------------
# install_keeper_skill
# ---------------------------------------------------------------------------


@register_tool
class InstallKeeperSkillTool(Tool):
    """Install a Skill into the Keeper's project configuration."""

    name = "install_keeper_skill"
    description = "Install a Skill into this project's Keeper. Provide the skill name and optional config overrides."

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        self.scope = scope
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "Template skill name as it appears in the skills/ directory",
                },
                "runtime_name": {
                    "type": "string",
                    "description": "Installed runtime name for the local copy. Defaults to skill_name.",
                },
                "version": {
                    "type": "string",
                    "description": "Skill version to pin (e.g. '1.2.0'). Omit to pin the latest available version.",
                },
                "source": {
                    "type": "string",
                    "enum": ["builtin", "project-local"],
                    "description": "Optional skill source. Use 'project-local' for promoted project skills.",
                },
                "config_overrides": {
                    "type": "object",
                    "description": "Optional skill configuration overrides",
                },
                "actor_role": {
                    "type": "string",
                    "enum": ["pm", "admin", "system"],
                    "description": "Actor role requesting the assignment. Defaults to 'pm'.",
                },
                "install_mode": {
                    "type": "string",
                    "enum": ["catalog", "override"],
                    "description": "Use 'override' for auditable installs outside the normal catalog grant set.",
                },
                "override_reason": {
                    "type": "string",
                    "description": "Required when install_mode='override'. Explains why the override was needed.",
                },
            },
            "required": ["skill_name"],
        }

    async def execute(
        self,
        skill_name: str,
        runtime_name: str | None = None,
        version: str | None = None,
        source: str | None = None,
        config_overrides: dict | None = None,
        actor_role: str = "pm",
        install_mode: str = "catalog",
        override_reason: str | None = None,
        **_: Any,
    ) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)
        project_config = _read_yaml(proj_dir / "config.yaml")

        skill_meta = _resolve_installable_skill(
            project_root=proj_dir,
            skill_name=skill_name,
            version=version,
            source=source,
            agent_role="keeper",
        )
        if skill_meta is None:
            return (
                f"Skill '{skill_name}' not found in the skills library. Available skills: check the skills/ directory."
            )

        compatibility_error = _ensure_skill_role_compatible(skill_meta, agent_role="keeper", skill_name=skill_name)
        if compatibility_error is not None:
            return compatibility_error

        policy_error = _assignment_policy_error(
            project_config,
            actor_role=actor_role,
            target_agent_role="keeper",
            skill_name=skill_name,
            mode=install_mode,
            override_reason=override_reason,
        )
        if policy_error is not None:
            return policy_error

        from hive.security.skill_scanner import Severity

        report, skill_dir = _scan_skill_for_install(skill_meta)

        if report.risk_level == Severity.CRITICAL:
            finding_details = "; ".join(f.detail for f in report.findings if f.severity == Severity.CRITICAL)
            logger.warning(
                "keeper_tool.install_keeper_skill.blocked",
                skill=skill_name,
                risk=report.risk_level.value,
                findings=finding_details,
            )
            return (
                f"Skill '{skill_name}' blocked: CRITICAL security risk detected. "
                f"Findings: {finding_details}. "
                "Fix the security issues and try again."
            )

        if report.risk_level == Severity.HIGH:
            logger.warning(
                "keeper_tool.install_keeper_skill.high_risk",
                skill=skill_name,
                risk=report.risk_level.value,
            )
            logger.info("keeper_tool.install_keeper_skill.proceeding_with_warning", skill=skill_name)

        resolved_version = _read_skill_version(skill_dir, skill_name, version) if version else skill_meta.version

        project_config_path = proj_dir / "config.yaml"
        config = _read_yaml(project_config_path)
        keeper_config = config.setdefault("keeper", {})
        installed: list = keeper_config.get("installed_skills", [])
        installed_runtime_name = runtime_name or skill_name

        next_installed: list[Any] = []
        replaced = False
        for entry in installed:
            if _normalize_installed_skill_name(entry) == installed_runtime_name:
                replaced = True
                continue
            next_installed.append(entry)

        skill_entry = _build_materialized_skill_entry(
            project_root=proj_dir,
            agent_id=f"keeper:{project_id}",
            runtime_name=installed_runtime_name,
            template_name=skill_name,
            version=resolved_version,
            source=skill_meta.provenance,
            source_dir=skill_dir,
            config_overrides=config_overrides,
            install_mode=install_mode,
        )
        next_installed.append(skill_entry)
        installed = next_installed
        keeper_config["installed_skills"] = installed
        config["keeper"] = keeper_config
        _write_yaml(project_config_path, config)

        _git_commit(
            proj_dir,
            f"feat(skill): install {installed_runtime_name} into keeper",
        )

        logger.info(
            "keeper_tool.install_keeper_skill",
            project_id=project_id,
            skill=installed_runtime_name,
        )
        if replaced:
            return (
                f"Skill '{installed_runtime_name}' reinstalled from template '{skill_name}' into Keeper "
                f"for project {project_id}. config.yaml updated."
            )
        return (
            f"Skill '{installed_runtime_name}' installed from template '{skill_name}' into Keeper "
            f"for project {project_id}. config.yaml updated."
        )


# ---------------------------------------------------------------------------
# remove_skill
# ---------------------------------------------------------------------------


@register_tool
class RemoveSkillTool(Tool):
    """Remove a Skill from a Scout's group configuration."""

    name = "remove_skill"
    description = "Remove one installed Skill from a Scout (group assistant) configuration."

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        del kwargs
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "group_id": {
                    "type": "string",
                    "description": "Target group chat_id",
                },
                "skill_name": {
                    "type": "string",
                    "description": "Installed skill name to remove",
                },
                "actor_role": {
                    "type": "string",
                    "enum": ["pm", "admin", "system"],
                    "description": "Actor role requesting the assignment change. Defaults to 'pm'.",
                },
                "install_mode": {
                    "type": "string",
                    "enum": ["catalog", "override"],
                    "description": "Use 'override' for auditable removals outside the normal catalog grant set.",
                },
                "override_reason": {
                    "type": "string",
                    "description": "Required when install_mode='override'. Explains why the override was needed.",
                },
            },
            "required": ["group_id", "skill_name"],
        }

    async def execute(
        self,
        skill_name: str,
        group_id: str | None = None,
        target_agent_id: str | None = None,
        actor_role: str = "pm",
        install_mode: str = "catalog",
        override_reason: str | None = None,
        **_: Any,
    ) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)
        project_config = _read_yaml(proj_dir / "config.yaml")

        policy_error = _assignment_policy_error(
            project_config,
            actor_role=actor_role,
            target_agent_role="scout",
            skill_name=skill_name,
            mode=install_mode,
            override_reason=override_reason,
        )
        if policy_error is not None:
            return policy_error

        resolved_group_id = group_id
        resolved_agent_id = target_agent_id
        if resolved_agent_id and not resolved_group_id:
            parts = resolved_agent_id.split(":")
            if len(parts) < 3:
                return f"Invalid scout agent id '{resolved_agent_id}'."
            rows = await self.db.query("groups", id=parts[-1])
            if not rows:
                return f"Scout '{resolved_agent_id}' not found."
            resolved_group_id = str(rows[0].get("chat_id") or "")
        if not resolved_group_id:
            return "group_id or target_agent_id is required for Scout skill removals."
        if not resolved_agent_id:
            rows = await self.db.query("agents", project_id=project_id, role="scout", group_id=resolved_group_id)
            if not rows:
                return f"Scout group {resolved_group_id} not found. Create the Scout first with create_scout."
            resolved_agent_id = str(rows[0].get("id") or "")

        group_config_path = proj_dir / "groups" / resolved_group_id / "config.yaml"
        if not group_config_path.exists():
            return f"Group {resolved_group_id} not found. Create the Scout first with create_scout."

        config = _read_yaml(group_config_path)
        installed: list = config.get("installed_skills", [])
        retained: list[Any] = []
        removed = False
        local_runtime_name: str | None = None
        for entry in installed:
            name = entry["name"] if isinstance(entry, dict) else entry
            if name == skill_name:
                removed = True
                if isinstance(entry, dict):
                    local_runtime_name = entry.get("name") if isinstance(entry.get("name"), str) else None
                continue
            retained.append(entry)

        if not removed:
            return f"Skill '{skill_name}' is not installed in group {resolved_group_id}."

        config["installed_skills"] = retained
        _write_yaml(group_config_path, config)
        remove_materialized_skill_copy(
            project_root=proj_dir,
            agent_id=resolved_agent_id,
            runtime_name=local_runtime_name or skill_name,
        )

        registry_path = proj_dir / "SCOUTS_REGISTRY.md"
        if registry_path.exists():
            text = registry_path.read_text(encoding="utf-8")
            lines = text.split("\n")
            for i, line in enumerate(lines):
                if f"- agent_id: {resolved_agent_id}" not in line:
                    continue
                for j in range(i, min(i + 10, len(lines))):
                    if "installed_skills:" not in lines[j]:
                        continue
                    current = lines[j].split(": ", 1)[1] if ": " in lines[j] else "(none)"
                    existing_skills = [
                        item.strip()
                        for item in current.split(",")
                        if item.strip() and item.strip() != "(none)" and item.strip() != skill_name
                    ]
                    rendered = ", ".join(existing_skills) if existing_skills else "(none)"
                    lines[j] = f"- installed_skills: {rendered}"
                    break
                break
            registry_path.write_text("\n".join(lines), encoding="utf-8")

        _git_commit(
            proj_dir,
            f"feat(skill): remove {skill_name} from group {resolved_group_id}",
        )

        logger.info(
            "keeper_tool.remove_skill",
            project_id=project_id,
            group_id=resolved_group_id,
            skill=skill_name,
        )
        return f"Skill '{skill_name}' removed from group {resolved_group_id}. config.yaml updated."


# ---------------------------------------------------------------------------
# remove_keeper_skill
# ---------------------------------------------------------------------------


@register_tool
class RemoveKeeperSkillTool(Tool):
    """Remove a Skill from the Keeper's project configuration."""

    name = "remove_keeper_skill"
    description = "Remove one installed Skill from this project's Keeper configuration."

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        self.scope = scope
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "Installed Keeper skill name to remove",
                },
                "actor_role": {
                    "type": "string",
                    "enum": ["pm", "admin", "system"],
                    "description": "Actor role requesting the assignment change. Defaults to 'pm'.",
                },
                "install_mode": {
                    "type": "string",
                    "enum": ["catalog", "override"],
                    "description": "Use 'override' for auditable removals outside the normal catalog grant set.",
                },
                "override_reason": {
                    "type": "string",
                    "description": "Required when install_mode='override'. Explains why the override was needed.",
                },
            },
            "required": ["skill_name"],
        }

    async def execute(
        self,
        skill_name: str,
        actor_role: str = "pm",
        install_mode: str = "catalog",
        override_reason: str | None = None,
        **_: Any,
    ) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)
        project_config_path = proj_dir / "config.yaml"
        config = _read_yaml(project_config_path)

        policy_error = _assignment_policy_error(
            config,
            actor_role=actor_role,
            target_agent_role="keeper",
            skill_name=skill_name,
            mode=install_mode,
            override_reason=override_reason,
        )
        if policy_error is not None:
            return policy_error

        keeper_config = config.setdefault("keeper", {})
        installed: list = keeper_config.get("installed_skills", [])
        retained: list[Any] = []
        removed = False
        local_runtime_name: str | None = None
        for entry in installed:
            name = entry["name"] if isinstance(entry, dict) else entry
            if name == skill_name:
                removed = True
                if isinstance(entry, dict):
                    local_runtime_name = entry.get("name") if isinstance(entry.get("name"), str) else None
                continue
            retained.append(entry)

        if not removed:
            return f"Skill '{skill_name}' is not installed in Keeper for project {project_id}."

        keeper_config["installed_skills"] = retained
        config["keeper"] = keeper_config
        _write_yaml(project_config_path, config)
        remove_materialized_skill_copy(
            project_root=proj_dir,
            agent_id=f"keeper:{project_id}",
            runtime_name=local_runtime_name or skill_name,
        )

        _git_commit(
            proj_dir,
            f"feat(skill): remove keeper skill {skill_name}",
        )

        logger.info(
            "keeper_tool.remove_keeper_skill",
            project_id=project_id,
            skill=skill_name,
        )
        return f"Skill '{skill_name}' removed from Keeper for project {project_id}. config.yaml updated."


# ---------------------------------------------------------------------------
# upsert_draft
# ---------------------------------------------------------------------------


@register_tool
class UpsertDraftTool(Tool):
    """Create or update one project-local skill draft."""

    name = "upsert_draft"
    description = (
        "Create or update one project-local skill draft inside the current project workspace. "
        "Use this for safe draft iteration before evaluation and promotion."
    )

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        del kwargs
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "Draft skill name.",
                },
                "skill_markdown": {
                    "type": "string",
                    "description": "Full SKILL.md content with frontmatter.",
                },
                "script_content": {
                    "type": "string",
                    "description": "Python script content for scripts/run.py.",
                },
            },
            "required": ["skill_name", "skill_markdown", "script_content"],
        }

    async def execute(
        self,
        skill_name: str,
        skill_markdown: str,
        script_content: str,
        **_: Any,
    ) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)
        draft = ProjectSkillEvolutionService(proj_dir).upsert_draft(
            skill_name=skill_name,
            skill_markdown=skill_markdown,
            script_content=script_content,
        )
        _git_commit(
            proj_dir,
            f"feat(skill): update draft {skill_name}",
        )
        logger.info(
            "keeper_tool.upsert_draft",
            project_id=project_id,
            skill=skill_name,
            draft_path=draft.draft_path,
        )
        return (
            f"Draft skill '{skill_name}' saved at {draft.draft_path}. "
            "This step is safe to automate; evaluate it before promotion."
        )


# ---------------------------------------------------------------------------
# evaluate_draft
# ---------------------------------------------------------------------------


@register_tool
class EvaluateDraftTool(Tool):
    """Evaluate one project-local skill draft."""

    name = "evaluate_draft"
    description = (
        "Evaluate one project-local skill draft with the governed security scan. "
        "This is safe to automate and writes an auditable evaluation report."
    )

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        del kwargs
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "Draft skill name.",
                },
            },
            "required": ["skill_name"],
        }

    async def execute(self, skill_name: str, **_: Any) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)
        try:
            evaluation = ProjectSkillEvolutionService(proj_dir).evaluate_draft(skill_name)
        except ProjectSkillDraftNotFoundError as exc:
            return str(exc)

        _git_commit(
            proj_dir,
            f"chore(skill): evaluate draft {skill_name}",
        )
        logger.info(
            "keeper_tool.evaluate_draft",
            project_id=project_id,
            skill=skill_name,
            risk_level=evaluation.risk_level,
            promotion_ready=evaluation.promotion_ready,
        )
        return (
            f"Draft skill '{skill_name}' evaluated. "
            f"Status: {evaluation.status}. Risk: {evaluation.risk_level}. "
            f"Promotion ready: {str(evaluation.promotion_ready).lower()}."
        )


# ---------------------------------------------------------------------------
# promote_draft
# ---------------------------------------------------------------------------


@register_tool
class PromoteDraftTool(Tool):
    """Promote one evaluated project-local skill draft."""

    name = "promote_draft"
    description = (
        "Promote one passing project-local skill draft into the promoted skill slot. "
        "Only call this after a ready evaluation; stale or blocked drafts are rejected."
    )

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        self.scope = scope
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "Draft skill name.",
                },
            },
            "required": ["skill_name"],
        }

    async def execute(self, skill_name: str, **_: Any) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)
        try:
            promotion = ProjectSkillEvolutionService(proj_dir).promote_draft(skill_name)
        except (ProjectSkillDraftNotFoundError, ProjectSkillPromotionConflictError) as exc:
            return str(exc)

        _git_commit(
            proj_dir,
            f"feat(skill): promote draft {skill_name}",
        )
        logger.info(
            "keeper_tool.promote_draft",
            project_id=project_id,
            skill=skill_name,
            promoted_path=promotion.promoted_path,
            risk_level=promotion.risk_level,
        )
        return (
            f"Draft skill '{skill_name}' promoted to {promotion.promoted_path}. Evaluated risk: {promotion.risk_level}."
        )


# ---------------------------------------------------------------------------
# propose_installed_skill_edit
# ---------------------------------------------------------------------------


@register_tool
class ProposeInstalledSkillEditTool(Tool):
    """Persist one reviewable change proposal for an installed local skill copy."""

    name = "propose_installed_skill_edit"
    description = (
        "Evaluate a proposed edit for one installed agent-local skill copy, then persist a PM-reviewable "
        "change proposal that can later be applied through approve_change."
    )

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "target_agent_id": {
                    "type": "string",
                    "description": "Concrete Keeper or Scout agent_id that owns the installed local copy.",
                },
                "skill_name": {
                    "type": "string",
                    "description": "Installed runtime skill name on the target agent.",
                },
                "skill_markdown": {
                    "type": "string",
                    "description": "Full proposed SKILL.md content for the installed local copy.",
                },
                "script_content": {
                    "type": "string",
                    "description": "Full proposed scripts/run.py content for the installed local copy.",
                },
                "description": {
                    "type": "string",
                    "description": "Optional PM-facing summary for why this installed local copy should change.",
                },
            },
            "required": ["target_agent_id", "skill_name", "skill_markdown", "script_content"],
        }

    async def execute(
        self,
        target_agent_id: str,
        skill_name: str,
        skill_markdown: str,
        script_content: str,
        description: str | None = None,
        **_: Any,
    ) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)
        service = ProjectInstalledSkillEvolutionService(proj_dir)
        try:
            evaluation = service.evaluate_installed_edit(
                target_agent_id=target_agent_id,
                skill_name=skill_name,
                skill_markdown=skill_markdown,
                script_content=script_content,
            )
        except (
            ProjectInstalledSkillEditConflictError,
            ProjectInstalledSkillNotFoundError,
            ValueError,
        ) as exc:
            return str(exc)

        proposal_description = description or (
            f"Update installed local copy for skill '{skill_name}' on target agent '{target_agent_id}'."
        )
        shadow_test_result = {
            "passed": evaluation.ready_to_apply,
            "report": (
                f"Installed local-copy edit evaluation returned risk {evaluation.risk_level} "
                f"for {skill_name!r} on {target_agent_id!r}."
            ),
            "confidence": 1.0 if evaluation.ready_to_apply else 0.0,
        }
        metadata = {
            "project_id": project_id,
            "target_agent_id": evaluation.target.target_agent_id,
            "target_agent_role": evaluation.target.target_agent_role,
            "group_id": evaluation.target.group_id,
            "skill_name": evaluation.target.skill_name,
            "template_name": evaluation.target.template_name,
            "version": evaluation.target.version,
            "source": evaluation.target.source,
            "local_path": evaluation.target.local_path,
            "local_state": evaluation.target.local_state,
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
        inserted = await self.db.insert(
            "agent_changes",
            agent_id=self.scope.agent_id,
            change_type="skill_update",
            description=proposal_description,
            diff_content=json.dumps(
                {
                    "event_type": "installed_skill_edit_proposal",
                    "target_agent_id": evaluation.target.target_agent_id,
                    "skill_name": evaluation.target.skill_name,
                    "template_name": evaluation.target.template_name,
                    "local_path": evaluation.target.local_path,
                    "risk_level": evaluation.risk_level,
                    "ready_to_apply": evaluation.ready_to_apply,
                },
                ensure_ascii=False,
                sort_keys=True,
            )[:2000],
            triggered_by="keeper",
            status="pending",
            proposal_risk_level=evaluation.risk_level.lower(),
            proposal_auto_apply=False,
            proposal_application_safe=evaluation.ready_to_apply,
            proposal_metadata=metadata,
            shadow_test_result=shadow_test_result,
        )
        change_id = inserted.get("id")
        logger.info(
            "keeper_tool.propose_installed_skill_edit",
            project_id=project_id,
            target_agent_id=target_agent_id,
            skill=skill_name,
            change_id=change_id,
            risk_level=evaluation.risk_level,
            ready_to_apply=evaluation.ready_to_apply,
        )
        return (
            f"Persisted change #{change_id} for PM review. "
            f"Installed local copy '{skill_name}' on '{target_agent_id}' evaluated at risk "
            f"{evaluation.risk_level}. Ready to apply: {str(evaluation.ready_to_apply).lower()}."
        )


# ---------------------------------------------------------------------------
# upgrade_skill
# ---------------------------------------------------------------------------


@register_tool
class UpgradeSkillTool(Tool):
    """Upgrade a Skill's pinned version in a Scout's group configuration."""

    name = "upgrade_skill"
    description = (
        "Upgrade a Skill to a new version in a Scout's group configuration. "
        "Updates the pinned version in config.yaml without touching the skill config."
    )

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        del kwargs
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "group_id": {
                    "type": "string",
                    "description": "Target group chat_id",
                },
                "target_agent_id": {
                    "type": "string",
                    "description": "Concrete Scout agent_id. Preferred over group_id when available.",
                },
                "skill_name": {
                    "type": "string",
                    "description": "Installed runtime skill name to upgrade",
                },
                "target_version": {
                    "type": "string",
                    "description": "New semver version string (e.g. '2.0.0')",
                },
                "actor_role": {
                    "type": "string",
                    "enum": ["pm", "admin", "system"],
                    "description": "Actor role requesting the assignment change. Defaults to 'pm'.",
                },
                "install_mode": {
                    "type": "string",
                    "enum": ["catalog", "override"],
                    "description": "Use 'override' for auditable upgrades outside the normal catalog grant set.",
                },
                "override_reason": {
                    "type": "string",
                    "description": "Required when install_mode='override'. Explains why the override was needed.",
                },
            },
            "required": ["skill_name", "target_version"],
        }

    async def execute(
        self,
        skill_name: str,
        target_version: str,
        group_id: str | None = None,
        target_agent_id: str | None = None,
        actor_role: str = "pm",
        install_mode: str = "catalog",
        override_reason: str | None = None,
        **_: Any,
    ) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)
        project_config = _read_yaml(proj_dir / "config.yaml")

        policy_error = _assignment_policy_error(
            project_config,
            actor_role=actor_role,
            target_agent_role="scout",
            skill_name=skill_name,
            mode=install_mode,
            override_reason=override_reason,
        )
        if policy_error is not None:
            return policy_error

        resolved_group_id = group_id
        resolved_agent_id = target_agent_id
        if resolved_agent_id and not resolved_group_id:
            parts = resolved_agent_id.split(":")
            if len(parts) < 3:
                return f"Invalid scout agent id '{resolved_agent_id}'."
            rows = await self.db.query("groups", id=parts[-1])
            if not rows:
                return f"Scout '{resolved_agent_id}' not found."
            resolved_group_id = str(rows[0].get("chat_id") or "")
        if not resolved_group_id:
            return "group_id or target_agent_id is required for Scout skill upgrades."
        if not resolved_agent_id:
            rows = await self.db.query("agents", project_id=project_id, role="scout", group_id=resolved_group_id)
            if not rows:
                return f"Scout group {resolved_group_id} not found. Create the Scout first with create_scout."
            resolved_agent_id = str(rows[0].get("id") or "")

        group_config_path = proj_dir / "groups" / resolved_group_id / "config.yaml"
        if not group_config_path.exists():
            return f"Group {resolved_group_id} not found. Create the Scout first with create_scout."

        config = _read_yaml(group_config_path)
        installed: list = config.get("installed_skills", [])

        updated = False
        for i, entry in enumerate(installed):
            name = entry["name"] if isinstance(entry, dict) else entry
            if name == skill_name:
                template_name = str(entry.get("template_name") or skill_name) if isinstance(entry, dict) else skill_name
                raw_source = entry.get("source") if isinstance(entry, dict) else None
                source = raw_source if raw_source in {"builtin", "project-local"} else None
                config_overrides = (
                    entry.get("config") if isinstance(entry, dict) and isinstance(entry.get("config"), dict) else None
                )
                skill_meta = _resolve_installable_skill(
                    project_root=proj_dir,
                    skill_name=template_name,
                    version=target_version,
                    source=source,
                    agent_role="scout",
                )
                if skill_meta is None:
                    return f"Skill template '{template_name}' version {target_version} not found."
                compatibility_error = _ensure_skill_role_compatible(
                    skill_meta,
                    agent_role="scout",
                    skill_name=template_name,
                )
                if compatibility_error is not None:
                    return compatibility_error
                resolved_version = _read_skill_version(
                    skill_meta.script_path.parent.parent,
                    template_name,
                    target_version,
                )
                installed[i] = _build_materialized_skill_entry(
                    project_root=proj_dir,
                    agent_id=resolved_agent_id,
                    runtime_name=skill_name,
                    template_name=template_name,
                    version=resolved_version,
                    source=skill_meta.provenance,
                    source_dir=skill_meta.script_path.parent.parent,
                    config_overrides=config_overrides,
                    install_mode=install_mode,
                )
                updated = True
                break

        if not updated:
            return f"Skill '{skill_name}' is not installed in group {resolved_group_id}. Install it first."

        config["installed_skills"] = installed
        _write_yaml(group_config_path, config)

        _git_commit(
            proj_dir,
            f"feat(skill): upgrade {skill_name} to {target_version} in group {resolved_group_id}",
        )

        logger.info(
            "keeper_tool.upgrade_skill",
            project_id=project_id,
            group_id=resolved_group_id,
            skill=skill_name,
            version=target_version,
        )
        return f"Skill '{skill_name}' upgraded to version {target_version} in group {resolved_group_id}."


# ---------------------------------------------------------------------------
# upgrade_keeper_skill
# ---------------------------------------------------------------------------


@register_tool
class UpgradeKeeperSkillTool(Tool):
    """Upgrade a Skill's pinned version in the Keeper's project configuration."""

    name = "upgrade_keeper_skill"
    description = (
        "Upgrade a Skill to a new version in this project's Keeper configuration. "
        "Updates the pinned version in config.yaml without touching the skill config."
    )

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        self.scope = scope
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "Name of the installed Keeper skill to upgrade",
                },
                "target_version": {
                    "type": "string",
                    "description": "New semver version string (e.g. '2.0.0')",
                },
                "actor_role": {
                    "type": "string",
                    "enum": ["pm", "admin", "system"],
                    "description": "Actor role requesting the assignment change. Defaults to 'pm'.",
                },
                "install_mode": {
                    "type": "string",
                    "enum": ["catalog", "override"],
                    "description": "Use 'override' for auditable upgrades outside the normal catalog grant set.",
                },
                "override_reason": {
                    "type": "string",
                    "description": "Required when install_mode='override'. Explains why the override was needed.",
                },
            },
            "required": ["skill_name", "target_version"],
        }

    async def execute(
        self,
        skill_name: str,
        target_version: str,
        actor_role: str = "pm",
        install_mode: str = "catalog",
        override_reason: str | None = None,
        **_: Any,
    ) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)

        project_config_path = proj_dir / "config.yaml"
        config = _read_yaml(project_config_path)
        policy_error = _assignment_policy_error(
            config,
            actor_role=actor_role,
            target_agent_role="keeper",
            skill_name=skill_name,
            mode=install_mode,
            override_reason=override_reason,
        )
        if policy_error is not None:
            return policy_error
        keeper_config = config.setdefault("keeper", {})
        installed: list = keeper_config.get("installed_skills", [])

        updated = False
        for i, entry in enumerate(installed):
            name = entry["name"] if isinstance(entry, dict) else entry
            if name == skill_name:
                template_name = str(entry.get("template_name") or skill_name) if isinstance(entry, dict) else skill_name
                raw_source = entry.get("source") if isinstance(entry, dict) else None
                source = raw_source if raw_source in {"builtin", "project-local"} else None
                config_overrides = (
                    entry.get("config") if isinstance(entry, dict) and isinstance(entry.get("config"), dict) else None
                )
                skill_meta = _resolve_installable_skill(
                    project_root=proj_dir,
                    skill_name=template_name,
                    version=target_version,
                    source=source,
                    agent_role="keeper",
                )
                if skill_meta is None:
                    return f"Skill template '{template_name}' version {target_version} not found."
                compatibility_error = _ensure_skill_role_compatible(
                    skill_meta,
                    agent_role="keeper",
                    skill_name=template_name,
                )
                if compatibility_error is not None:
                    return compatibility_error
                resolved_version = _read_skill_version(
                    skill_meta.script_path.parent.parent,
                    template_name,
                    target_version,
                )
                installed[i] = _build_materialized_skill_entry(
                    project_root=proj_dir,
                    agent_id=f"keeper:{project_id}",
                    runtime_name=skill_name,
                    template_name=template_name,
                    version=resolved_version,
                    source=skill_meta.provenance,
                    source_dir=skill_meta.script_path.parent.parent,
                    config_overrides=config_overrides,
                    install_mode=install_mode,
                )
                updated = True
                break

        if not updated:
            return f"Skill '{skill_name}' is not installed in Keeper for project {project_id}. Install it first."

        keeper_config["installed_skills"] = installed
        config["keeper"] = keeper_config
        _write_yaml(project_config_path, config)

        _git_commit(
            proj_dir,
            f"feat(skill): upgrade keeper skill {skill_name} to {target_version}",
        )

        logger.info(
            "keeper_tool.upgrade_keeper_skill",
            project_id=project_id,
            skill=skill_name,
            version=target_version,
        )
        return f"Skill '{skill_name}' upgraded to version {target_version} in Keeper for project {project_id}."


# ---------------------------------------------------------------------------
# run_keeper_skill
# ---------------------------------------------------------------------------


@register_tool
class RunKeeperSkillTool(Tool):
    """Execute one installed Keeper skill and return its result."""

    name = "run_keeper_skill"
    description = (
        "Execute an installed Skill for Keeper workflows. "
        "Use this only for skills that are explicitly installed for this project's Keeper."
    )

    def __init__(
        self,
        scope,
        pipeline=None,
        runtime_event_sink=None,
        installed_skills=None,
        workspace: Path | None = None,
        **kwargs,
    ):
        from hive.skills.assignments import normalize_skill_assignments

        self.scope = scope
        self._pipeline = pipeline
        self._runtime_event_sink = runtime_event_sink
        self._installed_skills = normalize_skill_assignments(installed_skills)
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "Name of the installed Keeper skill to execute",
                },
                "input_data": {
                    "type": "object",
                    "description": "Input data passed to the skill (task payload, context, config)",
                },
            },
            "required": ["skill_name", "input_data"],
        }

    async def execute(self, skill_name: str, input_data: dict, tool_use_id: str | None = None, **_: Any) -> str:
        from hive.skills.assignments import find_skill_assignment, merge_assignment_input

        assignment = find_skill_assignment(self._installed_skills, skill_name)
        if assignment is None:
            return (
                f"Policy denied: skill '{skill_name}' is not installed for this Keeper. "
                "Install it for Keeper before running."
            )

        effective_input = merge_assignment_input(assignment, input_data)
        project_root = self._workspace / self.scope.project_id
        if self._pipeline is None:
            from hive.skills.pipeline import SkillPipeline

            self._pipeline = SkillPipeline(
                registry=SkillRegistry.for_project(project_root),
                event_sink=self._runtime_event_sink,
            )
        elif hasattr(self._pipeline, "bind_event_sink"):
            self._pipeline.bind_event_sink(self._runtime_event_sink)

        result = await self._pipeline.run_skill(
            skill_name=assignment.effective_template_name if assignment.local_path else skill_name,
            input_data=effective_input,
            scope=self.scope,
            tool_use_id=tool_use_id,
            version=assignment.version,
            provenance=assignment.source,
            skill_path=str(project_root / assignment.local_path) if assignment.local_path else None,
        )
        return json.dumps(result, ensure_ascii=False)


# ---------------------------------------------------------------------------
# deploy_pipeline
# ---------------------------------------------------------------------------


@register_tool
class DeployPipelineTool(Tool):
    """Deploy or update one pipeline for this project."""

    name = "deploy_pipeline"
    description = (
        "Deploy or update the project's background pipeline. "
        "Provide pipeline name, cron schedule, and processing steps."
    )

    def __init__(self, scope, deployment_plugin=None, workspace: Path | None = None, **kwargs):
        self.scope = scope
        self._deployment = deployment_plugin
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "pipeline_name": {
                    "type": "string",
                    "description": "Pipeline name (e.g. 'hourly-classify')",
                },
                "schedule": {
                    "type": "string",
                    "description": "Cron expression (e.g. '0 * * * *' for hourly)",
                },
                "steps": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Ordered list of pipeline step names",
                },
            },
            "required": ["pipeline_name", "schedule", "steps"],
        }

    async def execute(
        self,
        pipeline_name: str,
        schedule: str,
        steps: list[str],
        **_: Any,
    ) -> str:
        project_id = self.scope.project_id
        config = {
            "pipeline_name": pipeline_name,
            "schedule": schedule,
            "steps": steps,
        }

        if self._deployment:
            status = await self._deployment.deploy_pipeline(project_id, config)
        else:
            # No plugin injected: write config only
            proj_dir = _project_dir(project_id, self._workspace)
            pipeline_dir = proj_dir / "pipeline"
            pipeline_dir.mkdir(parents=True, exist_ok=True)
            _write_yaml(pipeline_dir / "pipeline.yaml", config)
            status = f"Pipeline config written to projects/{project_id}/pipeline/pipeline.yaml."

        # Update SCOUTS_REGISTRY.md pipeline section
        proj_dir = _project_dir(project_id, self._workspace)
        registry_path = proj_dir / "SCOUTS_REGISTRY.md"
        if registry_path.exists():
            text = registry_path.read_text(encoding="utf-8")
            pipeline_section = (
                f"\n## Pipeline\n"
                f"- pipeline_name: {pipeline_name}\n"
                f"- schedule: {schedule}\n"
                f"- steps: {' → '.join(steps)}\n"
                f"- deployed_at: {datetime.now(UTC).date().isoformat()}\n"
                f"- status: running\n"
            )
            # Replace existing pipeline section or append
            if "## Pipeline" in text:
                import re

                text = re.sub(
                    r"## Pipeline.*?(?=\n## |\Z)",
                    pipeline_section.lstrip(),
                    text,
                    flags=re.DOTALL,
                )
            else:
                text += pipeline_section
            registry_path.write_text(text, encoding="utf-8")

        _git_commit(
            proj_dir,
            f"feat(pipeline): deploy pipeline {pipeline_name} (schedule: {schedule})",
        )

        logger.info(
            "keeper_tool.deploy_pipeline",
            project_id=project_id,
            pipeline=pipeline_name,
        )
        return status


# ---------------------------------------------------------------------------
# update_config
# ---------------------------------------------------------------------------


@register_tool
class UpdateConfigTool(Tool):
    """Update a project's config.yaml and commit the change."""

    name = "update_config"
    description = (
        "Update the project configuration (config.yaml). Provide the config key path (dot-separated) and the new value."
    )

    def __init__(self, scope, workspace: Path | None = None, **kwargs):
        self.scope = scope
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "key_path": {
                    "type": "string",
                    "description": "Dot-separated path to the config key (e.g. 'business_config.alert.enabled')",
                },
                "value": {
                    "description": "New value to set (any JSON type)",
                },
                "reason": {
                    "type": "string",
                    "description": "Why this change is being made (used for git commit message)",
                },
            },
            "required": ["key_path", "value", "reason"],
        }

    async def execute(
        self,
        key_path: str,
        value: Any,
        reason: str,
        **_: Any,
    ) -> str:
        project_id = self.scope.project_id
        proj_dir = _project_dir(project_id, self._workspace)
        config_path = proj_dir / "config.yaml"

        if not config_path.exists():
            return f"config.yaml not found for project {project_id}."

        config = _read_yaml(config_path)

        # Navigate to the target key
        keys = key_path.split(".")
        node = config
        for key in keys[:-1]:
            if key not in node or not isinstance(node[key], dict):
                node[key] = {}
            node = node[key]

        old_value = node.get(keys[-1], "<not set>")
        node[keys[-1]] = value
        _write_yaml(config_path, config)

        commit_hash = _git_commit(
            proj_dir,
            f"config: {key_path} changed — {reason}",
        )

        logger.info(
            "keeper_tool.update_config",
            project_id=project_id,
            key=key_path,
            old=str(old_value)[:80],
            new=str(value)[:80],
        )
        return (
            f"Config updated: {key_path} = {value!r} (was: {old_value!r}). "
            f"Committed{f' ({commit_hash})' if commit_hash else ''}. Reason: {reason}"
        )


# ---------------------------------------------------------------------------
# approve_change
# ---------------------------------------------------------------------------


@register_tool
class ApproveChangeTool(Tool):
    """Approve or reject a pending ChangeProposal."""

    name = "approve_change"
    description = (
        "Approve or reject a pending change proposal. Approval applies the governed side effect "
        "and records whether it succeeded or failed."
    )

    def __init__(self, scope, session_factory=None, workspace: Path | None = None, **kwargs):
        self.scope = scope
        self._review_service = GovernedChangeService(
            project_id=scope.project_id,
            session_factory=session_factory,
            workspace=workspace,
            scope=scope,
        )
        # Preserve direct access for tests that assert session_factory wiring on ScopedDB.
        self.db = self._review_service.db

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "change_id": {
                    "type": "integer",
                    "description": "ID of the change record in agent_changes table",
                },
                "approved": {
                    "type": "boolean",
                    "description": "True to apply the change, False to reject",
                },
                "comment": {
                    "type": "string",
                    "description": "Optional PM comment on the decision",
                },
            },
            "required": ["change_id", "approved"],
        }

    async def execute(
        self,
        change_id: int,
        approved: bool,
        comment: str = "",
        **_: Any,
    ) -> str:
        try:
            result = await self._review_service.review_change(
                change_id=change_id,
                approved=approved,
                approved_by=self.scope.agent_id,
                comment=comment or None,
            )
        except Exception as exc:
            return f"Failed to update change {change_id}: {exc}"
        logger.info(
            "keeper_tool.approve_change",
            project_id=self.scope.project_id,
            change_id=change_id,
            approved=approved,
        )
        return result.message


# ---------------------------------------------------------------------------
# propose_signal_changes
# ---------------------------------------------------------------------------


@register_tool
class ProposeSignalChangesTool(Tool):
    """Analyze unprocessed signals, persist proposals, and mark the batch processed."""

    name = "propose_signal_changes"
    description = (
        "Analyze the current project's signal batch with the evolution plugin, "
        "persist reviewable change proposals, and mark the processed signal rows."
    )

    def __init__(self, scope, session_factory=None, evolution_plugin=None, **kwargs):
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)
        self._evolution = evolution_plugin

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of unprocessed signal rows to analyze (default 20).",
                    "default": 20,
                },
                "signal_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Optional explicit signal IDs to analyze instead of the next unprocessed batch.",
                },
            },
        }

    async def execute(
        self,
        limit: int = 20,
        signal_ids: list[int] | None = None,
        **_: Any,
    ) -> str:
        signal_rows = await self._load_signal_batch(limit=limit, signal_ids=signal_ids)
        if not signal_rows:
            return "No signals available for proposal analysis."
        if self._evolution is None:
            return (
                "No evolution plugin configured for this project. "
                "Configure governance.evolution.plugin or inject a project-specific evolution plugin."
            )

        proposals = await self._evolution.on_signal_event(self.scope.project_id, signal_rows)
        pending_signatures = await self._pending_proposal_signatures()

        persisted_ids: list[int] = []
        duplicate_count = 0
        for proposal in proposals:
            shadow_test_result = await self._run_shadow_test(proposal)
            metadata = dict(proposal.metadata)
            source_signal_ids = [int(row["id"]) for row in signal_rows if row.get("id") is not None]
            metadata["source_signal_ids"] = source_signal_ids
            batch_signature = _proposal_batch_signature(
                self.scope.project_id,
                source_signal_ids,
                proposal,
            )
            metadata["batch_signature"] = batch_signature
            if batch_signature in pending_signatures:
                duplicate_count += 1
                continue

            inserted = await self.db.insert(
                "agent_changes",
                agent_id=self.scope.agent_id,
                change_type=proposal.change_type,
                description=proposal.description,
                diff_content=proposal.diff_content,
                triggered_by="keeper",
                status="pending",
                proposal_risk_level=proposal.risk_level,
                proposal_auto_apply=proposal.auto_apply,
                proposal_application_safe=_proposal_is_application_safe(
                    proposal,
                    shadow_test_result,
                ),
                proposal_metadata=metadata,
                shadow_test_result=shadow_test_result,
            )
            persisted_ids.append(int(inserted["id"]))
            pending_signatures.add(batch_signature)

        processed_at = datetime.now(UTC)
        for row in signal_rows:
            if row.get("id") is None:
                continue
            await self.db.update_one(
                "signal_queue",
                row["id"],
                processed=True,
                processed_at=processed_at,
            )

        if not persisted_ids:
            if duplicate_count > 0:
                return (
                    f"Signal batch analyzed and marked processed, but all {duplicate_count} "
                    "matching proposals already existed."
                )
            return f"Processed {len(signal_rows)} signal items. No change proposals were generated."

        summaries = [f"- Change #{proposal_id} persisted for PM review." for proposal_id in persisted_ids]
        duplicate_suffix = f" Skipped {duplicate_count} duplicate proposal(s)." if duplicate_count else ""
        return (
            f"Processed {len(signal_rows)} signal items and persisted "
            f"{len(persisted_ids)} proposal(s) for PM review.{duplicate_suffix}\n" + "\n".join(summaries)
        )

    async def _load_signal_batch(
        self,
        *,
        limit: int,
        signal_ids: list[int] | None,
    ) -> list[dict[str, Any]]:
        if signal_ids:
            signal_id_set = {int(item) for item in signal_ids}
            rows = await self.db.query("signal_queue")
            selected = [row for row in rows if row.get("id") in signal_id_set]
            return selected[:limit]

        rows = await self.db.query("signal_queue", processed=False)
        rows.sort(key=lambda row: str(row.get("created_at") or ""))
        return rows[:limit]

    async def _pending_proposal_signatures(self) -> set[str]:
        rows = await self.db.query("agent_changes")
        signatures: set[str] = set()
        for row in rows:
            metadata = row.get("proposal_metadata")
            if not isinstance(metadata, dict):
                continue
            signature = metadata.get("batch_signature")
            if isinstance(signature, str) and row.get("status") == "pending":
                signatures.add(signature)
        return signatures

    async def _run_shadow_test(self, proposal: ChangeProposal) -> dict[str, Any] | None:
        evolution = self._evolution
        if evolution is None:
            return None
        try:
            result = await evolution.run_shadow_test(self.scope.project_id, proposal)
        except Exception as exc:  # pragma: no cover - defensive guard for plugin failures
            logger.warning(
                "keeper_tool.propose_signal_changes.shadow_test_failed",
                project_id=self.scope.project_id,
                error=str(exc),
            )
            return _proposal_shadow_test_payload(exc)

        return result if isinstance(result, dict) else None


# ---------------------------------------------------------------------------
# query_data
# ---------------------------------------------------------------------------


@register_tool
class QueryDataTool(Tool):
    """Query aggregated project data from the database."""

    name = "query_data"
    description = (
        "Query project statistics from the database. "
        "Supported queries: signal_count, unprocessed_signals, recent_changes."
    )

    @classmethod
    def is_concurrency_safe(cls, arguments: dict) -> bool:
        return True

    def __init__(self, scope, session_factory=None, **kwargs):
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query_type": {
                    "type": "string",
                    "enum": ["signal_count", "unprocessed_signals", "recent_changes"],
                    "description": "Type of query to run",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of records to return (default 20)",
                    "default": 20,
                },
            },
            "required": ["query_type"],
        }

    async def execute(self, query_type: str, limit: int = 20, **_: Any) -> str:
        if query_type == "signal_count":
            rows = await self.db.query("signal_queue")
            total = len(rows)
            unprocessed = sum(1 for r in rows if not r.get("processed"))
            return f"Total signals: {total}. Unprocessed: {unprocessed}."

        if query_type == "unprocessed_signals":
            rows = await self.db.query("signal_queue", processed=False)
            if not rows:
                return "No unprocessed signals."
            items = "\n".join(f"- [{r.get('created_at', '?')}] {r.get('raw_content', '')[:100]}" for r in rows[:limit])
            return f"Unprocessed signals ({len(rows)} total):\n{items}"

        if query_type == "recent_changes":
            rows = await self.db.query("agent_changes")
            if not rows:
                return "No changes recorded."
            items = "\n".join(
                f"- [{r.get('created_at', '?')}] {r.get('change_type')}: {r.get('description', '')[:80]}"
                for r in rows[:limit]
            )
            return f"Recent changes ({len(rows)} total):\n{items}"

        return f"Unknown query_type: {query_type!r}"


# ---------------------------------------------------------------------------
# get_pipeline_status
# ---------------------------------------------------------------------------


@register_tool
class GetPipelineStatusTool(Tool):
    """Check the runtime status of pipelines."""

    name = "get_pipeline_status"
    description = "Get the current status of deployed pipelines for this project."

    def __init__(self, scope, deployment_plugin=None, **kwargs):
        self.scope = scope
        self._deployment = deployment_plugin

    def parameters_schema(self) -> dict:
        return {"type": "object", "properties": {}}

    async def execute(self, **_: Any) -> str:
        if self._deployment is None:
            return "No deployment plugin configured. Cannot check pipeline status."

        status = await self._deployment.get_pipeline_status(self.scope.project_id)
        workloads = status.get("workloads") or status.get("containers", [])
        if not workloads:
            return "No deployed pipelines found for this project."

        lines = [f"Pipeline status for project '{self.scope.project_id}':"]
        for workload in workloads:
            kind = workload.get("kind")
            kind_prefix = f"{kind} " if isinstance(kind, str) and kind else ""
            lines.append(f"  - {kind_prefix}{workload['name']}: {workload['status']} (id: {workload['id']})")
        return "\n".join(lines)


def _proposal_batch_signature(
    project_id: str,
    signal_ids: list[int],
    proposal: ChangeProposal,
) -> str:
    digest = hashlib.sha256()
    digest.update(project_id.encode("utf-8"))
    digest.update(",".join(str(item) for item in sorted(signal_ids)).encode("utf-8"))
    digest.update(proposal.change_type.encode("utf-8"))
    digest.update(proposal.description.encode("utf-8"))
    digest.update(proposal.diff_content.encode("utf-8"))
    return digest.hexdigest()[:16]


def _proposal_shadow_test_payload(error: Exception) -> dict[str, Any]:
    return {
        "passed": False,
        "report": f"Shadow test failed: {error}",
        "confidence": 0.0,
    }


def _proposal_is_application_safe(
    proposal: ChangeProposal,
    shadow_test_result: dict[str, Any] | None,
) -> bool:
    if proposal.change_type not in {"config_update", "prompt_update", "skill_update"}:
        return False
    if not isinstance(shadow_test_result, dict):
        return False
    return bool(shadow_test_result.get("passed"))


# ---------------------------------------------------------------------------
# run_project_command
# ---------------------------------------------------------------------------


@register_tool
class RunProjectCommandTool(Tool):
    """Execute a tightly controlled project-local command for Keeper."""

    name = "run_project_command"
    description = (
        "Execute a restricted allowlisted command inside the project workspace. "
        "No shell is available. Supported commands include date, pip install, npm install/ci/test, and pytest."
    )

    def __init__(self, scope, workspace: Path | None = None, executor=None, **kwargs):
        self.scope = scope
        self._workspace = workspace or default_projects_root()
        self._executor = executor

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Allowlisted command name, for example date, pip, npm, pytest.",
                },
                "args": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Command arguments as a raw argv list. Shell syntax is forbidden.",
                    "default": [],
                },
                "workdir": {
                    "type": "string",
                    "description": "Optional path relative to the project workspace.",
                },
                "timeout_seconds": {
                    "type": "integer",
                    "description": "Execution timeout in seconds.",
                    "default": 60,
                    "minimum": 1,
                    "maximum": 600,
                },
            },
            "required": ["command"],
        }

    async def execute(
        self,
        command: str,
        args: list[str] | None = None,
        workdir: str | None = None,
        timeout_seconds: int = 60,
        **_: Any,
    ) -> str:
        executor = self._executor or ControlledCommandExecutor(
            project_root=_project_dir(self.scope.project_id, self._workspace),
            network_mode=os.getenv("HIVE_COMMAND_NETWORK_MODE", "disabled"),
        )
        try:
            result = await to_thread(
                executor.execute,
                command=command,
                args=args or [],
                workdir=workdir,
                timeout_seconds=timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            return f"Command timed out after {timeout_seconds} seconds."
        except CommandExecutionError as exc:
            return f"Command blocked: {exc}"

        logger.info(
            "keeper_tool.run_project_command",
            project_id=self.scope.project_id,
            command=command,
            exit_code=result.exit_code,
            duration_ms=result.duration_ms,
            network_required=result.network_required,
        )
        summary = ControlledCommandExecutor.format_summary(result)
        if result.exit_code == 0:
            return summary
        return summary


# ---------------------------------------------------------------------------
# notify_pm
# ---------------------------------------------------------------------------


@register_tool
class NotifyPmTool(Tool):
    """Send a notification message to the PM."""

    name = "notify_pm"
    description = "Send a direct notification message to the project PM via Feishu."

    def __init__(self, scope, notification_plugin=None, **kwargs):
        self.scope = scope
        self._notification = notification_plugin

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "Message to send to the PM",
                },
            },
            "required": ["message"],
        }

    async def execute(self, message: str, **_: Any) -> str:
        if self._notification is None:
            logger.info(
                "keeper_tool.notify_pm.no_plugin",
                project_id=self.scope.project_id,
                message=message[:100],
            )
            return f"[PM notification logged — no plugin configured]: {message}"

        await self._notification.notify_pm(self.scope.project_id, message)
        return f"Notification sent to PM: {message[:100]}"
