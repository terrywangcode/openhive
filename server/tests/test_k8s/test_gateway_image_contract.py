"""L1 — Gateway image packaging checks for the K8s DB path."""

from __future__ import annotations

import tomllib

from .conftest import REPO_ROOT


def test_gateway_image_includes_alembic_ini_for_in_cluster_migrations():
    dockerfile = (REPO_ROOT / "Dockerfile.gateway").read_text(encoding="utf-8")
    assert "COPY server/alembic.ini ./alembic.ini" in dockerfile


def test_gateway_image_includes_runtime_seed_templates_for_project_creation():
    dockerfile = (REPO_ROOT / "Dockerfile.gateway").read_text(encoding="utf-8")
    assert "COPY server/runtime-seeds ./server/runtime-seeds" in dockerfile


def test_gateway_runtime_declares_packaging_for_version_parsing_imports():
    pyproject = tomllib.loads((REPO_ROOT / "server" / "pyproject.toml").read_text(encoding="utf-8"))
    dependencies = pyproject["project"]["dependencies"]
    assert "packaging>=24.0" in dependencies
