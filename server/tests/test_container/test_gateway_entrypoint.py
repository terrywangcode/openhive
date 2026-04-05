"""Tests for the gateway container entrypoint."""

from __future__ import annotations

from fastapi.testclient import TestClient

from hive.container.gateway_entrypoint import app


def test_healthz_reports_gateway_role() -> None:
    client = TestClient(app)

    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "role": "gateway"}
