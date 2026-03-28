"""Tests for enhanced /healthz endpoint — W18 observability."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient


def _make_app(pool_agent_count: int = 3, db_ok: bool = True):
    from unittest.mock import AsyncMock, MagicMock, patch
    from hive.gateway.app import create_app

    pool = MagicMock()
    pool.active = {f"agent_{i}": MagicMock() for i in range(pool_agent_count)}
    pool.list_agents = AsyncMock(return_value=[
        {"agent_id": f"agent_{i}", "role": "keeper"} for i in range(pool_agent_count)
    ])

    mock_session = AsyncMock()
    if db_ok:
        mock_session.execute = AsyncMock(return_value=MagicMock())
    else:
        mock_session.execute = AsyncMock(side_effect=Exception("DB unreachable"))
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    session_factory = MagicMock(return_value=mock_session)

    app = create_app(
        pool=pool,
        gateway_bot=MagicMock(),
        auth=MagicMock(),
        feishu_client=MagicMock(),
        session_factory=session_factory,
    )
    return app


def test_healthz_includes_db_status():
    """/healthz response must include a 'db' field."""
    app = _make_app()
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.status_code == 200
    data = resp.json()
    assert "db" in data, f"Expected 'db' in /healthz response, got: {data}"
    assert data["db"] in ("ok", "error")


def test_healthz_includes_agents_active():
    """/healthz response must include 'agents_active' count."""
    app = _make_app(pool_agent_count=3)
    client = TestClient(app)
    resp = client.get("/healthz")
    data = resp.json()
    assert "agents_active" in data, f"Expected 'agents_active' in /healthz, got: {data}"
    assert isinstance(data["agents_active"], int)


def test_healthz_includes_version():
    """/healthz response must include 'version' string."""
    app = _make_app()
    client = TestClient(app)
    resp = client.get("/healthz")
    data = resp.json()
    assert "version" in data, f"Expected 'version' in /healthz, got: {data}"


def test_healthz_still_returns_200_when_db_fails():
    """/healthz returns 200 even when DB is down, but db='error'."""
    app = _make_app(db_ok=False)
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("db") == "error"
