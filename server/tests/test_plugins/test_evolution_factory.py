"""Tests for project-scoped evolution plugin selection."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from hive.errors import ConfigError
from hive.plugins.evolution.factory import resolve_project_evolution_plugin


def _write_project_config(project_root: Path, payload: dict) -> None:
    (project_root / "config.yaml").write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


def test_resolve_project_evolution_plugin_returns_none_when_not_configured(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    _write_project_config(project_root, {"project": {"id": "proj1"}})

    plugin = resolve_project_evolution_plugin(project_id="proj1", workspace=tmp_path)

    assert plugin is None


def test_resolve_project_evolution_plugin_rejects_configured_builtin_id(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    _write_project_config(
        project_root,
        {
            "project": {"id": "proj1"},
            "governance": {
                "evolution": {
                    "plugin": "builtin.review.monitor",
                }
            },
        },
    )

    with pytest.raises(ConfigError, match="ships no built-in business evolution plugins"):
        resolve_project_evolution_plugin(project_id="proj1", workspace=tmp_path)


def test_resolve_project_evolution_plugin_rejects_unknown_plugin_id(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    _write_project_config(
        project_root,
        {
            "project": {"id": "proj1"},
            "governance": {
                "evolution": {
                    "plugin": "custom.unknown",
                }
            },
        },
    )

    with pytest.raises(ConfigError, match="Unsupported evolution plugin"):
        resolve_project_evolution_plugin(project_id="proj1", workspace=tmp_path)
