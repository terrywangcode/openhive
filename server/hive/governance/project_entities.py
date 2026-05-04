"""Generic project entity registry for pack-driven operational rules."""

from __future__ import annotations

from typing import Literal, cast
from uuid import uuid4

from packages.shared.api_types import JsonMap
from pydantic import BaseModel, ConfigDict, Field, field_validator

from hive.db.scoped import ScopedDB

_SENSITIVE_KEY_FRAGMENTS = ("secret", "token", "password", "api_key", "apikey", "credential")


class ProjectEntityRegistryError(Exception):
    """Raised when entity registry operations cannot be completed safely."""


class ProjectEntityCreate(BaseModel):
    """Typed request for creating a project-scoped entity."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    entity_type: str
    entity_key: str
    display_name: str
    attributes: JsonMap = Field(default_factory=dict)
    status: Literal["active", "inactive"] = "active"

    @field_validator("entity_type", "entity_key", "display_name")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("entity fields must be non-empty")
        return stripped


class ProjectEntityAliasCreate(BaseModel):
    """Typed request for adding an alias to a project entity."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    entity_id: str
    alias: str
    locale: str | None = None
    source: str | None = None

    @field_validator("entity_id", "alias")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("entity alias fields must be non-empty")
        return stripped


class ProjectEntityUpdate(BaseModel):
    """Typed request for patching a project-scoped entity."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    display_name: str | None = None
    attributes: JsonMap | None = None
    status: Literal["active", "inactive"] | None = None

    @field_validator("display_name")
    @classmethod
    def _non_empty_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("entity display_name must be non-empty")
        return stripped


class ProjectEntityAliasMatch(BaseModel):
    """Deterministic alias match result for rule processors."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    entity_id: str
    entity_type: str
    entity_key: str
    display_name: str
    alias: str
    start: int
    end: int
    attributes: JsonMap = Field(default_factory=dict)


class ProjectEntityRegistry:
    """Scoped service for generic project entities and aliases."""

    def __init__(self, db: ScopedDB) -> None:
        self.db = db

    async def create_entity(self, request: ProjectEntityCreate) -> dict[str, object]:
        _assert_no_secret_keys(request.attributes, path="attributes")
        existing = await self.db.query(
            "project_entities",
            entity_type=request.entity_type,
            entity_key=request.entity_key,
        )
        if existing:
            return existing[0]
        return await self.db.insert(
            "project_entities",
            id=f"ent_{uuid4().hex}",
            entity_type=request.entity_type,
            entity_key=request.entity_key,
            display_name=request.display_name,
            attributes=request.attributes,
            status=request.status,
        )

    async def add_alias(self, request: ProjectEntityAliasCreate) -> dict[str, object]:
        entity = await self.db.get_by_id("project_entities", request.entity_id)
        if entity is None:
            raise ProjectEntityRegistryError("Entity not found in project scope.")
        existing = await self.db.query(
            "project_entity_aliases",
            entity_id=request.entity_id,
            alias=request.alias,
        )
        if existing:
            return existing[0]
        return await self.db.insert(
            "project_entity_aliases",
            entity_id=request.entity_id,
            alias=request.alias,
            locale=request.locale,
            source=request.source,
        )

    async def list_entities(self, *, entity_type: str | None = None) -> list[dict[str, object]]:
        filters = {"entity_type": entity_type} if entity_type else {}
        rows = await self.db.query("project_entities", **filters)
        return sorted(rows, key=lambda row: str(row.get("display_name") or ""))

    async def update_entity(self, entity_id: str, request: ProjectEntityUpdate) -> dict[str, object] | None:
        existing = await self.db.get_by_id("project_entities", entity_id)
        if existing is None:
            return None
        data: dict[str, object] = {}
        if request.display_name is not None:
            data["display_name"] = request.display_name
        if request.attributes is not None:
            _assert_no_secret_keys(request.attributes, path="attributes")
            data["attributes"] = request.attributes
        if request.status is not None:
            data["status"] = request.status
        if data:
            await self.db.update_one("project_entities", entity_id, **data)
        return await self.db.get_by_id("project_entities", entity_id)

    async def list_aliases(self, *, entity_id: str | None = None) -> list[dict[str, object]]:
        filters = {"entity_id": entity_id} if entity_id else {}
        rows = await self.db.query("project_entity_aliases", **filters)
        return sorted(rows, key=lambda row: str(row.get("alias") or ""))

    async def match_aliases(self, text: str, *, entity_type: str | None = None) -> list[ProjectEntityAliasMatch]:
        normalized_text = text.casefold()
        if not normalized_text:
            return []
        aliases = await self.db.query("project_entity_aliases")
        matches: list[ProjectEntityAliasMatch] = []
        for alias_row in aliases:
            alias = str(alias_row.get("alias") or "").strip()
            if not alias:
                continue
            start = normalized_text.find(alias.casefold())
            if start < 0:
                continue
            entity_id = str(alias_row.get("entity_id") or "")
            entity = await self.db.get_by_id("project_entities", entity_id)
            if entity is None or entity.get("status") != "active":
                continue
            resolved_type = str(entity.get("entity_type") or "")
            if entity_type is not None and resolved_type != entity_type:
                continue
            matches.append(
                ProjectEntityAliasMatch(
                    entity_id=entity_id,
                    entity_type=resolved_type,
                    entity_key=str(entity.get("entity_key") or ""),
                    display_name=str(entity.get("display_name") or ""),
                    alias=alias,
                    start=start,
                    end=start + len(alias),
                    attributes=cast(JsonMap, dict(entity.get("attributes") or {})),
                )
            )
        return sorted(matches, key=lambda match: (match.start, match.entity_type, match.entity_key))


def _assert_no_secret_keys(value: object, *, path: str) -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            key_text = str(key).lower()
            if any(fragment in key_text for fragment in _SENSITIVE_KEY_FRAGMENTS):
                raise ProjectEntityRegistryError(
                    f"{path}.{key} must use opaque handles instead of raw secret fields."
                )
            _assert_no_secret_keys(nested, path=f"{path}.{key}")
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _assert_no_secret_keys(nested, path=f"{path}[{index}]")
