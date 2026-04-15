"""L1 — Gateway image packaging checks for the K8s DB path."""

from __future__ import annotations

from .conftest import REPO_ROOT


def test_gateway_image_includes_alembic_ini_for_in_cluster_migrations():
    dockerfile = (REPO_ROOT / "Dockerfile.gateway").read_text(encoding="utf-8")
    assert "COPY server/alembic.ini ./alembic.ini" in dockerfile
