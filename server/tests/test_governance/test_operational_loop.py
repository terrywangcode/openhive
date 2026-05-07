"""Tests for pack-scoped deterministic operational signal loop processing."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from hive.governance.operational_loop import OperationalActionLoopService


class FakeScopedDB:
    def __init__(self) -> None:
        self.rows: dict[str, list[dict[str, Any]]] = {
            "signal_queue": [],
            "source_bindings": [],
            "normalized_source_events": [],
            "agent_changes": [],
            "operational_findings": [],
            "operational_action_proposals": [],
            "operational_action_audit_events": [],
            "operational_signal_pack_runs": [],
            "operational_pack_installations": [],
            "project_entities": [],
            "project_entity_aliases": [],
        }
        self.next_ids = {
            "agent_changes": 100,
            "operational_findings": 200,
            "operational_action_proposals": 300,
            "operational_action_audit_events": 400,
            "operational_signal_pack_runs": 500,
        }
        self.updated_signal_ids: list[int] = []

    async def query(self, table: str, **filters: object) -> list[dict[str, Any]]:
        return [
            row
            for row in self.rows[table]
            if all(row.get(key) == value for key, value in filters.items())
        ]

    async def get_by_id(self, table: str, row_id: object) -> dict[str, Any] | None:
        for row in self.rows[table]:
            if row.get("id") == row_id:
                return row
        return None

    async def insert(self, table: str, **data: object) -> dict[str, Any]:
        row_id = self.next_ids.get(table)
        row = dict(data)
        if row_id is not None:
            row = {"id": row_id, **row}
            self.next_ids[table] = row_id + 1
        self.rows[table].append(row)
        return row

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        for row in self.rows[table]:
            if row.get("id") == row_id:
                row.update(data)
                if table == "signal_queue":
                    self.updated_signal_ids.append(int(row_id))
                return
        raise AssertionError(f"missing {table} row {row_id!r}")


def _write_pack(packs_root: Path, pack_id: str, *, keyword: str = "renewal") -> None:
    (packs_root / f"{pack_id}.yaml").write_text(
        f"""
operational_pack:
  schema_version: operational_pack.v1
  id: {pack_id}
  version: 1.0.0
  display_name: {pack_id}
  description: Fixture pack.
  rules:
    - id: {pack_id}_rule
      rule_type: single_signal_match
      match:
        any_keywords: [{keyword}]
      finding_template:
        title: {pack_id} finding
        summary: {pack_id} summary
        severity: high
      evidence_template:
        why_it_matters: Fixture evidence.
      action_template:
        type: create_review_task
        title: Review {pack_id}
        summary: Create a review task.
        application_path: actions/{pack_id}.md
