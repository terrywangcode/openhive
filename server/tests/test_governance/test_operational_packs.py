"""Tests for project-scoped operational pack installation lifecycle."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from hive.governance.operational_packs import (
    OperationalPackInstallationError,
    OperationalPackInstallationStore,
    OperationalPackInstallationUpdate,
    OperationalPackInstallRequest,
)


class FakeScopedDB:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    async def query(self, table: str, **filters: object) -> list[dict[str, Any]]:
        assert table == "operational_pack_installations"
        return [row for row in self.rows if all(row.get(key) == value for key, value in filters.items())]

    async def insert(self, table: str, **data: object) -> dict[str, Any]:
        assert table == "operational_pack_installations"
        row = {"project_id": "proj-1", "created_at": datetime(2026, 5, 7, tzinfo=UTC), **data}
        self.rows.append(row)
        return row

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        assert table == "operational_pack_installations"
        for row in self.rows:
            if row["id"] == row_id:
                row.update(data)
                return
        raise AssertionError(f"missing row {row_id!r}")

    async def get_by_id(self, table: str, row_id: object) -> dict[str, Any] | None:
        assert table == "operational_pack_installations"
        for row in self.rows:
            if row["id"] == row_id:
                return row
        return None


@pytest.mark.asyncio
async def test_operational_pack_installation_store_installs_catalog_pack() -> None:
    db = FakeScopedDB()
    store = OperationalPackInstallationStore(db)  # type: ignore[arg-type]

    row = await store.install_pack(
        OperationalPackInstallRequest(pack_id="customer_signal_triage", installed_by="admin@example.com")
    )

    assert row["pack_id"] == "customer_signal_triage"
    assert row["version"] == "1.0.0"
    assert row["source"] == "builtin"
    assert row["display_name"] == "Customer Signal Triage"
    assert row["enabled"] is True
    assert row["installed_by"] == "admin@example.com"


@pytest.mark.asyncio
async def test_operational_pack_installation_store_updates_existing_pack() -> None:
    db = FakeScopedDB()
    store = OperationalPackInstallationStore(db)  # type: ignore[arg-type]
    first = await store.install_pack(OperationalPackInstallRequest(pack_id="policy_monitor", enabled=True))
    second = await store.install_pack(OperationalPackInstallRequest(pack_id="policy_monitor", enabled=False))

    assert first["id"] == second["id"]
    assert len(db.rows) == 1
    assert db.rows[0]["enabled"] is False


@pytest.mark.asyncio
async def test_operational_pack_installation_store_patches_enabled_state() -> None:
    db = FakeScopedDB()
    store = OperationalPackInstallationStore(db)  # type: ignore[arg-type]
    await store.install_pack(OperationalPackInstallRequest(pack_id="market_intelligence", enabled=False))

    updated = await store.update_pack("market_intelligence", OperationalPackInstallationUpdate(enabled=True))

    assert updated is not None
    assert updated["enabled"] is True
    assert await store.enabled_pack_ids() == {"market_intelligence"}


@pytest.mark.asyncio
async def test_operational_pack_installation_store_rejects_unknown_or_secret_config() -> None:
    db = FakeScopedDB()
    store = OperationalPackInstallationStore(db)  # type: ignore[arg-type]

    with pytest.raises(OperationalPackInstallationError, match="Unknown operational action pack"):
        await store.install_pack(OperationalPackInstallRequest(pack_id="unknown_pack"))

    with pytest.raises(OperationalPackInstallationError, match="must not store"):
        await store.install_pack(
            OperationalPackInstallRequest(
                pack_id="customer_signal_triage",
                config={"api_token": "credential-handle://not-allowed-here"},
            )
        )
