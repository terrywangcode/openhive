from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from hive.agent.run_state import (
    PendingApprovalRef,
    RunStateError,
    RunStateStore,
    build_completed_tool_call_record,
    build_pending_tool_call,
)
from hive.agent.scope import AgentScope
from hive.governance.approval_results import rejected_tool_approval_result


@dataclass(slots=True)
class _FakeScopedDB:
    scope: AgentScope
    rows: dict[str, dict]
    events: list[dict]

    async def insert(self, table: str, **data: object) -> dict:
        if table == "agent_run_states":
            row = {**data, "project_id": self.scope.project_id}
            self.rows[str(data["run_id"])] = row
            return row
        if table == "agent_run_events":
            row = {**data, "project_id": self.scope.project_id}
            self.events.append(row)
            return row
        raise AssertionError(f"unexpected insert table {table}")

    async def query(self, table: str, **filters: object) -> list[dict]:
        assert table == "agent_run_states"
        row = self.rows.get(str(filters["run_id"]))
        return [row] if row is not None else []

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        if table == "agent_run_states":
            self.rows[str(row_id)].update(data)
            return
        if table == "agent_runs":
            return
        raise AssertionError(f"unexpected update table {table}")


def _db() -> _FakeScopedDB:
    return _FakeScopedDB(
        scope=AgentScope(project_id="proj_resume", agent_id="keeper:proj_resume"),
        rows={},
        events=[],
    )


@pytest.mark.asyncio
async def test_rejected_approval_result_is_persisted_as_resume_visible_tool_message() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    expires_at = datetime.now(UTC) + timedelta(minutes=15)
    state = await store.create(
        run_id="run_resume",
        agent_id="keeper:proj_resume",
        trace_id="trace_resume",
        original_input="apply a risky patch",
        messages=[
            {"role": "user", "content": "apply a risky patch"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tool_patch",
                        "type": "function",
                        "function": {"name": "apply_dev_task_patch", "arguments": '{"task_id":"task_1"}'},
                    }
                ],
            },
        ],
    )
    pending_call = build_pending_tool_call(
        run_id="run_resume",
        turn=1,
        tool_use_id="tool_patch",
        tool_name="apply_dev_task_patch",
        arguments={"task_id": "task_1"},
        approval_request_id="approval_patch",
    )
    completed_call = build_pending_tool_call(
        run_id="run_resume",
        turn=0,
        tool_use_id="tool_done",
        tool_name="notify_pm",
        arguments={"message": "already notified"},
    )
    state = await store.add_completed_tool_call(
        state,
        build_completed_tool_call_record(pending_call=completed_call, result_content="sent"),
    )
    interrupted = await store.interrupt(
        state,
        pending_tool_calls=(pending_call,),
        pending_approvals=(
            PendingApprovalRef(
                approval_request_id="approval_patch",
                tool_use_id="tool_patch",
                approval_surface="dev_task_patch",
                reason="patch apply requires PM review",
                expires_at=expires_at,
            ),
        ),
        messages=state.messages,
        awaiting_approval=True,
    )

    result = rejected_tool_approval_result(
        tool_use_id="tool_patch",
        approval_request_id="approval_patch",
        operator_comment="do not expose secret=private-review-note",
    )
    resumed = await store.record_approval_result(interrupted, result)
    loaded = await store.load("run_resume")

    assert loaded is not None
    assert resumed.pending_approvals == ()
    assert resumed.pending_tool_calls == ()
    assert loaded.completed_tool_call_ids == ("tool_done",)
    assert loaded.approval_results[0].status.value == "rejected"
    assert loaded.approval_results[0].audit_metadata["operator_comment"] == "do not expose [REDACTED]"
    assert loaded.messages[-2].role == "assistant"
    assert loaded.messages[-2].tool_calls[0].tool_use_id == "tool_patch"
    assert loaded.messages[-1].role == "tool"
    assert loaded.messages[-1].tool_use_id == "tool_patch"
    assert "rejected" in loaded.messages[-1].content
    assert "private-review-note" not in loaded.messages[-1].content
    assert db.events[-1]["event_type"] == "run_state_approval_result_recorded"


@pytest.mark.asyncio
async def test_approval_result_does_not_resume_terminal_run_state() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    state = await store.create(
        run_id="run_terminal",
        agent_id="keeper:proj_resume",
        trace_id="trace_terminal",
        original_input="done",
    )
    completed = await store.complete(state)
    result = rejected_tool_approval_result(
        tool_use_id="tool_done",
        approval_request_id="approval_done",
    )

    with pytest.raises(RunStateError):
        await store.record_approval_result(completed, result)
