from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from hive.agent.run_state import (
    CompletedToolCallRecord,
    PendingApprovalRef,
    RunStatePayloadError,
    RunStateStatus,
    RunStateStore,
    build_completed_tool_call_record,
    build_pending_tool_call,
    normalize_message_snapshot,
)
from hive.agent.scope import AgentScope
from hive.db.models import AgentRunState


@dataclass(slots=True)
class _FakeScopedDB:
    scope: AgentScope
    rows: dict[str, dict]
    events: list[dict]
    updates: list[dict]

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
        run_id = str(filters["run_id"])
        row = self.rows.get(run_id)
        if row is None or row["project_id"] != self.scope.project_id:
            return []
        return [row]

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        self.updates.append({"table": table, "row_id": row_id, **data})
        if table == "agent_run_states":
            row = self.rows[str(row_id)]
            row.update(data)
            return
        if table == "agent_runs":
            return
        raise AssertionError(f"unexpected update table {table}")


def _db(project_id: str = "proj_run_state") -> _FakeScopedDB:
    return _FakeScopedDB(
        scope=AgentScope(project_id=project_id, agent_id=f"keeper:{project_id}"),
        rows={},
        events=[],
        updates=[],
    )


def test_agent_run_state_model_exists_with_required_columns() -> None:
    columns = {column.key for column in AgentRunState.__table__.columns}

    assert AgentRunState.__tablename__ == "agent_run_states"
    assert {
        "id",
        "run_id",
        "trace_id",
        "project_id",
        "agent_id",
        "status",
        "state_jsonb",
        "expires_at",
    }.issubset(columns)


@pytest.mark.asyncio
async def test_run_state_store_creates_loads_and_bounds_message_snapshot() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    large_secret = "sk-" + "x" * 32

    state = await store.create(
        run_id="run_1",
        agent_id="keeper:proj_run_state",
        trace_id="trace_1",
        original_input=f"hello {large_secret}",
        messages=[
            {"role": "user", "content": f"token={large_secret}"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tool_1",
                        "type": "function",
                        "function": {"name": "query_data", "arguments": '{"sql":"select 1"}'},
                    }
                ],
            },
        ],
    )

    loaded = await store.load("run_1")

    assert loaded == state
    assert loaded is not None
    assert loaded.status is RunStateStatus.RUNNING
    assert loaded.messages[0].content == "[REDACTED]"
    assert loaded.original_input_preview == "hello [REDACTED]"
    assert loaded.messages[1].tool_calls[0].tool_use_id == "tool_1"
    assert loaded.messages[1].tool_calls[0].tool_name == "query_data"
    assert db.events[0]["event_type"] == "run_state_created"
    assert db.rows["run_1"]["state_jsonb"]["event_sequence"] == 1


@pytest.mark.asyncio
async def test_run_state_interrupt_resume_complete_transitions_and_events() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    expires_at = datetime.now(UTC) + timedelta(minutes=15)
    state = await store.create(
        run_id="run_approval",
        agent_id="keeper:proj_run_state",
        trace_id="trace_approval",
        original_input="apply patch",
        expires_at=expires_at,
    )
    pending_call = build_pending_tool_call(
        run_id=state.run_id,
        turn=1,
        tool_use_id="tool_apply_patch",
        tool_name="apply_dev_task_patch",
        arguments={"task_id": "task_1", "patch": "diff --git a/file b/file"},
        approval_request_id="approval_1",
    )
    approval = PendingApprovalRef(
        approval_request_id="approval_1",
        tool_use_id="tool_apply_patch",
        approval_surface="dev_task_patch",
        reason="operator review required",
        expires_at=expires_at,
    )

    interrupted = await store.interrupt(
        state,
        pending_tool_calls=(pending_call,),
        pending_approvals=(approval,),
        awaiting_approval=True,
    )
    running = await store.mark_running(interrupted)
    completed_record = build_completed_tool_call_record(
        pending_call=pending_call,
        result_content="Patch applied successfully",
    )
    with_ledger = await store.add_completed_tool_call(running, completed_record)
    completed = await store.complete(with_ledger)
    loaded = await store.load("run_approval")

    assert interrupted.status is RunStateStatus.AWAITING_APPROVAL
    assert running.status is RunStateStatus.RUNNING
    assert completed.status is RunStateStatus.COMPLETED
    assert loaded is not None
    assert loaded.completed_tool_call_ids == ("tool_apply_patch",)
    assert loaded.completed_tool_calls[0].idempotency_key == pending_call.idempotency_key
    assert [event["event_type"] for event in db.events] == [
        "run_state_created",
        "run_state_interrupted",
        "run_state_resumed",
        "run_state_completed_tool_call_recorded",
        "run_state_completed",
    ]
    assert [event["sequence_no"] for event in db.events] == [1, 2, 3, 4, 5]
    assert any(
        update["table"] == "agent_runs" and update["status"] == "completed"
        for update in db.updates
    )


@pytest.mark.asyncio
async def test_run_state_failed_and_expired_states_are_typed() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]

    state = await store.create(
        run_id="run_fail",
        agent_id="keeper:proj_run_state",
        trace_id="trace_fail",
        original_input="fail",
    )
    failed = await store.fail(state, error_message="provider timeout " + "x" * 1_000)

    expiring = await store.create(
        run_id="run_expire",
        agent_id="keeper:proj_run_state",
        trace_id="trace_expire",
        original_input="wait",
    )
    expired = await store.expire(expiring, reason="approval expired")

    assert failed.status is RunStateStatus.FAILED
    assert failed.error_message is not None
    assert len(failed.error_message) <= 500
    assert expired.status is RunStateStatus.EXPIRED


@pytest.mark.asyncio
async def test_run_state_load_rejects_malformed_payload() -> None:
    db = _db()
    db.rows["run_bad"] = {
        "project_id": db.scope.project_id,
        "run_id": "run_bad",
        "state_jsonb": {"status": "not-a-real-status"},
    }
    store = RunStateStore(db)  # type: ignore[arg-type]

    with pytest.raises(RunStatePayloadError):
        await store.load("run_bad")


def test_completed_tool_call_ledger_dedupes_by_tool_use_id() -> None:
    pending = build_pending_tool_call(
        run_id="run_ledger",
        turn=2,
        tool_use_id="tool_1",
        tool_name="notify_pm",
        arguments={"message": "first"},
    )
    first = CompletedToolCallRecord(
        tool_use_id="tool_1",
        tool_name="notify_pm",
        idempotency_key=pending.idempotency_key,
        result_preview="sent once",
    )
    second = first.model_copy(update={"result_preview": "sent once again"})

    from hive.agent.run_state import RunState

    state = RunState(project_id="proj", agent_id="keeper:proj", run_id="run_ledger")
    updated = state.with_completed_tool_call(first).with_completed_tool_call(second)

    assert updated.completed_tool_call_ids == ("tool_1",)
    assert len(updated.completed_tool_calls) == 1
    assert updated.completed_tool_calls[0].result_preview == "sent once again"


def test_normalize_message_snapshot_rejects_malformed_roles() -> None:
    with pytest.raises(RunStatePayloadError):
        normalize_message_snapshot([{"role": "developer", "content": "not resumable"}])
