# pyright: reportIncompatibleMethodOverride=false
"""Scout tool implementations — run_skill, send_message, record_signal.

Scout tools are a restricted set: Scouts cannot create agents, modify config,
or deploy pipelines.  All DB writes go through the scope-bound ScopedDB.
"""

from __future__ import annotations

import contextvars
import json
from pathlib import Path
from typing import Any

import structlog

from hive.agent.memory_search import HybridMemorySearch
from hive.agent.tools.base import Tool, register_tool
from hive.config import load_group_config
from hive.db.scoped import ScopedDB
from hive.runtime_workspace import default_projects_root
from hive.skills.assignments import (
    SkillAssignment,
    find_skill_assignment,
    merge_assignment_input,
    normalize_skill_assignments,
)

logger = structlog.get_logger("hive.agent.tools.scout")

# Per-task flag: True when send_message fired at least once in this asyncio Task.
# asyncio.create_task() copies the current context, so each Scout task gets its
# own False default — no explicit reset required and no shared-state race condition.
send_message_fired: contextvars.ContextVar[bool] = contextvars.ContextVar("hive.send_message_fired", default=False)


# ---------------------------------------------------------------------------
# run_skill
# ---------------------------------------------------------------------------


@register_tool
class RunSkillTool(Tool):
    """Execute an installed Skill and return its result."""

    name = "run_skill"
    description = (
        "Execute an installed Skill to process the group message and produce a reply. "
        "Use this for intent classification, data queries, signal detection, etc."
    )

    def __init__(
        self,
        scope,
        pipeline=None,
        runtime_event_sink=None,
        installed_skills: list[SkillAssignment] | None = None,
        workspace: Path | None = None,
        **kwargs,
    ):
        self.scope = scope
        self._pipeline = pipeline  # SkillPipeline injected at construction; lazily created if None
        self._runtime_event_sink = runtime_event_sink
        self._installed_skills = normalize_skill_assignments(installed_skills)
        self._workspace = workspace or default_projects_root()

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "Name of the skill to execute",
                },
                "input_data": {
                    "type": "object",
                    "description": "Input data passed to the skill (message, context, config)",
                },
            },
            "required": ["skill_name", "input_data"],
        }

    async def execute(self, skill_name: str, input_data: dict, tool_use_id: str | None = None, **_: Any) -> str:
        # Local Chat rooms can update installed_skills after the room is created, so
        # refresh Scout skill assignments from runtime state before each execution.
        self._refresh_installed_skills_from_runtime_state()
        assignment = find_skill_assignment(self._installed_skills, skill_name)
        if assignment is None:
            return (
                f"Policy denied: skill '{skill_name}' is not installed for this Scout. "
                "Ask Keeper to install and assign it before running."
            )

        effective_input = merge_assignment_input(assignment, input_data)
        project_root = self._workspace / self.scope.project_id
        if self._pipeline is None:
            from hive.skills.pipeline import SkillPipeline
            from hive.skills.registry import SkillRegistry

            self._pipeline = SkillPipeline(
                registry=SkillRegistry.for_project(project_root),
                event_sink=self._runtime_event_sink,
            )
        elif hasattr(self._pipeline, "bind_event_sink"):
            self._pipeline.bind_event_sink(self._runtime_event_sink)

        run_kwargs: dict[str, Any] = {
            "skill_name": assignment.effective_template_name if assignment.local_path else skill_name,
            "input_data": effective_input,
            "scope": self.scope,
            "tool_use_id": tool_use_id,
        }
        if assignment is not None:
            run_kwargs["version"] = assignment.version
            run_kwargs["provenance"] = assignment.source
            if assignment.local_path:
                run_kwargs["skill_path"] = str(project_root / assignment.local_path)

        result = await self._pipeline.run_skill(
            **run_kwargs,
        )
        return json.dumps(result, ensure_ascii=False)

    def _refresh_installed_skills_from_runtime_state(self) -> None:
        group_id = self.scope.group_id
        if not isinstance(group_id, str) or not group_id:
            return
        try:
            group_config = load_group_config(
                self.scope.project_id,
                group_id,
                workspace=self._workspace,
            )
        except Exception:
            return
        installed_entries = group_config.get("installed_skills", [])
        if isinstance(installed_entries, list):
            self._installed_skills = normalize_skill_assignments(installed_entries)


# ---------------------------------------------------------------------------
# send_message
# ---------------------------------------------------------------------------


