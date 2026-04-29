from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from hive.agent.run_state import (
    PendingApprovalRef,
    RunResumeConflictError,
    RunResumeRequest,
    RunResumeStatus,
    RunStateError,
    RunStateStatus,
    RunStateStore,
    build_completed_tool_call_record,
    build_pending_tool_call,
)
from hive.agent.scope import AgentScope
from hive.governance.approval_results import (
    ToolApprovalResult,
    ToolApprovalStatus,
    rejected_tool_approval_result,
)


@dataclass(slots=True)
class _FakeScopedDB:
    scope: AgentScope
    rows: dict[str, dict]
    events: list[dict]
    compare_fail_after_apply_once: bool = False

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
        if row is None or row["project_id"] != self.scope.project_id:
            return []
        return [row]

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        if table == "agent_run_states":
            self.rows[str(row_id)].update(data)
            return
        if table == "agent_runs":
            return
        raise AssertionError(f"unexpected update table {table}")

    async def compare_and_update_one(
        self,
        table: str,
        row_id: object,
        *,
        expected: dict[str, object],
        data: dict[str, object],
    ) -> bool:
        if table != "agent_run_states":
            raise AssertionError(f"unexpected compare/update table {table}")
        row = self.rows[str(row_id)]
        if any(row.get(key) != value for key, value in expected.items()):
            return False
        row.update(data)
        if self.compare_fail_after_apply_once:
            self.compare_fail_after_apply_once = False
            return False
        return True


def _db() -> _FakeScopedDB:
    return _FakeScopedDB(
        scope=AgentScope(project_id="proj_resume", agent_id="keeper:proj_resume"),
        rows={},
        events=[],
    )


async def _interrupted_store_state(
    store: RunStateStore,
    *,
    run_id: str = "run_resume",
    approval_request_id: str = "approval_patch",
    tool_use_id: str = "tool_patch",
    expires_at: datetime | None = None,
):
    state = await store.create(
        run_id=run_id,
        agent_id="keeper:proj_resume",
        trace_id=f"trace_{run_id}",
        original_input="apply a risky patch",
        messages=[
            {"role": "user", "content": "apply a risky patch"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": tool_use_id,
                        "type": "function",
                        "function": {"name": "apply_dev_task_patch", "arguments": '{"task_id":"task_1"}'},
                    }
                ],
            },
        ],
    )
    pending_call = build_pending_tool_call(
        run_id=run_id,
        turn=1,
        tool_use_id=tool_use_id,
        tool_name="apply_dev_task_patch",
        arguments={"task_id": "task_1"},
        approval_request_id=approval_request_id,
    )
    return await store.interrupt(
        state,
        pending_tool_calls=(pending_call,),
        pending_approvals=(
            PendingApprovalRef(
                approval_request_id=approval_request_id,
                tool_use_id=tool_use_id,
                approval_surface="dev_task_patch",
                reason="patch apply requires PM review",
                expires_at=expires_at,
            ),
        ),
        messages=state.messages,
        awaiting_approval=True,
    )


def _resume_request(
    *,
    run_id: str = "run_resume",
    approval_request_id: str = "approval_patch",
    tool_use_id: str = "tool_patch",
    status: ToolApprovalStatus = ToolApprovalStatus.REJECTED,
    message: str = "The operator rejected this tool call. Replan safely.",
) -> RunResumeRequest:
    return RunResumeRequest(
        run_id=run_id,
        approval_request_id=approval_request_id,
        tool_use_id=tool_use_id,
        approval_result=ToolApprovalResult(
            tool_use_id=tool_use_id,
            approval_request_id=approval_request_id,
            status=status,
            model_visible_message=message,
            reason=f"test_{status.value}",
        ),
    )


@pytest.mark.asyncio
async def test_resume_request_records_valid_pending_approval_result() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    await _interrupted_store_state(store)

    resume = await store.resume_with_approval_result(_resume_request())
    loaded = await store.load("run_resume")

    assert resume.status is RunResumeStatus.RESUMED
    assert resume.state is not None
    assert resume.state.status is RunStateStatus.RUNNING
    assert resume.pending_tool_call is not None
    assert resume.pending_tool_call.tool_use_id == "tool_patch"
    assert loaded is not None
    assert loaded.pending_approvals == ()
    assert loaded.pending_tool_calls == ()
    assert loaded.approval_results[0].status is ToolApprovalStatus.REJECTED
    assert loaded.messages[-1].role == "tool"
    assert loaded.messages[-1].tool_use_id == "tool_patch"


@pytest.mark.asyncio
async def test_resume_request_rejects_approved_unreplayable_pending_arguments_without_mutation() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    state = await store.create(
        run_id="run_unreplayable",
        agent_id="keeper:proj_resume",
        trace_id="trace_unreplayable",
        original_input="apply a large patch",
    )
    pending_call = build_pending_tool_call(
        run_id=state.run_id,
        turn=1,
        tool_use_id="tool_large",
        tool_name="apply_dev_task_patch",
        arguments={"patch": "x" * 1_300},
        approval_request_id="approval_large",
    )
    assert pending_call.arguments_truncated is True
    await store.interrupt(
        state,
        pending_tool_calls=(pending_call,),
        pending_approvals=(
            PendingApprovalRef(
                approval_request_id="approval_large",
                tool_use_id="tool_large",
                approval_surface="dev_task_patch",
                reason="patch apply requires PM review",
            ),
        ),
        awaiting_approval=True,
    )

    resume = await store.resume_with_approval_result(
        _resume_request(
            run_id="run_unreplayable",
            approval_request_id="approval_large",
            tool_use_id="tool_large",
            status=ToolApprovalStatus.APPROVED,
            message="Approved.",
        )
    )
    loaded = await store.load("run_unreplayable")

    assert resume.status is RunResumeStatus.FAILED
    assert loaded is not None
    assert loaded.status is RunStateStatus.AWAITING_APPROVAL
    assert loaded.approval_results == ()
    assert loaded.pending_tool_calls[0].tool_use_id == "tool_large"


