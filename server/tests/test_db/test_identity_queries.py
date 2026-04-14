"""Tests for provider-aware identity query helpers."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from hive.db.queries import (
    ExternalIdentityConflictError,
    bind_authorized_user_external_identity,
    bind_project_pm_external_identity,
    get_authorized_user_by_external_identity,
    get_project_by_pm_external_identity,
    list_project_pm_bindings_for_external_identity,
    mark_keeper_pairing_code_used,
)


def _make_session() -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.execute = AsyncMock()
    return session


def _scalar_result(rows: list[object]) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.first.return_value = rows[0] if rows else None
    result.scalars.return_value.all.return_value = rows
    return result


def _row_result(rows: list[tuple[object, object]]) -> MagicMock:
    result = MagicMock()
    result.all.return_value = rows
    return result


@pytest.mark.asyncio
async def test_get_authorized_user_by_external_identity_falls_back_to_legacy_feishu_column():
    session = _make_session()
    legacy_user = MagicMock()
    session.execute.side_effect = [
        _scalar_result([]),
        _scalar_result([legacy_user]),
    ]

    result = await get_authorized_user_by_external_identity(
        session,
        provider="feishu",
        external_user_id="ou_pm_1",
    )

    assert result is legacy_user
    assert session.execute.await_count == 2


@pytest.mark.asyncio
async def test_bind_authorized_user_external_identity_sets_canonical_and_feishu_fields():
    session = _make_session()
    session.execute.return_value = _scalar_result([])
    user = MagicMock()
    user.username = "alice"
    user.feishu_user_id = None
    user.external_identity_provider = None
    user.external_user_id = None

    result = await bind_authorized_user_external_identity(
        session,
        user=user,
        provider="feishu",
        external_user_id="ou_alice",
    )

    assert result is user
    assert user.external_identity_provider == "feishu"
    assert user.external_user_id == "ou_alice"
    assert user.feishu_user_id == "ou_alice"
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_bind_authorized_user_external_identity_rejects_duplicate_binding():
    session = _make_session()
    duplicate = MagicMock()
    session.execute.return_value = _scalar_result([duplicate])
    user = MagicMock()
    user.username = "alice"

    with pytest.raises(ExternalIdentityConflictError):
        await bind_authorized_user_external_identity(
            session,
            user=user,
            provider="feishu",
            external_user_id="ou_taken",
        )


@pytest.mark.asyncio
async def test_bind_project_pm_external_identity_updates_provider_aware_fields():
    session = _make_session()
    project = MagicMock()
    project.pm_user_id = "pm_bob"
    binding = MagicMock()
    binding.project_id = "proj_1"
    binding.username = "pm_bob"
    binding.feishu_user_id = None
    binding.provider = None
    binding.external_user_id = None
    session.execute.side_effect = [
        _scalar_result([project]),
        _scalar_result([binding]),
    ]

    result = await bind_project_pm_external_identity(
        session,
        project_id="proj_1",
        username="pm_bob",
        provider="feishu",
        external_user_id="ou_pm_bob",
    )

    assert result is binding
    assert binding.provider == "feishu"
    assert binding.external_user_id == "ou_pm_bob"
    assert binding.feishu_user_id == "ou_pm_bob"
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_project_by_pm_external_identity_resolves_platform_username():
    session = _make_session()
    user_lookup = MagicMock()
    user_lookup.scalar_one_or_none.return_value = "pm_bob"
    project = MagicMock()
    project.id = "proj_1"
    project_lookup = MagicMock()
    project_lookup.scalars.return_value.first.return_value = project
    session.execute.side_effect = [user_lookup, project_lookup]

    result = await get_project_by_pm_external_identity(
        session,
        provider="telegram",
        external_user_id="tg_pm_bob",
    )

    assert result is project


@pytest.mark.asyncio
async def test_mark_keeper_pairing_code_used_sets_provider_aware_metadata():
    session = _make_session()
    row = MagicMock()
    row.used_by_provider = None
    row.used_by_external_user_id = None
    row.used_by_feishu_user_id = None
    used_at = datetime(2026, 4, 14, 12, 0, 0)

    await mark_keeper_pairing_code_used(
        session,
        row=row,
        provider="feishu",
        external_user_id="ou_pm_bob",
        used_at=used_at,
    )

    assert row.used_by_provider == "feishu"
    assert row.used_by_external_user_id == "ou_pm_bob"
    assert row.used_by_feishu_user_id == "ou_pm_bob"
    assert row.used_at == used_at
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_project_pm_bindings_for_external_identity_returns_rows():
    session = _make_session()
    project = MagicMock()
    project.id = "proj_1"
    binding = MagicMock()
    binding.project_id = "proj_1"
    session.execute.return_value = _row_result([(project, binding)])

    rows = await list_project_pm_bindings_for_external_identity(
        session,
        provider="feishu",
        external_user_id="ou_pm_bob",
    )

    assert rows == [(project, binding)]