@register_tool
class SendMessageTool(Tool):
    """Send a proactive text message to the Scout's group chat."""

    name = "send_message"
    description = (
        "Proactively send a text message to the group chat. "
        "Use ONLY for unsolicited notifications or follow-up messages that are NOT "
        "the direct reply to the current user request. "
        "To reply to what the user just said, return your answer as plain text — "
        "do NOT call this tool for that."
    )

    def __init__(self, scope, feishu_client=None, im_adapter=None, **kwargs):
        self.scope = scope
        self._im_adapter = im_adapter or feishu_client  # Backward-compatible alias for older wiring.
        self._thread_id: str | None = None

    def bind_channel_context(self, *, im_adapter=None, thread_id: str | None = None) -> None:
        """Bind the current provider adapter and optional thread context for proactive sends."""
        if im_adapter is not None:
            self._im_adapter = im_adapter
        self._thread_id = thread_id

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Message text to send to the group",
                },
            },
            "required": ["text"],
        }

    async def execute(self, text: str, **_: Any) -> str:
        group_id = self.scope.group_id
        if group_id is None:
            return "Error: Scout scope has no group_id — cannot send message."

        if self._im_adapter is None:
            logger.info("send_message.no_client", group_id=group_id, preview=text[:80])
            result: str = f"[no IM adapter — message logged]: {text}"
        else:
            try:
                await self._im_adapter.send_text(group_id, text, thread_id=self._thread_id)
                logger.info("send_message.sent", group_id=group_id, length=len(text))
                result = f"Message sent to group {group_id}."
            except Exception as exc:
                logger.error("send_message.failed", group_id=group_id, error=str(exc))
                return f"Failed to send message: {exc}"

        send_message_fired.set(True)
        return result


# ---------------------------------------------------------------------------
# record_signal
# ---------------------------------------------------------------------------


@register_tool
class RecordSignalTool(Tool):
    """Write a signal record to the signal queue for Keeper to process."""

    name = "record_signal"
    description = (
        "Record project signals into the signal queue. "
        "Keeper will consume and process these signals later. "
        "Use this when a user reports a miss, error, or correction."
    )

    def __init__(self, scope, session_factory=None, **kwargs):
        self.scope = scope
        self.db = ScopedDB(scope, session_factory)

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "raw_content": {
                    "type": "string",
                    "description": "The user's raw signal message",
                },
                "signal_type": {
                    "type": "string",
                    "description": "Category of signal (e.g. 'miss', 'false_positive', 'correction')",
                },
                "severity": {
                    "type": "string",
                    "enum": ["low", "medium", "high"],
                    "description": "Severity of the issue reported",
                },
                "sender_id": {
                    "type": "string",
                    "description": "Feishu user ID of the person who raised the signal",
                },
                "sender_name": {
                    "type": "string",
                    "description": "Display name of the person who raised the signal",
                },
            },
            "required": ["raw_content"],
        }

    async def execute(
        self,
        raw_content: str,
        signal_type: str = "unclassified",
        severity: str = "medium",
        sender_id: str = "",
        sender_name: str = "",
        **_: Any,
    ) -> str:
        try:
            await self.db.insert(
                "signal_queue",
                agent_id=self.scope.agent_id,
                group_id=self.scope.group_id or "",
                sender_id=sender_id,
                sender_name=sender_name,
                raw_content=raw_content,
                signal_type=signal_type,
                severity=severity,
                processed=False,
            )
            logger.info(
                "record_signal.recorded",
                project_id=self.scope.project_id,
                group_id=self.scope.group_id,
                signal_type=signal_type,
            )
            return f"Signal recorded (type: {signal_type}, severity: {severity}). Keeper will review it."
        except Exception as exc:
            logger.error("record_signal.failed", error=str(exc))
            return f"Failed to record signals: {exc}"


@register_tool
class RecallMemoryTool(Tool):
    """Search persisted long-term memory for relevant historical context."""

    name = "recall_memory"
    description = (
        "Search long-term memory for relevant historical context, including older logs "
        "and prior project notes. Use this when you need past decisions, context, or "
        "facts that may not be in the current prompt."
    )

    @classmethod
    def is_concurrency_safe(cls, arguments: dict) -> bool:
        return True

    def __init__(self, scope, session_factory=None, **kwargs):
        self.scope = scope
        self._search = HybridMemorySearch(scope, session_factory=session_factory)

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "What historical memory to search for",
                },
                "top_k": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "description": "Maximum number of matching memory chunks to return",
                    "default": 5,
                },
            },
            "required": ["query"],
        }

    async def execute(self, query: str, top_k: int = 5, **_: Any) -> str:
        results = await self._search.search(query, top_k=top_k)
        if not results:
            return "No matching long-term memory found."
        return "\n\n".join(f"[{item.source_file}] {item.chunk_text}" for item in results)
