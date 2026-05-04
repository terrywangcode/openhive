"""Tests for generic project entity registry."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from hive.governance.project_entities import (
    ProjectEntityAliasCreate,
    ProjectEntityCreate,
    ProjectEntityRegistry,
    ProjectEntityRegistryError,
    ProjectEntityUpdate,
)


class FakeScopedDB:
    def __init__(self, project_id: str = "proj1") -> None:
        self.scope = SimpleNamespace(project_id=project_id)
        self.rows: dict[str, list[dict[str, Any]]] = {
            "project_entities": [],
            "project_entity_aliases": [],
        }
        self._next_alias_id = 1

    async def query(self, table: str, **filters: object) -> list[dict[str, Any]]:
        scoped_filters = {**filters, "project_id": self.scope.project_id}
        return [
            row
            for row in self.rows[table]
            if row.get("deleted_at") is None and all(row.get(key) == value for key, value in scoped_filters.items())
        ]

    async def insert(self, table: str, **data: object) -> dict[str, Any]:
        row = {"project_id": self.scope.project_id, "deleted_at": None, **data}
        if table == "project_entity_aliases":
            row["id"] = self._next_alias_id
            self._next_alias_id += 1
        self.rows[table].append(row)
        return row

    async def get_by_id(self, table: str, row_id: object) -> dict[str, Any] | None:
        for row in self.rows[table]:
            if (
                row.get("id") == row_id
                and row.get("project_id") == self.scope.project_id
                and row.get("deleted_at") is None
            ):
                return row
        return None

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        row = await self.get_by_id(table, row_id)
        if row is None:
            raise AssertionError(f"row {row_id!r} not found")
        row.update(data)


@pytest.mark.asyncio
async def test_entity_registry_creates_entity_and_alias_match() -> None:
    db = FakeScopedDB()
    registry = ProjectEntityRegistry(db)  # type: ignore[arg-type]

    entity = await registry.create_entity(
        ProjectEntityCreate(
            entity_type="customer",
            entity_key="acme",
            display_name="Acme Retail",
            attributes={"owner_role": "CSM"},
        )
    )
    await registry.add_alias(
        ProjectEntityAliasCreate(entity_id=str(entity["id"]), alias="Acme", source="fixture")
    )

    matches = await registry.match_aliases("Please review Acme renewal risk.")

    assert len(matches) == 1
    assert matches[0].entity_type == "customer"
    assert matches[0].entity_key == "acme"
    assert matches[0].display_name == "Acme Retail"
    assert matches[0].attributes == {"owner_role": "CSM"}


@pytest.mark.asyncio
async def test_entity_registry_is_idempotent_by_type_and_key() -> None:
    db = FakeScopedDB()
    registry = ProjectEntityRegistry(db)  # type: ignore[arg-type]
    request = ProjectEntityCreate(entity_type="brand", entity_key="own", display_name="Own Brand")

    first = await registry.create_entity(request)
    second = await registry.create_entity(request)

    assert first["id"] == second["id"]
    assert len(db.rows["project_entities"]) == 1


@pytest.mark.asyncio
async def test_entity_alias_cross_project_access_is_blocked() -> None:
    db = FakeScopedDB(project_id="proj1")
    db.rows["project_entities"].append(
        {
            "id": "ent_other",
            "project_id": "proj2",
            "entity_type": "customer",
            "entity_key": "beta",
            "display_name": "Beta",
            "attributes": {},
            "status": "active",
            "deleted_at": None,
        }
    )
    registry = ProjectEntityRegistry(db)  # type: ignore[arg-type]

    with pytest.raises(ProjectEntityRegistryError, match="not found"):
        await registry.add_alias(ProjectEntityAliasCreate(entity_id="ent_other", alias="Beta"))

    assert db.rows["project_entity_aliases"] == []


@pytest.mark.asyncio
async def test_entity_alias_match_filters_by_entity_type() -> None:
    db = FakeScopedDB()
    registry = ProjectEntityRegistry(db)  # type: ignore[arg-type]
    customer = await registry.create_entity(
        ProjectEntityCreate(entity_type="customer", entity_key="acme", display_name="Acme Customer")
    )
    brand = await registry.create_entity(
        ProjectEntityCreate(entity_type="brand", entity_key="acme", display_name="Acme Brand")
    )
    await registry.add_alias(ProjectEntityAliasCreate(entity_id=str(customer["id"]), alias="Acme"))
    await registry.add_alias(ProjectEntityAliasCreate(entity_id=str(brand["id"]), alias="Acme"))

    matches = await registry.match_aliases("Acme launched an update.", entity_type="brand")

    assert [match.entity_type for match in matches] == ["brand"]
    assert matches[0].display_name == "Acme Brand"


@pytest.mark.asyncio
async def test_entity_registry_updates_entity_without_identity_swap() -> None:
    db = FakeScopedDB()
    registry = ProjectEntityRegistry(db)  # type: ignore[arg-type]
    entity = await registry.create_entity(
        ProjectEntityCreate(entity_type="brand", entity_key="own", display_name="Own Brand")
    )

    updated = await registry.update_entity(
        str(entity["id"]),
        ProjectEntityUpdate(display_name="Own Brand Global", attributes={"tier": "strategic"}),
    )

    assert updated is not None
    assert updated["entity_type"] == "brand"
    assert updated["entity_key"] == "own"
    assert updated["display_name"] == "Own Brand Global"
    assert updated["attributes"] == {"tier": "strategic"}


@pytest.mark.asyncio
async def test_entity_registry_rejects_secret_like_attribute_keys() -> None:
    db = FakeScopedDB()
    registry = ProjectEntityRegistry(db)  # type: ignore[arg-type]

    with pytest.raises(ProjectEntityRegistryError, match="opaque handles"):
        await registry.create_entity(
            ProjectEntityCreate(
                entity_type="source",
                entity_key="private-feed",
                display_name="Private Feed",
                attributes={"api_key": "do-not-store"},
            )
        )
