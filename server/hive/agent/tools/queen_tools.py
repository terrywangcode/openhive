# pyright: reportIncompatibleMethodOverride=false
"""Queen tool implementations — platform-level monitoring and remediation.

Queen operates at scope project_id=__platform__ and can observe all projects.
These tools give her cross-project visibility through the AgentPool and a
raw session_factory (bypassing ScopedDB, which would filter to __platform__).

All tools are registered via @register_tool.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import structlog

from hive.agent.tools.base import Tool, register_tool
from hive.tracing import get_run_id, get_trace_id

logger = structlog.get_logger("hive.agent.tools.queen")

# Threshold: agents silent longer than this are flagged as potentially stuck.
_SILENT_THRESHOLD_SECONDS = 30 * 60


async def _write_change(
    *,
    session_factory,
    project_id: str | None,
    agent_id: str,
    description: str,
    diff_content: str,
) -> None:
    """Persist one audit row for a Queen action or anomaly."""
    if session_factory is None:
        return

    from hive.db.models import AgentChange

    async with session_factory() as session:
        session.add(
            AgentChange(
                project_id=project_id,
                agent_id=agent_id,
                change_type="manual",
                description=description,
                diff_content=diff_content,
                triggered_by="system",
                status="applied",
                created_at=datetime.now(UTC).replace(tzinfo=None),
            )
        )
        await session.commit()


# ---------------------------------------------------------------------------
# check_platform_health
# ---------------------------------------------------------------------------


@register_tool
class CheckPlatformHealthTool(Tool):
    """Inspect the live status of all Keeper and Scout agents."""

    name = "check_platform_health"
    description = (
        "Check the health of all active agents on the platform. "
        "Reports idle time per agent and flags any that have been silent for more than 30 minutes."
    )

    def __init__(self, scope, pool=None, **kwargs: Any) -> None:
        self.scope = scope
        self._pool = pool
        self._session_factory = kwargs.get("session_factory")

    def parameters_schema(self) -> dict:
        return {"type": "object", "properties": {}}

    async def execute(self, **_: Any) -> str:
        if self._pool is None:
            return "Pool not available — cannot check agent status."

        agents: list[dict] = await self._pool.list_agents()

        if not agents:
            return "No agents currently active on the platform."

        silent = [a for a in agents if a["idle_seconds"] > _SILENT_THRESHOLD_SECONDS]

        lines = [f"Platform health — {len(agents)} active agent(s):"]
        for agent in agents:
            idle_min = agent["idle_seconds"] // 60
            flag = " [SILENT >30m]" if agent["idle_seconds"] > _SILENT_THRESHOLD_SECONDS else ""
            lines.append(
                f"  {agent['agent_id']} ({agent['role']}) — idle {idle_min}m{flag}"
            )

        if silent:
            ids = ", ".join(a["agent_id"] for a in silent)
            lines.append(f"\nALERT: {len(silent)} agent(s) silent >30 min: {ids}")
            lines.append("Consider restarting stuck Keepers with the restart_keeper tool.")
            await _write_change(
                session_factory=self._session_factory,
                project_id=None,
                agent_id=self.scope.agent_id,
                description=(
                    f"Queen detected {len(silent)} silent agent(s) during platform heartbeat."
                ),
                diff_content=(
                    f"event=platform_health_alert\n"
                    f"run_id={get_run_id() or ''}\n"
                    f"trace_id={get_trace_id() or ''}\n"
                    f"silent_agents={ids}"
                ),
            )
        else:
            lines.append("\nAll agents healthy.")

        logger.info(
            "queen_tool.check_platform_health",
            total=len(agents),
            silent=len(silent),
        )
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# aggregate_metrics
# ---------------------------------------------------------------------------


@register_tool
class AggregatePlatformMetricsTool(Tool):
    """Aggregate platform-wide token usage from the agent_metrics table."""

    name = "aggregate_metrics"
    description = (
        "Aggregate platform-wide token usage and run counts from the agent_metrics table. "
        "Provide the number of hours to look back (default 24)."
    )

    def __init__(self, scope, session_factory=None, **kwargs: Any) -> None:
        self.scope = scope
        self._session_factory = session_factory

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "hours": {
                    "type": "integer",
                    "description": "Look-back window in hours (default 24)",
                    "default": 24,
                }
            },
        }

    async def execute(self, hours: int = 24, **_: Any) -> str:
        if self._session_factory is None:
            return "Database not available — cannot aggregate metrics."

        from sqlalchemy import select

        from hive.db.models import AgentMetric

        cutoff = datetime.now(UTC) - timedelta(hours=hours)

        async with self._session_factory() as session:
            result = await session.execute(
                select(AgentMetric).where(
                    AgentMetric.metric_type == "token_usage",
                    AgentMetric.created_at >= cutoff,
                )
            )
            metrics = result.scalars().all()

        total_input = sum(
            m.value.get("input_tokens", 0)
            for m in metrics
            if isinstance(m.value, dict)
        )
        total_output = sum(
            m.value.get("output_tokens", 0)
            for m in metrics
            if isinstance(m.value, dict)
        )
        total_tokens = total_input + total_output
        run_count = len(metrics)

        logger.info(
            "queen_tool.aggregate_metrics",
            hours=hours,
            runs=run_count,
            total_tokens=total_tokens,
        )
        return (
            f"Platform metrics (last {hours}h):\n"
            f"  Runs recorded: {run_count}\n"
            f"  Token usage: {total_input:,} input + {total_output:,} output"
            f" = {total_tokens:,} total"
        )


# ---------------------------------------------------------------------------
# restart_keeper
# ---------------------------------------------------------------------------


@register_tool
class RestartKeeperTool(Tool):
    """Release a Keeper from the pool so it re-initializes on the next message."""

    name = "restart_keeper"
    description = (
        "Restart a stuck Keeper agent by releasing it from the pool. "
        "The Keeper will be re-created automatically the next time a message arrives. "
        "Provide the project_id of the project whose Keeper needs restarting."
    )

    def __init__(self, scope, pool=None, **kwargs: Any) -> None:
        self.scope = scope
        self._pool = pool
        self._session_factory = kwargs.get("session_factory")

    def parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "project_id": {
                    "type": "string",
                    "description": "The project_id whose Keeper should be restarted",
                }
            },
            "required": ["project_id"],
        }

    async def execute(self, project_id: str, **_: Any) -> str:
        if self._pool is None:
            return "Pool not available — cannot restart Keeper."

        agent_id = f"keeper:{project_id}"
        await self._pool.release(agent_id)
        diff_content = (
            f"event=restart_keeper\n"
            f"run_id={get_run_id() or ''}\n"
            f"trace_id={get_trace_id() or ''}\n"
            f"project_id={project_id}\n"
            f"released_agent_id={agent_id}"
        )
        await _write_change(
            session_factory=self._session_factory,
            project_id=None,
            agent_id=self.scope.agent_id,
            description=(
                f"Queen restarted Keeper for project '{project_id}' after silent-agent detection."
            ),
            diff_content=diff_content,
        )
        await _write_change(
            session_factory=self._session_factory,
            project_id=project_id,
            agent_id=self.scope.agent_id,
            description=(
                "Queen restarted this project's Keeper after silent-agent detection."
            ),
            diff_content=diff_content,
        )

        logger.info(
            "queen_tool.restart_keeper",
            project_id=project_id,
            agent_id=agent_id,
        )
        return (
            f"Keeper for project '{project_id}' released from pool. "
            "It will re-initialize automatically on the next incoming message."
        )