""",
        encoding="utf-8",
    )


def _seed_source_signal(
    db: FakeScopedDB,
    *,
    signal_id: int = 1,
    binding_id: str | None = "source_binding_1",
    binding_enabled: bool = True,
    binding_pack_ids: list[str] | None = None,
    raw_content: str = "Renewal risk appeared in the source.",
) -> None:
    if binding_id is not None:
        db.rows["source_bindings"].append(
            {
                "id": binding_id,
                "connector_id": "fixture.source",
                "enabled": binding_enabled,
                "pack_ids": binding_pack_ids if binding_pack_ids is not None else ["pack_alpha"],
            }
        )
    db.rows["signal_queue"].append(
        {
            "id": signal_id,
            "project_id": "demo",
            "group_id": "fixture-feed",
            "raw_content": raw_content,
            "signal_type": "fixture",
            "sender_name": "Fixture source",
            "extra": {"source_binding_id": binding_id, "pack_ids": binding_pack_ids or []},
            "processed": False,
            "created_at": datetime(2026, 5, 5, 12, 0, tzinfo=UTC),
        }
    )
    db.rows["normalized_source_events"].append(
        {
            "id": 10 + signal_id,
            "signal_id": signal_id,
            "source_binding_id": binding_id,
        }
    )


@pytest.mark.asyncio
async def test_loop_processes_only_enabled_pack_ids_for_source_binding(tmp_path: Path) -> None:
    _write_pack(tmp_path, "pack_alpha")
    _write_pack(tmp_path, "pack_beta")
    db = FakeScopedDB()
    _seed_source_signal(db, binding_pack_ids=["pack_alpha", "pack_beta"])

    result = await OperationalActionLoopService(
        project_id="demo",
        db=db,  # type: ignore[arg-type]
        packs_root=tmp_path,
        enabled_pack_ids=["pack_alpha"],
    ).process_signal(1)

    assert result.processed_signal_ids == (1,)
    assert [run.pack_id for run in result.pack_runs] == ["pack_alpha"]
    assert result.pack_runs[0].status == "matched"
    assert len(db.rows["agent_changes"]) == 1
    assert db.rows["operational_signal_pack_runs"][0]["status"] == "matched"
    assert db.rows["signal_queue"][0]["processed"] is True


@pytest.mark.asyncio
async def test_loop_uses_project_pack_installations_before_config_fallback(tmp_path: Path) -> None:
    _write_pack(tmp_path, "pack_alpha")
    _write_pack(tmp_path, "pack_beta")
    db = FakeScopedDB()
    db.rows["operational_pack_installations"].extend(
        [
            {"id": "install_alpha", "pack_id": "pack_alpha", "enabled": True},
            {"id": "install_beta", "pack_id": "pack_beta", "enabled": False},
        ]
    )
    _seed_source_signal(db, binding_pack_ids=["pack_alpha", "pack_beta"])

    result = await OperationalActionLoopService(
        project_id="demo",
        db=db,  # type: ignore[arg-type]
        packs_root=tmp_path,
    ).process_signal(1)

    assert [run.pack_id for run in result.pack_runs] == ["pack_alpha"]
    assert len(db.rows["agent_changes"]) == 1


@pytest.mark.asyncio
async def test_loop_keeps_unbound_signal_source_only(tmp_path: Path) -> None:
    _write_pack(tmp_path, "pack_alpha")
    db = FakeScopedDB()
    _seed_source_signal(db, binding_id=None, binding_pack_ids=["pack_alpha"])

    result = await OperationalActionLoopService(
        project_id="demo",
        db=db,  # type: ignore[arg-type]
        packs_root=tmp_path,
        enabled_pack_ids=["pack_alpha"],
    ).process_signal(1)

    assert result.source_only_signal_ids == (1,)
    assert result.pack_runs == ()
    assert db.rows["agent_changes"] == []
    assert db.rows["operational_signal_pack_runs"] == []
    assert db.rows["signal_queue"][0]["processed"] is False


@pytest.mark.asyncio
async def test_loop_does_not_process_disabled_source_binding(tmp_path: Path) -> None:
    _write_pack(tmp_path, "pack_alpha")
    db = FakeScopedDB()
    _seed_source_signal(db, binding_enabled=False, binding_pack_ids=["pack_alpha"])

    result = await OperationalActionLoopService(
        project_id="demo",
        db=db,  # type: ignore[arg-type]
        packs_root=tmp_path,
        enabled_pack_ids=["pack_alpha"],
    ).process_signal(1)

    assert result.source_only_signal_ids == (1,)
    assert db.rows["agent_changes"] == []
    assert db.rows["operational_signal_pack_runs"] == []


@pytest.mark.asyncio
async def test_loop_writes_no_match_ledger_for_eligible_pack(tmp_path: Path) -> None:
    _write_pack(tmp_path, "pack_alpha", keyword="cancel")
    db = FakeScopedDB()
    _seed_source_signal(db, binding_pack_ids=["pack_alpha"], raw_content="Routine check-in with no trigger.")

    result = await OperationalActionLoopService(
        project_id="demo",
        db=db,  # type: ignore[arg-type]
        packs_root=tmp_path,
        enabled_pack_ids=["pack_alpha"],
    ).process_signal(1)

    assert result.pack_runs[0].status == "no_match"
    assert db.rows["agent_changes"] == []
    assert db.rows["operational_signal_pack_runs"][0]["status"] == "no_match"
    assert db.rows["signal_queue"][0]["processed"] is True


@pytest.mark.asyncio
async def test_loop_processes_same_signal_for_multiple_packs_before_global_processed(tmp_path: Path) -> None:
    _write_pack(tmp_path, "pack_alpha")
    _write_pack(tmp_path, "pack_beta")
    db = FakeScopedDB()
    _seed_source_signal(db, binding_pack_ids=["pack_alpha", "pack_beta"])

    result = await OperationalActionLoopService(
        project_id="demo",
        db=db,  # type: ignore[arg-type]
        packs_root=tmp_path,
        enabled_pack_ids=["pack_alpha", "pack_beta"],
    ).process_signal(1)

    assert [run.pack_id for run in result.pack_runs] == ["pack_alpha", "pack_beta"]
    assert [run.status for run in result.pack_runs] == ["matched", "matched"]
    assert len(db.rows["agent_changes"]) == 2
    assert len(db.rows["operational_signal_pack_runs"]) == 2
    assert db.updated_signal_ids == [1]


@pytest.mark.asyncio
async def test_loop_ledger_makes_reprocessing_idempotent(tmp_path: Path) -> None:
    _write_pack(tmp_path, "pack_alpha")
    db = FakeScopedDB()
    _seed_source_signal(db, binding_pack_ids=["pack_alpha"])
    service = OperationalActionLoopService(
        project_id="demo",
        db=db,  # type: ignore[arg-type]
        packs_root=tmp_path,
        enabled_pack_ids=["pack_alpha"],
    )

    first = await service.process_signal(1)
    second = await service.process_signal(1)

    assert first.pack_runs[0].status == "matched"
    assert second.pack_runs[0].status == "matched"
    assert len(db.rows["agent_changes"]) == 1
    assert len(db.rows["operational_signal_pack_runs"]) == 1


@pytest.mark.asyncio
async def test_loop_writes_sanitized_failure_ledger(tmp_path: Path) -> None:
    (tmp_path / "pack_alpha.yaml").write_text(
        """
operational_pack:
  schema_version: sk-live-FAKE-SECRET-SENTINEL
  id: pack_alpha
  version: 1.0.0
  display_name: pack_alpha
  description: Fixture pack.
  rules: []
""",
        encoding="utf-8",
    )
    db = FakeScopedDB()
    _seed_source_signal(db, binding_pack_ids=["pack_alpha"])

    result = await OperationalActionLoopService(
        project_id="demo",
        db=db,  # type: ignore[arg-type]
        packs_root=tmp_path,
        enabled_pack_ids=["pack_alpha"],
    ).process_signal(1)

    assert result.pack_runs[0].status == "failed"
    assert result.pack_runs[0].error_detail
    assert "[REDACTED]" in result.pack_runs[0].error_detail
    assert "FAKE-SECRET-SENTINEL" not in result.pack_runs[0].error_detail
    ledger = db.rows["operational_signal_pack_runs"][0]
    assert ledger["status"] == "failed"
    assert "[REDACTED]" in ledger["error_detail"]
    assert "FAKE-SECRET-SENTINEL" not in f"{ledger!r}"