@pytest.mark.asyncio
async def test_resume_request_rejects_terminal_run_state_without_mutation() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    state = await store.create(
        run_id="run_terminal",
        agent_id="keeper:proj_resume",
        trace_id="trace_terminal",
        original_input="done",
    )
    await store.complete(state)

    resume = await store.resume_with_approval_result(_resume_request(run_id="run_terminal"))
    loaded = await store.load("run_terminal")

    assert resume.status is RunResumeStatus.TERMINAL
    assert loaded is not None
    assert loaded.status is RunStateStatus.COMPLETED
    assert loaded.approval_results == ()


@pytest.mark.asyncio
async def test_resume_request_requires_matching_pending_approval_and_tool_call() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    await _interrupted_store_state(store)

    missing_approval = await store.resume_with_approval_result(
        _resume_request(approval_request_id="approval_missing")
    )
    mismatched_tool = await store.resume_with_approval_result(_resume_request(tool_use_id="tool_other"))

    assert missing_approval.status is RunResumeStatus.MISMATCH
    assert mismatched_tool.status is RunResumeStatus.MISMATCH
    loaded = await store.load("run_resume")
    assert loaded is not None
    assert loaded.pending_approvals[0].approval_request_id == "approval_patch"
    assert loaded.pending_tool_calls[0].tool_use_id == "tool_patch"
    assert loaded.approval_results == ()


@pytest.mark.asyncio
async def test_resume_request_records_expired_result_for_expired_pending_approval() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    now = datetime(2026, 4, 28, tzinfo=UTC)
    await _interrupted_store_state(store, expires_at=now - timedelta(seconds=1))

    resume = await store.resume_with_approval_result(_resume_request(), now=now)
    loaded = await store.load("run_resume")

    assert resume.status is RunResumeStatus.EXPIRED
    assert loaded is not None
    assert loaded.status is RunStateStatus.RUNNING
    assert loaded.pending_approvals == ()
    assert loaded.pending_tool_calls == ()
    assert loaded.approval_results[0].status is ToolApprovalStatus.EXPIRED
    assert "expired" in loaded.messages[-1].content


@pytest.mark.asyncio
async def test_resume_request_duplicate_same_decision_is_idempotent() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    await _interrupted_store_state(store)
    request = _resume_request()

    first = await store.resume_with_approval_result(request)
    event_count = len(db.events)
    duplicate = await store.resume_with_approval_result(request)
    loaded = await store.load("run_resume")

    assert first.status is RunResumeStatus.RESUMED
    assert duplicate.status is RunResumeStatus.ALREADY_RECORDED
    assert len(db.events) == event_count
    assert loaded is not None
    assert len(loaded.approval_results) == 1
    assert [message.role for message in loaded.messages[-2:]] == ["assistant", "tool"]


@pytest.mark.asyncio
async def test_resume_request_losing_distributed_claim_is_idempotent_without_second_event() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    await _interrupted_store_state(store)
    event_count = len(db.events)
    db.compare_fail_after_apply_once = True

    duplicate = await store.resume_with_approval_result(_resume_request())
    loaded = await store.load("run_resume")

    assert duplicate.status is RunResumeStatus.ALREADY_RECORDED
    assert duplicate.approval_result is not None
    assert duplicate.approval_result.status is ToolApprovalStatus.REJECTED
    assert loaded is not None
    assert loaded.status is RunStateStatus.RUNNING
    assert len(loaded.approval_results) == 1
    assert len(db.events) == event_count


@pytest.mark.asyncio
async def test_expired_resume_losing_distributed_claim_returns_expired_idempotently() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    now = datetime(2026, 4, 28, tzinfo=UTC)
    await _interrupted_store_state(store, expires_at=now - timedelta(seconds=1))
    event_count = len(db.events)
    db.compare_fail_after_apply_once = True

    duplicate = await store.resume_with_approval_result(_resume_request(), now=now)
    loaded = await store.load("run_resume")

    assert duplicate.status is RunResumeStatus.EXPIRED
    assert duplicate.approval_result is not None
    assert duplicate.approval_result.status is ToolApprovalStatus.EXPIRED
    assert loaded is not None
    assert loaded.status is RunStateStatus.RUNNING
    assert loaded.approval_results[0].status is ToolApprovalStatus.EXPIRED
    assert len(db.events) == event_count


@pytest.mark.asyncio
async def test_resume_request_conflicting_duplicate_decision_fails_loudly() -> None:
    db = _db()
    store = RunStateStore(db)  # type: ignore[arg-type]
    await _interrupted_store_state(store)
    await store.resume_with_approval_result(_resume_request())

    with pytest.raises(RunResumeConflictError):
        await store.resume_with_approval_result(
            _resume_request(
                status=ToolApprovalStatus.REQUIRES_MORE_CONTEXT,
                message="Need a safer preview before approval.",
            )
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
