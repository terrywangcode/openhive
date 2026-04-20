"""Tests for the lightweight architecture lint script."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_lint_module():
    script_path = Path(__file__).resolve().parents[2] / "scripts" / "lint_architecture.py"
    spec = importlib.util.spec_from_file_location("lint_architecture", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


lint_architecture = _load_lint_module()


def test_run_lint_passes_on_current_repo():
    repo_root = Path(__file__).resolve().parents[3]
    violations = lint_architecture.run_lint(repo_root)
    assert violations == []


def test_gateway_provider_boundary_detects_non_relay_import(tmp_path: Path):
    repo_root = tmp_path / "repo"
    file_path = repo_root / "server" / "hive" / "gateway" / "bad.py"
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text("from hive.agent.providers import create_provider\n", encoding="utf-8")

    violations = lint_architecture.check_gateway_provider_boundary(repo_root)

    assert len(violations) == 1
    assert violations[0].rule == "gateway-llm-boundary"


def test_concrete_pool_boundary_allows_composition_root(tmp_path: Path):
    repo_root = tmp_path / "repo"
    main_path = repo_root / "server" / "hive" / "main.py"
    main_path.parent.mkdir(parents=True, exist_ok=True)
    main_path.write_text("from hive.pool.local import LocalAgentPool\n", encoding="utf-8")

    violations = lint_architecture.check_concrete_pool_boundary(repo_root)

    assert violations == []


def test_web_fetch_boundary_requires_shared_api_layer(tmp_path: Path):
    repo_root = tmp_path / "repo"
    page_path = repo_root / "web" / "src" / "app" / "page.tsx"
    page_path.parent.mkdir(parents=True, exist_ok=True)
    page_path.write_text("export async function load() { return fetch('/api/projects'); }\n", encoding="utf-8")

    violations = lint_architecture.check_web_fetch_boundary(repo_root)

    assert len(violations) == 1
    assert violations[0].rule == "frontend-api-layer"


def test_tool_scoped_db_boundary_rejects_raw_db_imports(tmp_path: Path):
    repo_root = tmp_path / "repo"
    tool_path = repo_root / "server" / "hive" / "agent" / "tools" / "bad_tool.py"
    tool_path.parent.mkdir(parents=True, exist_ok=True)
    tool_path.write_text("from sqlalchemy import select\n", encoding="utf-8")

    violations = lint_architecture.check_tool_scoped_db_boundary(repo_root)

    assert len(violations) == 1
    assert violations[0].rule == "tool-scoped-db-boundary"


def test_plugin_db_boundary_rejects_model_imports(tmp_path: Path):
    repo_root = tmp_path / "repo"
    plugin_path = repo_root / "server" / "hive" / "plugins" / "notification" / "bad.py"
    plugin_path.parent.mkdir(parents=True, exist_ok=True)
    plugin_path.write_text("from hive.db.models import Project\n", encoding="utf-8")

    violations = lint_architecture.check_plugin_db_boundary(repo_root)

    assert len(violations) == 1
    assert violations[0].rule == "plugin-db-boundary"


def test_core_plugin_import_boundary_rejects_concrete_plugin_imports(tmp_path: Path):
    repo_root = tmp_path / "repo"
    path = repo_root / "server" / "hive" / "agent" / "tools" / "bad_tool.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("from hive.plugins.evolution.sentiment import SentimentEvolutionPlugin\n", encoding="utf-8")

    violations = lint_architecture.check_core_plugin_import_boundary(repo_root)

    assert len(violations) == 1
    assert violations[0].rule == "core-plugin-boundary"


def test_core_skill_name_defaults_reject_hardcoded_business_skill_names(tmp_path: Path):
    repo_root = tmp_path / "repo"
    path = repo_root / "server" / "skills" / "core" / "router" / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('default: "intent-classifier-hybrid"\n', encoding="utf-8")

    violations = lint_architecture.check_core_skill_name_defaults(repo_root)

    assert len(violations) == 1
    assert violations[0].rule == "core-skill-neutrality"


def test_governance_business_defaults_reject_business_specific_triggers(tmp_path: Path):
    repo_root = tmp_path / "repo"
    path = repo_root / "server" / "hive" / "governance" / "change_control.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('trigger = "miss_reports"\n', encoding="utf-8")

    violations = lint_architecture.check_governance_business_defaults(repo_root)

    assert len(violations) == 1
    assert violations[0].rule == "governance-neutrality"
