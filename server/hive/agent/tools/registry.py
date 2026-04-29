"""ToolRegistry — loads, validates, and executes tool calls for a HiveAgent instance.

Implements before/after hooks (referencing pi-mono beforeToolCall/afterToolCall) and
the PM-transparency pattern from HiClaw: critical operations auto-notify the PM.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import re
import time
from collections.abc import Awaitable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, cast

import structlog

from hive.agent.hooks import HookContext, ToolHookPayload
from hive.agent.runtime_policy import RuntimePolicy, build_runtime_policy
from hive.agent.tools import system_tools as _system_tools  # noqa: F401
from hive.agent.tools.base import TOOL_REGISTRY, Tool
from hive.agent.tools.bootstrap import optional_builtin_tool_names_by_extension_id
from hive.agent.tools.orchestration import (
    PlannedToolCall,
    PlannedToolStatus,
    PreparedToolCall,
    ToolArtifactClass,
    ToolExecutionEnvelope,
    ToolExecutionPlan,
    ToolProgressEvent,
    build_tool_execution_plan,
    classify_tool_artifact,
    partition_tool_calls,
    tool_interrupt_behavior,
    tool_is_concurrency_safe,
)
from hive.capabilities import (
    resolve_tool_capability_specs,
    serialize_capability_specs,
)
from hive.capabilities.bundles import BUILTIN_CAPABILITY_BUNDLE_REGISTRY
from hive.config import load_group_config, load_project_config
from hive.db.scoped import ScopedDB
from hive.extensions.activation import build_catalog_manifest_index, resolve_extension_skill_names
from hive.extensions.hub import build_local_extension_marketplace_service
from hive.runtime_workspace import default_projects_root
from hive.security.skill_call_validator import SkillCallValidator
from hive.skills.assignments import SkillAssignment, normalize_skill_assignments
from hive.skills.registry import SkillMeta, SkillRegistry
from hive.tracing import span

if TYPE_CHECKING:
    from hive.agent.providers.base import ToolCall
    from hive.agent.scope import AgentScope

logger = structlog.get_logger("hive.agent.tools")

_DOCUMENT_STARTER_BUNDLE_ID = "bundle.document_reader"


@dataclass(frozen=True)
class _StarterExtensionSpec:
    bundle_id: str
    extension_ids: tuple[str, ...]
    activation_mode: str
    query_terms: tuple[str, ...]


_STARTER_EXTENSION_SPECS: tuple[_StarterExtensionSpec, ...] = (
    _StarterExtensionSpec(
        bundle_id="bundle.web.browser",
        extension_ids=("plugin.governed.browser",),
        activation_mode="target_enabled_extensions",
        query_terms=(
            "governed browser",
            "browser session",
            "browser",
            "web page",
            "website",
            "click button",
            "click link",
            "navigate page",
            "navigate website",
            "inspect page",
            "inspect website",
            "website automation",
            "github",
            "github.com",
            "bing",
        ),
    ),
    _StarterExtensionSpec(
        bundle_id="bundle.live.search",
        extension_ids=("plugin.live.search",),
        activation_mode="target_enabled_extensions",
        query_terms=(
            "live search",
            "fresh search",
            "web search",
            "search the web",
            "latest information",
            "current information",
            "recent information",
            "live results",
        ),
    ),
    _StarterExtensionSpec(
        bundle_id=_DOCUMENT_STARTER_BUNDLE_ID,
        extension_ids=(
            "bundle.document.assistant",
            "skill_pack.document.reader",
            "blueprint.document.assistant",
        ),
        activation_mode="installed_skills",
        query_terms=(
            "pdf",
            "docx",
            "xlsx",
            "spreadsheet",
            "workbook",
            "document",
            "file reading",
        ),
    ),
    _StarterExtensionSpec(
        bundle_id="bundle.presentation_authoring",
        extension_ids=(
            "bundle.presentation.authoring",
            "plugin.presentation.authoring",
            "blueprint.presentation.authoring",
        ),
        activation_mode="enabled_extensions",
        query_terms=(
            "presentation",
            "pptx",
            "powerpoint",
            "slides",
            "slide deck",
            "deck",
            "launch review",
            "reviewable deck",
        ),
    ),
)

_OPTIONAL_BUILTIN_TOOL_NAMES_BY_EXTENSION_ID = optional_builtin_tool_names_by_extension_id()
_RUNTIME_GATED_OPTIONAL_EXTENSION_IDS = frozenset({"plugin.governed.browser", "plugin.live.search"})


_TOOL_TO_CHANGE_TYPE: dict[str, str] = {
    "start_dev_task": "manual",
    "get_dev_task_status": "manual",
    "apply_dev_task_patch": "manual",
    "create_scout": "skill_update",
    "delegate_task": "manual",
    "wait_for_delegation": "manual",
    "list_delegations": "manual",
    "close_delegation": "manual",
    "upsert_draft": "skill_update",
    "evaluate_draft": "skill_update",
    "promote_draft": "skill_update",
    "propose_installed_skill_edit": "skill_update",
    "install_keeper_skill": "skill_update",
    "install_skill": "skill_update",
    "remove_keeper_skill": "skill_update",
    "remove_skill": "skill_update",
    "upgrade_keeper_skill": "skill_update",
    "upgrade_skill": "skill_update",
    "deploy_pipeline": "config_update",
    "update_config": "config_update",
    "approve_change": "prompt_update",
    "run_project_command": "manual",
}

_NOTIFY_PM_TOOL = "notify_pm"
_NOTIFY_PM_AUDIT_TAG = "notify_pm"
_NOTIFY_PM_DUPLICATE_TEXT = "PM notification already sent for this issue. Duplicate alert suppressed."
_SKILL_ASSIGNMENT_MUTATION_TOOLS = frozenset(
    {
        "install_skill",
        "remove_skill",
        "upgrade_skill",
        "install_keeper_skill",
        "remove_keeper_skill",
        "upgrade_keeper_skill",
    }
)


class _AfterToolCallWithDuration(Protocol):
    def __call__(
        self,
        call: ToolCall,
        result_message: dict[str, object],
        *,
        tool_duration_ms: int,
    ) -> Awaitable[None]: ...


class _PlanningValidator:
    """Adapter that keeps pre-execution plans truthful without consuming rate limits."""

    def __init__(self, validator: SkillCallValidator) -> None:
        self._validator = validator

    def validate(self, scope: AgentScope, tool_name: str, arguments: dict) -> tuple[bool, str]:
        instance_overrides = getattr(self._validator, "__dict__", {})
        validate_for_plan = getattr(type(self._validator), "validate_for_plan", None)
        if "validate" not in instance_overrides and callable(validate_for_plan):
            return cast(tuple[bool, str], validate_for_plan(self._validator, scope, tool_name, arguments))
        return self._validator.validate(scope, tool_name, arguments)


class ToolRegistry:
    """Per-agent tool registry with execution hooks.

    Attributes:
        NOTIFY_PM_TOOLS: tools whose execution is reported to the PM before and after running.
    """

    NOTIFY_PM_TOOLS: frozenset[str] = frozenset(
        {
            "create_scout",
            "delegate_task",
            "wait_for_delegation",
            "list_delegations",
            "close_delegation",
            "upsert_draft",
            "evaluate_draft",
            "promote_draft",
            "propose_installed_skill_edit",
            "install_keeper_skill",
            "start_dev_task",
            "get_dev_task_status",
            "apply_dev_task_patch",
            "install_skill",
            "remove_keeper_skill",
            "remove_skill",
            "upgrade_keeper_skill",
            "upgrade_skill",
            "deploy_pipeline",
            "update_config",
            "approve_change",
            "run_project_command",
        }
    )
    _CORE_TOOLS_BY_ROLE: dict[str, frozenset[str]] = {
        "keeper": frozenset(
            {
                "browser_open_session",
                "browser_navigate",
                "browser_wait_for",
                "browser_snapshot",
                "browser_interact",
                "browser_close_session",
                "list_assigned_skills",
                "query_data",
                "notify_pm",
                "propose_signal_changes",
                "recall_memory",
                "run_project_command",
                "install_keeper_skill",
                "run_keeper_skill",
            }
        ),
        "scout": frozenset(
            {"list_assigned_skills", "run_skill", "search_live", "send_message", "record_signal", "recall_memory"}
        ),
        "queen": frozenset({"check_platform_health", "aggregate_metrics", "restart_keeper"}),
        "worker": frozenset({"query_data", "recall_memory"}),
    }

    def __init__(
        self,
        tool_names: list[str],
        scope: AgentScope,
        notification=None,
        evolution_plugin=None,
        session_factory=None,
        pool=None,
        deployment_plugin=None,
        feishu_client=None,
        runtime_policy: RuntimePolicy | None = None,
        runtime_event_sink=None,
        hook_manager=None,
        hook_context_provider=None,
        skills: list[SkillAssignment] | None = None,
    ):
        self.scope = scope
        self.notification = notification  # NotificationPlugin | None
        self._session_factory = session_factory
        self._validator = SkillCallValidator()
        self._runtime_policy = runtime_policy or build_runtime_policy(role=scope.agent_id.split(":", 1)[0])
        self._notify_pm_tools = frozenset(self._runtime_policy.tools.notify_pm_tools)
        self._runtime_event_sink = runtime_event_sink
        self._hook_manager = hook_manager
        self._hook_context_provider = hook_context_provider
        self._project_root = default_projects_root() / scope.project_id
        self._installed_skills: list[SkillAssignment] = []
        self._installed_skill_names: list[str] = []
        self._skill_registry: SkillRegistry | None = None
        self._tools: dict[str, Tool] = {}
        self._tool_order: list[str] = []
        self._exposed_tool_names: set[str] = set()
        self._discoverable_tool_names: set[str] = set()
        self._discovered_tool_names: set[str] = set()
        self._discoverability_enabled = False
        self._last_notify_pm_issue_key: str | None = None
        self._starter_extension_entries_cache: dict[str, dict[str, object]] | None = None
        self._target_enabled_extension_ids: set[str] = set()
        self._last_execution_plan: ToolExecutionPlan | None = None

        for name in tool_names:
            tool_cls = TOOL_REGISTRY.get(name)
            if tool_cls:
                self._tools[name] = tool_cls(
                    scope=scope,
                    notification_plugin=notification,
                    evolution_plugin=evolution_plugin,
                    session_factory=session_factory,
                    pool=pool,
                    deployment_plugin=deployment_plugin,
                    feishu_client=feishu_client,
                    runtime_event_sink=runtime_event_sink,
                    installed_skills=self._installed_skills,
                )
                self._tool_order.append(name)
            else:
                logger.warning("tool.not_found_in_registry", tool=name)

        self._set_installed_skills(skills)
        self._refresh_target_enabled_extensions_from_runtime_state()
        self._configure_discoverability()

    def schemas(self) -> list[dict]:
        """Return JSON-schema descriptors for all loaded tools (passed to LLM)."""
        self._refresh_target_enabled_extensions_from_runtime_state()
        self._configure_discoverability()
        return [self._build_tool_schema(name, tool) for name, tool in self._iter_exposed_tools()]

    def discover_capabilities(
        self,
        *,
        query: str,
        kind: str = "all",
        limit: int = 8,
    ) -> dict[str, object]:
        """Search optional tools and installed skills, exposing matching tools."""
        self._refresh_target_enabled_extensions_from_runtime_state()
        self._configure_discoverability()
        normalized_kind = kind if kind in {"all", "tools", "skills"} else "all"
        max_results = max(1, min(limit, 20))
        tool_matches: list[dict[str, object]] = []
        skill_matches: list[dict[str, object]] = []

        if normalized_kind in {"all", "tools"}:
            ranked_tools = self._rank_tool_matches(query)
            matched_names = [name for _, name in ranked_tools[:max_results]]
            self._discovered_tool_names.update(matched_names)
            self._exposed_tool_names.update(matched_names)
            for _, name in ranked_tools[:max_results]:
                tool = self._tools[name]
                capability_specs = resolve_tool_capability_specs(name)
                tool_matches.append(
                    {
                        "name": name,
                        "description": tool.description,
                        "capability_ids": [spec.id for spec in capability_specs],
                        "capabilities": list(serialize_capability_specs(capability_specs)),
                        "exposure": "discoverable",
                    }
                )

        if normalized_kind in {"all", "skills"}:
            for _, meta in self._rank_skill_matches(query)[:max_results]:
                usage_hint = (
                    self._skill_registry.get_usage_hint(
                        meta.name,
                        version=meta.version,
                        provenance=meta.provenance,
                    )
                    if self._skill_registry is not None
                    else None
                )
                skill_matches.append(
                    {
                        "name": meta.name,
                        "version": meta.version,
                        "source": meta.provenance,
                        "description": meta.description,
                        "capabilities": list(meta.capabilities),
                        "usage_hint": usage_hint.text if usage_hint is not None else "",
                        "usage_hint_truncated": usage_hint.truncated if usage_hint is not None else False,
                    }
                )

        return {
            "query": query,
            "kind": normalized_kind,
            "matched_tools": tool_matches,
            "matched_skills": skill_matches,
            **self._starter_extension_recommendations(query=query, kind=normalized_kind, skill_matches=skill_matches),
            "exposed_tool_names": [name for name in self._tool_order if name in self._exposed_tool_names],
            "remaining_hidden_tool_count": sum(
                1 for name in self._discoverable_tool_names if name not in self._exposed_tool_names
            ),
        }

    async def execute(self, tool_calls: list[ToolCall]) -> list[dict]:
        """Execute a list of tool calls and return tool-result message dicts."""
        envelopes = await self.execute_envelopes(tool_calls)
        return [envelope.to_message() for envelope in envelopes]

    async def execute_envelopes(
        self,
        tool_calls: list[ToolCall],
        *,
        plan: ToolExecutionPlan | None = None,
        run_id: str = "",
        turn: int = 0,
        completed_tool_call_ids: set[str] | frozenset[str] | None = None,
    ) -> list[ToolExecutionEnvelope]:
        """Execute tool calls with conservative orchestration and typed envelopes."""
        self._refresh_target_enabled_extensions_from_runtime_state()
        self._configure_discoverability()
        self._last_execution_plan = plan or self.plan_execution(
            tool_calls,
            run_id=run_id,
            turn=turn,
            completed_tool_call_ids=completed_tool_call_ids,
        )
        results: list[ToolExecutionEnvelope] = []
        prepared_calls: list[PreparedToolCall] = []
        skipped_duplicate_ids = {
            planned.tool_use_id
            for planned in self._last_execution_plan.calls
            if planned.decision.status == PlannedToolStatus.SKIPPED_DUPLICATE
        }
        approval_required_ids = {
            planned.tool_use_id
            for planned in self._last_execution_plan.calls
            if planned.decision.status == PlannedToolStatus.REQUIRES_APPROVAL
        }
        planned_by_id = {planned.tool_use_id: planned for planned in self._last_execution_plan.calls}

        for call in tool_calls:
            if call.id in skipped_duplicate_ids:
                results.append(self._duplicate_skip_envelope(planned_by_id[call.id]))
                continue
            if call.id in approval_required_ids:
                results.append(self._approval_required_envelope(planned_by_id[call.id]))
                continue
            blocked_reason = self._blocked_runtime_gated_tool_reason(call.name)
            if blocked_reason is not None:
                results.append(self._error_envelope(call, blocked_reason))
                continue
            tool = self._tools.get(call.name)
            if not tool:
                results.append(self._error_envelope(call, f"Unknown tool: {call.name}"))
                continue

            # Security gate: validate before any hook fires
            allowed, reject_reason = self._validator.validate(self.scope, call.name, call.arguments)
            if not allowed:
                logger.warning(
                    "tool.blocked_by_validator",
                    tool=call.name,
                    agent_id=self.scope.agent_id,
                    reason=reject_reason,
                )
                if call.name in {"run_skill", "run_keeper_skill"}:
                    await self._emit_runtime_event(
                        "skill_policy_rejected",
                        {
                            "tool_use_id": call.id,
                            "skill_name": str(call.arguments.get("skill_name") or ""),
                            "reason": reject_reason,
                        },
                    )
                results.append(self._error_envelope(call, f"Blocked: {reject_reason}"))
                # Write audit record for blocked call
                if self._session_factory is not None:
                    try:
                        db = ScopedDB(self.scope, self._session_factory)
                        await db.insert(
                            "agent_changes",
                            agent_id=self.scope.agent_id,
                            change_type="manual",
                            description=f"BLOCKED {call.name}: {reject_reason[:200]}",
                            triggered_by="validator",
                            status="rejected",
                            diff_content=json.dumps(call.arguments, ensure_ascii=False)[:2000],
                        )
                    except Exception as exc:
                        logger.warning("tool.validator_audit_failed", error=str(exc))
                continue

            # Before hook
            blocked = await self._before_tool_call(call)
            if blocked:
                results.append(self._error_envelope(call, blocked))
                continue
            suppressed = await self._maybe_suppress_notify_pm(call)
            if suppressed is not None:
                results.append(suppressed)
                await self._after_tool_call(
                    call,
                    suppressed.to_message(),
                    duration_ms=0,
                )
                continue
            prepared_calls.append(PreparedToolCall(call=call, tool=tool))

        for batch in partition_tool_calls(prepared_calls):
            batch_results = await self._execute_batch(batch.mode, batch.calls)
            results.extend(batch_results)

        return results

    @staticmethod
    def _duplicate_skip_envelope(planned: PlannedToolCall) -> ToolExecutionEnvelope:
        return ToolExecutionEnvelope(
            tool_use_id=planned.tool_use_id,
            tool_name=planned.tool_name,
            content=("Tool call skipped: it was already completed earlier in this run; no side effects were repeated."),
            artifact_class=ToolArtifactClass.STRUCTURED_QUERY,
            raw_size_chars=0,
            metadata={
                "resume_status": PlannedToolStatus.SKIPPED_DUPLICATE.value,
                "idempotency_key": planned.idempotency_key,
                "duplicate_completed": True,
            },
        )

    @staticmethod
    def _approval_required_envelope(planned: PlannedToolCall) -> ToolExecutionEnvelope:
        return ToolExecutionEnvelope(
            tool_use_id=planned.tool_use_id,
            tool_name=planned.tool_name,
            content=planned.decision.model_visible_message
            or "This tool call is waiting for operator approval before execution.",
            artifact_class=ToolArtifactClass.STRUCTURED_QUERY,
            raw_size_chars=0,
            metadata={
                "resume_status": PlannedToolStatus.REQUIRES_APPROVAL.value,
                "idempotency_key": planned.idempotency_key,
                "approval_required": True,
                "approval_policy": planned.approval_policy,
            },
        )

    def plan_execution(
        self,
        tool_calls: list[ToolCall],
        *,
        run_id: str,
        turn: int,
        completed_tool_call_ids: set[str] | frozenset[str] | None = None,
        approval_required_tool_names: set[str] | frozenset[str] | None = None,
    ) -> ToolExecutionPlan:
        """Return a bounded pre-execution plan without running tool side effects."""
        self._refresh_target_enabled_extensions_from_runtime_state()
        self._configure_discoverability()
        blocked_reasons = {
            call.name: reason
            for call in tool_calls
            if (reason := self._blocked_runtime_gated_tool_reason(call.name)) is not None
        }
        plan = build_tool_execution_plan(
            run_id=run_id,
            turn=turn,
            tool_calls=tool_calls,
            available_tools=self._tools,
            scope=self.scope,
            validator=_PlanningValidator(self._validator),
            blocked_tool_reasons=blocked_reasons,
            completed_tool_call_ids=completed_tool_call_ids,
            approval_required_tool_names=approval_required_tool_names,
        )
        self._last_execution_plan = plan
        return plan

    async def _execute_batch(
        self,
        mode: str,
        prepared_calls: list[PreparedToolCall],
    ) -> list[ToolExecutionEnvelope]:
        if mode == "concurrent":
            batch_results = await asyncio.gather(
                *(self._execute_prepared_call(prepared) for prepared in prepared_calls)
            )
        else:
            batch_results = []
            for prepared in prepared_calls:
                batch_results.append(await self._execute_prepared_call(prepared))

        for prepared, envelope, duration_ms in batch_results:
            await self._after_tool_call(
                prepared.call,
                envelope.to_message(),
                duration_ms=duration_ms,
            )
            after_with_duration = getattr(self, "_after_tool_call_with_duration", None)
            if callable(after_with_duration):
                await cast(_AfterToolCallWithDuration, after_with_duration)(
                    prepared.call,
                    envelope.to_message(),
                    tool_duration_ms=duration_ms,
                )
        return [envelope for _, envelope, _ in batch_results]

    async def _execute_prepared_call(
        self,
        prepared: PreparedToolCall,
    ) -> tuple[PreparedToolCall, ToolExecutionEnvelope, int]:
        call = prepared.call
        tool = prepared.tool
        self._emit_progress(
            ToolProgressEvent(
                tool_use_id=call.id,
                tool_name=call.name,
                stage="queued",
                metadata=self._build_progress_metadata(call=call, stage="queued"),
            )
        )
        _t_start = time.monotonic()
        try:
            self._emit_progress(
                ToolProgressEvent(
                    tool_use_id=call.id,
                    tool_name=call.name,
                    stage="running",
                    metadata=self._build_progress_metadata(call=call, stage="running"),
                )
            )
            async with span("tool.execute", tool_name=call.name):
                extra_kwargs = (
                    {"tool_use_id": call.id} if call.name in {"run_skill", "run_keeper_skill", "delegate_task"} else {}
                )
                output = await tool.execute(**call.arguments, **extra_kwargs)
            envelope = ToolExecutionEnvelope(
                tool_use_id=call.id,
                tool_name=call.name,
                content=output,
                artifact_class=classify_tool_artifact(call.name, output),
                raw_size_chars=len(output),
                metadata=self._build_execution_metadata(call=call, tool=tool),
            )
            self._emit_progress(
                ToolProgressEvent(
                    tool_use_id=call.id,
                    tool_name=call.name,
                    stage="completed",
                    metadata=self._build_progress_metadata(call=call, stage="completed"),
                )
            )
        except Exception as exc:
            logger.error("tool.execute_error", tool=call.name, error=str(exc))
            envelope = self._error_envelope(call, f"Tool execution failed: {exc}")
            self._emit_progress(
                ToolProgressEvent(
                    tool_use_id=call.id,
                    tool_name=call.name,
                    stage="failed",
                    message=str(exc),
                    metadata=self._build_progress_metadata(call=call, stage="failed"),
                )
            )
        duration_ms = int((time.monotonic() - _t_start) * 1000)
        return prepared, envelope, duration_ms

    def _emit_progress(self, event: ToolProgressEvent) -> None:
        logger.info(
            "tool.progress",
            tool_use_id=event.tool_use_id,
            tool=event.tool_name,
            stage=event.stage,
            message=event.message,
            metadata=event.metadata,
        )

    @staticmethod
    def _build_progress_metadata(*, call: ToolCall, stage: str) -> dict[str, object]:
        if call.name not in {"run_skill", "run_keeper_skill"}:
            return {}
        return {
            "subprocess": {
                "tool_use_id": call.id,
                "state": stage,
                "env_policy_mode": "skill_subprocess_minimal",
            }
        }

    def _build_execution_metadata(self, *, call: ToolCall, tool: Tool | None) -> dict[str, str | int | float | bool]:
        metadata: dict[str, str | int | float | bool] = {
            "concurrency_safe": tool_is_concurrency_safe(tool, call.arguments) if tool is not None else False,
            "interrupt_behavior": tool_interrupt_behavior(tool) if tool is not None else "block",
        }
        if call.name in {"run_skill", "run_keeper_skill"}:
            skill_name = str(call.arguments.get("skill_name") or call.name)
            metadata["execution_context"] = "skill"
            metadata["execution_name"] = skill_name
            metadata["skill_name"] = skill_name
        else:
            metadata["execution_context"] = "tool"
            metadata["execution_name"] = call.name
        return metadata

    def _set_installed_skills(self, entries: list[object] | list[SkillAssignment] | None) -> None:
        assignments = normalize_skill_assignments(entries)
        self._installed_skills = assignments
        self._installed_skill_names = [assignment.name for assignment in assignments]
        if self.scope.agent_id.split(":", 1)[0] in {"keeper", "scout"}:
            self._skill_registry = SkillRegistry.for_project(self._project_root)
        else:
            self._skill_registry = None
        for tool in self._tools.values():
            if hasattr(tool, "_installed_skills"):
                setattr(tool, "_installed_skills", list(assignments))

    def _refresh_installed_skills_from_runtime_state(self) -> None:
        if self.scope.group_id:
            entries = self._load_group_installed_skill_entries()
        else:
            entries = self._load_keeper_installed_skill_entries()
        if entries is None:
            return
        self._set_installed_skills(entries)
        self._refresh_target_enabled_extensions_from_runtime_state()
        self._configure_discoverability()
        logger.info(
            "tool.installed_skill_state_refreshed",
            agent_id=self.scope.agent_id,
            skill_count=len(self._installed_skills),
        )

    def _load_keeper_installed_skill_entries(self) -> list[object] | None:
        role = self.scope.agent_id.split(":", 1)[0]
        if role != "keeper":
            return None
        try:
            project_config = load_project_config(self.scope.project_id)
        except Exception as exc:
            logger.warning(
                "tool.installed_skill_state_refresh_failed",
                agent_id=self.scope.agent_id,
                error=str(exc),
            )
            return None
        keeper_block = project_config.get("keeper")
        keeper_config = keeper_block if isinstance(keeper_block, dict) else {}
        installed_entries = keeper_config.get("installed_skills", [])
        return list(installed_entries) if isinstance(installed_entries, list) else []

    def _load_group_installed_skill_entries(self) -> list[object] | None:
        role = self.scope.agent_id.split(":", 1)[0]
        if role != "scout" or not self.scope.group_id:
            return None
        try:
            group_config = load_group_config(self.scope.project_id, self.scope.group_id)
        except Exception as exc:
            logger.warning(
                "tool.installed_skill_state_refresh_failed",
                agent_id=self.scope.agent_id,
                error=str(exc),
            )
            return None
        installed_entries = group_config.get("installed_skills", [])
        return list(installed_entries) if isinstance(installed_entries, list) else []

    def _refresh_target_enabled_extensions_from_runtime_state(self) -> None:
        self._target_enabled_extension_ids = set(self._load_target_enabled_extension_ids())

    def _load_target_enabled_extension_ids(self) -> tuple[str, ...]:
        role = self.scope.agent_id.split(":", 1)[0]
        if role == "keeper":
            try:
                project_config = load_project_config(self.scope.project_id)
            except Exception:
                return ()
            keeper_block = project_config.get("keeper")
            keeper_config = keeper_block if isinstance(keeper_block, dict) else {}
            enabled_extensions = keeper_config.get("enabled_extensions", [])
            if not isinstance(enabled_extensions, list):
                return ()
            return tuple(item for item in enabled_extensions if isinstance(item, str) and item)

        if role == "scout" and self.scope.group_id:
            try:
                group_config = load_group_config(self.scope.project_id, self.scope.group_id)
            except Exception:
                return ()
            enabled_extensions = group_config.get("enabled_extensions", [])
            if not isinstance(enabled_extensions, list):
                return ()
            return tuple(item for item in enabled_extensions if isinstance(item, str) and item)

        return ()

    def _gated_optional_tool_names(self) -> set[str]:
        gated: set[str] = set()
        for extension_id in _RUNTIME_GATED_OPTIONAL_EXTENSION_IDS:
            gated.update(_OPTIONAL_BUILTIN_TOOL_NAMES_BY_EXTENSION_ID.get(extension_id, ()))
        return gated

    def _active_gated_optional_tool_names(self) -> set[str]:
        active: set[str] = set()
        for extension_id in _RUNTIME_GATED_OPTIONAL_EXTENSION_IDS:
            if extension_id not in self._target_enabled_extension_ids:
                continue
            active.update(_OPTIONAL_BUILTIN_TOOL_NAMES_BY_EXTENSION_ID.get(extension_id, ()))
        return active

    def _blocked_runtime_gated_tool_reason(self, tool_name: str) -> str | None:
        active_tool_names = self._active_gated_optional_tool_names()
        if tool_name not in self._gated_optional_tool_names() or tool_name in active_tool_names:
            return None

        for extension_id, tool_names in _OPTIONAL_BUILTIN_TOOL_NAMES_BY_EXTENSION_ID.items():
            if tool_name not in tool_names:
                continue
            if extension_id not in _RUNTIME_GATED_OPTIONAL_EXTENSION_IDS:
                continue
            return (
                f"Tool {tool_name!r} is unavailable until built-in extension {extension_id!r} "
                "is enabled for this runtime target."
            )
        return None

    def _configure_discoverability(self) -> None:
        role = self.scope.agent_id.split(":", 1)[0]
        core_names = set(self._CORE_TOOLS_BY_ROLE.get(role, frozenset()))
        gated_optional_tool_names = self._gated_optional_tool_names()
        active_gated_optional_tool_names = self._active_gated_optional_tool_names()
        self._exposed_tool_names = {
            name
            for name in self._tool_order
            if (
                name in core_names
                and (name not in gated_optional_tool_names or name in active_gated_optional_tool_names)
            )
        }
        self._exposed_tool_names.update(
            name
            for name in self._discovered_tool_names
            if (name not in gated_optional_tool_names or name in active_gated_optional_tool_names)
        )
        self._discoverable_tool_names = set(self._tool_order) - self._exposed_tool_names
        self._discoverability_enabled = bool(
            self._discoverable_tool_names or self._installed_skill_names or self._starter_extensions_available()
        )
        if self._discoverability_enabled:
            if "discover_capabilities" not in self._tools:
                discover_tool = TOOL_REGISTRY["discover_capabilities"](
                    scope=self.scope,
                    capability_provider=self,
                )
                self._tools["discover_capabilities"] = discover_tool
            if "discover_capabilities" not in self._tool_order:
                self._tool_order.append("discover_capabilities")
            self._exposed_tool_names.add("discover_capabilities")
        else:
            self._exposed_tool_names = set(self._tool_order)

    def _iter_exposed_tools(self) -> Iterable[tuple[str, Tool]]:
        for name in self._tool_order:
            if name in self._exposed_tool_names:
                tool = self._tools.get(name)
                if tool is not None:
                    yield name, tool

    def _build_tool_schema(self, name: str, tool: Tool) -> dict[str, object]:
        schema: dict[str, object] = {
            "name": name,
            "description": tool.description,
            "input_schema": tool.parameters_schema(),
        }
        capability_specs = resolve_tool_capability_specs(name)
        if capability_specs:
            schema["capability_ids"] = [spec.id for spec in capability_specs]
            schema["capabilities"] = list(serialize_capability_specs(capability_specs))
        return schema

    def _rank_tool_matches(self, query: str) -> list[tuple[int, str]]:
        ranked: list[tuple[int, str]] = []
        gated_optional_tool_names = self._gated_optional_tool_names()
        for name in self._tool_order:
            if name not in self._discoverable_tool_names:
                continue
            if name == "discover_capabilities":
                continue
            if name in gated_optional_tool_names:
                continue
            capability_specs = resolve_tool_capability_specs(name)
            score = self._search_score(
                query,
                name,
                self._tools[name].description,
                *(spec.id for spec in capability_specs),
                *(spec.title for spec in capability_specs),
                *(spec.description for spec in capability_specs),
                *(tag for spec in capability_specs for tag in spec.tags),
            )
            if score <= 0:
                continue
            ranked.append((score, name))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return ranked

    def _rank_skill_matches(self, query: str) -> list[tuple[int, SkillMeta]]:
        if self._skill_registry is None:
            return []
        ranked: list[tuple[int, SkillMeta]] = []
        for assignment in self._installed_skills:
            try:
                meta = self._skill_registry.get(
                    assignment.name,
                    version=assignment.version,
                    provenance=assignment.source,
                )
            except Exception:
                continue
            score = self._search_score(
                query,
                meta.name,
                meta.description,
                *meta.capabilities,
            )
            if score <= 0:
                continue
            ranked.append((score, meta))
        ranked.sort(key=lambda item: (-item[0], item[1].name, item[1].version, item[1].provenance))
        return ranked

    @staticmethod
    def _search_score(query: str, *fields: str) -> int:
        haystacks = [field.lower() for field in fields if field]
        if not haystacks:
            return 0
        if not query.strip():
            return 1
        normalized_query = query.strip().lower()
        score = 0
        for haystack in haystacks:
            if normalized_query in haystack:
                score += 10
            for token in normalized_query.split():
                if token and token in haystack:
                    score += 3
        return score

    def _starter_extensions_available(self) -> bool:
        return bool(self._starter_extension_entries())

    @staticmethod
    def _starter_entry_string(entry: dict[str, object], key: str) -> str | None:
        value = entry.get(key)
        return value if isinstance(value, str) and value else None

    @staticmethod
    def _starter_entry_string_list(entry: dict[str, object], key: str) -> tuple[str, ...]:
        value = entry.get(key)
        if not isinstance(value, list):
            return ()
        return tuple(item for item in value if isinstance(item, str) and item)

    def _starter_extension_entries(self) -> dict[str, dict[str, object]]:
        if self._starter_extension_entries_cache is not None:
            return self._starter_extension_entries_cache

        starter_extension_ids = {
            extension_id for spec in _STARTER_EXTENSION_SPECS for extension_id in spec.extension_ids
        }
        try:
            service = build_local_extension_marketplace_service(default_projects_root())
            catalog_entries = {
                item.extension_id: item
                for item in service.list_catalog_entries()
                if item.extension_id in starter_extension_ids
            }
            installed_lookup = {
                item.extension_id: item
                for item in service.list_installed_extensions()
                if item.extension_id in starter_extension_ids
            }
            manifest_index = build_catalog_manifest_index(service)
        except Exception:
            self._starter_extension_entries_cache = {}
            return self._starter_extension_entries_cache

        entries: dict[str, dict[str, object]] = {}
        for extension_id in sorted(starter_extension_ids):
            catalog = catalog_entries.get(extension_id)
            if catalog is None:
                continue
            installed = installed_lookup.get(extension_id)
            try:
                resolved_skills = [
                    item.skill_name for item in resolve_extension_skill_names(extension_id, manifest_index)
                ]
            except Exception:
                resolved_skills = []
            entries[extension_id] = {
                "extension_id": catalog.extension_id,
                "extension_type": catalog.extension_type,
                "display_name": catalog.display_name,
                "description": catalog.description,
                "version": catalog.version,
                "resolved_skill_names": resolved_skills,
                "installed": installed is not None,
                "enabled": installed.enabled if installed is not None else False,
                "install_state": installed.install_state.value if installed is not None else "not_installed",
            }

        self._starter_extension_entries_cache = entries
        return self._starter_extension_entries_cache

    def _starter_extension_entries_for_spec(
        self,
        spec: _StarterExtensionSpec,
    ) -> tuple[dict[str, object], ...]:
        entries = self._starter_extension_entries()
        return tuple(entry for extension_id in spec.extension_ids if (entry := entries.get(extension_id)) is not None)

    def _starter_extension_recommendations(
        self,
        *,
        query: str,
        kind: str,
        skill_matches: list[dict[str, object]],
    ) -> dict[str, object]:
        empty = {
            "matched_extensions": [],
            "recommended_assignment_type": None,
            "activation_state": "unmatched",
        }

        best_match: tuple[int, _StarterExtensionSpec, tuple[dict[str, object], ...]] | None = None
        for spec in _STARTER_EXTENSION_SPECS:
            bundle = BUILTIN_CAPABILITY_BUNDLE_REGISTRY.get(spec.bundle_id)
            entries = self._starter_extension_entries_for_spec(spec)
            if bundle is None or not entries:
                continue
            query_score = self._search_score(
                query,
                bundle.bundle_id,
                bundle.display_name,
                bundle.description,
                *(
                    value
                    for entry in entries
                    if (value := self._starter_entry_string(entry, "display_name")) is not None
                ),
                *(
                    value
                    for entry in entries
                    if (value := self._starter_entry_string(entry, "description")) is not None
                ),
                *(
                    skill_name
                    for entry in entries
                    for skill_name in self._starter_entry_string_list(entry, "resolved_skill_names")
                ),
                *spec.query_terms,
            )
            if query_score <= 0:
                continue
            if best_match is None or query_score > best_match[0]:
                best_match = (query_score, spec, entries)

        if best_match is None:
            return empty

        _, spec, entries = best_match

        installed_skill_names = {str(item.get("name")) for item in skill_matches if isinstance(item.get("name"), str)}
        if spec.activation_mode == "installed_skills" and installed_skill_names:
            return {
                "matched_extensions": [],
                "recommended_assignment_type": None,
                "activation_state": "active",
            }
        if spec.activation_mode == "target_enabled_extensions" and any(
            entry["extension_id"] in self._target_enabled_extension_ids for entry in entries
        ):
            return {
                "matched_extensions": [],
                "recommended_assignment_type": None,
                "activation_state": "active",
            }
        if spec.activation_mode == "enabled_extensions" and any(
            bool(entry["enabled"]) and entry["install_state"] == "installed" for entry in entries
        ):
            return {
                "matched_extensions": [],
                "recommended_assignment_type": None,
                "activation_state": "active",
            }

        activation_state = "not_installed"
        if any(bool(entry["enabled"]) for entry in entries):
            activation_state = "enabled_not_active_for_target"
        elif any(bool(entry["installed"]) for entry in entries):
            activation_state = "installed_disabled"

        role = self.scope.agent_id.split(":", 1)[0]
        recommended_assignment_type = "agent" if role == "scout" else "project"
        matched_extensions = [
            {
                "extension_id": entry["extension_id"],
                "extension_type": entry["extension_type"],
                "display_name": entry["display_name"],
                "description": entry["description"],
                "version": entry["version"],
                "install_state": entry["install_state"],
                "enabled": entry["enabled"],
                "activation_state": "active"
                if (
                    entry["extension_id"] in self._target_enabled_extension_ids
                    or (
                        spec.activation_mode == "enabled_extensions"
                        and bool(entry["enabled"])
                        and entry["install_state"] == "installed"
                    )
                    or (
                        set(self._starter_entry_string_list(entry, "resolved_skill_names"))
                        & set(self._installed_skill_names)
                    )
                )
                else activation_state,
                "resolved_skill_names": entry["resolved_skill_names"],
            }
            for entry in entries
        ]
        return {
            "matched_extensions": matched_extensions,
            "recommended_assignment_type": recommended_assignment_type,
            "activation_state": activation_state,
        }

    async def _before_tool_call(self, call: ToolCall) -> str | None:
        """Pre-execution hook. Returns a rejection reason string, or None to proceed."""
        await self._emit_hook(
            "before_tool_call",
            ToolHookPayload(
                context=self._current_hook_context(),
                tool_use_id=call.id,
                tool_name=call.name,
                arguments_preview=json.dumps(call.arguments, ensure_ascii=False)[:300],
            ),
        )
        if call.name in self._notify_pm_tools and self.notification:
            try:
                await self.notification.notify_pm(
                    self.scope.project_id,
                    f"[Running] {call.name}\nParams: {json.dumps(call.arguments, ensure_ascii=False)[:300]}",
                )
            except Exception as exc:
                logger.warning("tool.notify_pm_failed", tool=call.name, error=str(exc))
        return None

    async def _emit_runtime_event(self, event_type: str, payload: dict[str, object]) -> None:
        if self._runtime_event_sink is None:
            return
        try:
            maybe_awaitable = self._runtime_event_sink(event_type, payload)
            if inspect.isawaitable(maybe_awaitable):
                await maybe_awaitable
        except Exception as exc:
            logger.warning("tool.runtime_event_emit_failed", event_type=event_type, error=str(exc))

    async def _after_tool_call(self, call: ToolCall, result: dict, duration_ms: int = 0) -> None:
        """Post-execution hook. Records metrics; sends PM notification and writes audit record for critical tools."""
        is_error = result.get("is_error", False)
        await self._emit_hook(
            "after_tool_call",
            ToolHookPayload(
                context=self._current_hook_context(),
                tool_use_id=call.id,
                tool_name=call.name,
                arguments_preview=json.dumps(call.arguments, ensure_ascii=False)[:300],
                duration_ms=duration_ms,
                result_preview=str(result.get("content", ""))[:200],
                is_error=bool(is_error),
            ),
        )
        if call.name in _SKILL_ASSIGNMENT_MUTATION_TOOLS:
            self._refresh_installed_skills_from_runtime_state()

        # Always write per-tool latency metric
        if self._session_factory is not None:
            try:
                db = ScopedDB(self.scope, self._session_factory)
                await db.insert(
                    "agent_metrics",
                    agent_id=self.scope.agent_id,
                    metric_type="tool",
                    value={
                        "tool": call.name,
                        "duration_ms": duration_ms,
                        "success": not is_error,
                    },
                )
            except Exception as exc:
                logger.warning("tool.metrics_write_failed", tool=call.name, error=str(exc))

        if call.name == _NOTIFY_PM_TOOL:
            await self._record_notify_pm_audit(call, result)
            return

        if call.name not in self._notify_pm_tools:
            await self._record_capability_usage_audit(call, result)
            return

        content = str(result.get("content", ""))[:200]
        status = "Failed" if is_error else "Done"

        if self.notification:
            try:
                await self.notification.notify_pm(
                    self.scope.project_id,
                    f"[{status}] {call.name}: {content}",
                )
            except Exception as exc:
                logger.warning("tool.notify_pm_failed", tool=call.name, error=str(exc))

        if self._session_factory is not None:
            try:
                db = ScopedDB(self.scope, self._session_factory)
                await db.insert(
                    "agent_changes",
                    agent_id=self.scope.agent_id,
                    change_type=_TOOL_TO_CHANGE_TYPE.get(call.name, "manual"),
                    description=f"{call.name}: {content}",
                    triggered_by="keeper",
                    status="failed" if is_error else "applied",
                    diff_content=json.dumps(call.arguments, ensure_ascii=False)[:2000],
                )
                logger.info(
                    "tool.audit_written",
                    tool=call.name,
                    project_id=self.scope.project_id,
                    status=status,
                )
            except Exception as exc:
                logger.warning("tool.audit_write_failed", tool=call.name, error=str(exc))
            return

    async def _record_capability_usage_audit(self, call: ToolCall, result: dict) -> None:
        if self._session_factory is None:
            return

        capability_specs = resolve_tool_capability_specs(call.name)
        if not capability_specs:
            return

        status = "failed" if result.get("is_error", False) else "applied"
        result_preview = str(result.get("content", ""))[:200]
        capability_ids = [spec.id for spec in capability_specs]

        try:
            db = ScopedDB(self.scope, self._session_factory)
            await db.insert(
                "agent_changes",
                agent_id=self.scope.agent_id,
                change_type="capability_usage",
                description=(f"Capability use via {call.name}: {', '.join(capability_ids)}"),
                triggered_by="keeper",
                status=status,
                diff_content=json.dumps(
                    {
                        "audit_kind": "capability_usage",
                        "tool": call.name,
                        "capability_ids": capability_ids,
                        "capabilities": list(serialize_capability_specs(capability_specs)),
                        "arguments": call.arguments,
                        "result_preview": result_preview,
                    },
                    default=str,
                    ensure_ascii=False,
                    sort_keys=True,
                )[:2000],
            )
            logger.info(
                "tool.capability_audit_written",
                tool=call.name,
                capability_ids=capability_ids,
                project_id=self.scope.project_id,
                status=status,
            )
        except Exception as exc:
            logger.warning(
                "tool.capability_audit_failed",
                tool=call.name,
                capability_ids=capability_ids,
                error=str(exc),
            )

    async def _emit_hook(self, hook_name: str, payload: ToolHookPayload) -> None:
        if self._hook_manager is None:
            return
        await self._hook_manager.emit(hook_name, payload)

    def _current_hook_context(self) -> HookContext:
        if self._hook_context_provider is not None:
            return self._hook_context_provider()
        return HookContext(
            project_id=self.scope.project_id,
            agent_id=self.scope.agent_id,
            trace_id="",
            run_id="",
        )

    async def _maybe_suppress_notify_pm(self, call: ToolCall) -> ToolExecutionEnvelope | None:
        if call.name != _NOTIFY_PM_TOOL or self._session_factory is None:
            return None

        message = str(call.arguments.get("message") or "").strip()
        if not message:
            return None

        issue_key = self._notify_pm_issue_key(message)
        if self._last_notify_pm_issue_key == issue_key:
            logger.info(
                "tool.notify_pm_duplicate_suppressed",
                tool_use_id=call.id,
                agent_id=self.scope.agent_id,
                project_id=self.scope.project_id,
                source="in_memory",
            )
            return self._info_envelope(call, _NOTIFY_PM_DUPLICATE_TEXT)

        latest = await self._latest_notify_pm_audit()
        if latest is None:
            return None
        latest_issue_key = str(latest.get("issue_key") or "")
        if not latest_issue_key:
            latest_issue_key = self._notify_pm_issue_key(str(latest.get("message") or ""))
        if latest_issue_key != issue_key:
            return None
        if str(latest.get("status") or "").lower() not in {"applied", "suppressed"}:
            return None

        logger.info(
            "tool.notify_pm_duplicate_suppressed",
            tool_use_id=call.id,
            agent_id=self.scope.agent_id,
            project_id=self.scope.project_id,
            source="audit_log",
        )
        return self._info_envelope(call, _NOTIFY_PM_DUPLICATE_TEXT)

    async def _latest_notify_pm_audit(self) -> dict | None:
        if self._session_factory is None:
            return None

        db = ScopedDB(self.scope, self._session_factory)
        rows = await db.query("agent_changes", agent_id=self.scope.agent_id)
        matching = []
        for row in rows:
            payload = self._parse_notify_pm_audit(row.get("diff_content"))
            if payload is None:
                continue
            matching.append({**row, **payload})
        if not matching:
            return None
        matching.sort(
            key=lambda row: (
                str(row.get("created_at") or ""),
                int(row.get("id") or 0),
            )
        )
        return matching[-1]

    async def _record_notify_pm_audit(self, call: ToolCall, result: dict) -> None:
        if self._session_factory is None:
            return

        message = str(call.arguments.get("message") or "").strip()
        if not message:
            return

        status = "failed" if result.get("is_error", False) else "applied"
        full_content = str(result.get("content", "")).strip()
        content_preview = full_content[:200]
        if _NOTIFY_PM_DUPLICATE_TEXT in full_content:
            status = "suppressed"
        issue_key = self._notify_pm_issue_key(message)

        try:
            db = ScopedDB(self.scope, self._session_factory)
            await db.insert(
                "agent_changes",
                agent_id=self.scope.agent_id,
                change_type="manual",
                description=self._notify_pm_audit_description(
                    message=message,
                    full_content=full_content,
                    status=status,
                ),
                triggered_by="keeper",
                status=status,
                diff_content=json.dumps(
                    {
                        "tool": _NOTIFY_PM_AUDIT_TAG,
                        "message": message,
                        "message_fingerprint": self._notify_pm_fingerprint(message),
                        "issue_key": issue_key,
                        "result_preview": content_preview,
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                )[:2000],
            )
            if status in {"applied", "suppressed"}:
                self._last_notify_pm_issue_key = issue_key
            logger.info(
                "tool.notify_pm_audit_written",
                agent_id=self.scope.agent_id,
                project_id=self.scope.project_id,
                status=status,
            )
        except Exception as exc:
            logger.warning("tool.notify_pm_audit_failed", error=str(exc))

    @staticmethod
    def _notify_pm_fingerprint(message: str) -> str:
        normalized = " ".join(message.lower().split())
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    @staticmethod
    def _notify_pm_issue_key(message: str) -> str:
        normalized = " ".join(message.lower().split())
        normalized = re.sub(r"\d+(?:st|nd|rd|th|\+)?", "<num>", normalized)
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    @staticmethod
    def _notify_pm_audit_description(message: str, full_content: str, status: str) -> str:
        if full_content.startswith("[PM notification logged — no plugin configured]:"):
            return f"notify_pm: [PM notification logged — no plugin configured]: {message}"
        if status == "suppressed":
            return f"notify_pm: {_NOTIFY_PM_DUPLICATE_TEXT}: {message}"
        return f"notify_pm: {message}"

    @staticmethod
    def _parse_notify_pm_audit(diff_content: object) -> dict[str, str] | None:
        if not isinstance(diff_content, str) or not diff_content.strip():
            return None
        try:
            payload = json.loads(diff_content)
        except json.JSONDecodeError:
            return None
        if not isinstance(payload, dict):
            return None
        if payload.get("tool") != _NOTIFY_PM_AUDIT_TAG:
            return None
        return payload

    def _info_envelope(self, call: ToolCall, content: str) -> ToolExecutionEnvelope:
        return ToolExecutionEnvelope(
            tool_use_id=call.id,
            tool_name=call.name,
            content=content,
            artifact_class=classify_tool_artifact(call.name, content),
            raw_size_chars=len(content),
            metadata=self._build_execution_metadata(call=call, tool=self._tools.get(call.name)),
        )

    def _error_envelope(self, call: ToolCall, error: str) -> ToolExecutionEnvelope:
        content = f"Error: {error}"
        return ToolExecutionEnvelope(
            tool_use_id=call.id,
            tool_name=call.name,
            content=content,
            is_error=True,
            artifact_class=ToolArtifactClass.ERROR,
            raw_size_chars=len(content),
            metadata=self._build_execution_metadata(call=call, tool=self._tools.get(call.name)),
        )
