"""Tests for create_project() template wiring — reproduces #50."""

from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml


def _make_session() -> MagicMock:
    session = MagicMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_create_project_with_template_writes_skills(tmp_path):
    """create_project(template_name=X) writes default_skills from the template into config.yaml."""
    from hive.gateway.project_service import create_project

    # Create a template file in tmp_path/templates/
    templates_dir = tmp_path / "templates"
    templates_dir.mkdir()
    (templates_dir / "starter-workspace.yaml").write_text(
        yaml.dump({
            "template": {
                "name": "Starter Workspace",
                "description": "General-purpose starter template",
                "default_skills": ["intent-classifier-hybrid", "project-planner"],
                "default_schedules": {"daily_report": {"cron": "0 9 * * *"}},
                "pipeline_steps": ["signal-collector", "summary-publisher"],
            }
        }),
        encoding="utf-8",
    )

    session = _make_session()
    project_id = await create_project(
        project_name="Test Project",
        keywords=["test"],
        pm_user_id="ou_pm1",
        session=session,
        workspace=tmp_path,
        template_name="starter-workspace",
        templates_root=templates_dir,
    )

    config = yaml.safe_load((tmp_path / project_id / "config.yaml").read_text())
    assert "intent-classifier-hybrid" in config.get("default_skills", [])
    assert "project-planner" in config.get("default_skills", [])
    assert config["skill_policy"]["compatibility_only"] is True
    assert "pm" not in config["skill_policy"]["install_grants"]
    assert config["schedules"].get("daily_report") is not None


@pytest.mark.asyncio
async def test_create_project_with_template_writes_pipeline_yaml(tmp_path):
    """create_project() writes pipeline/pipeline.yaml from template.pipeline_steps."""
    from hive.gateway.project_service import create_project

    templates_dir = tmp_path / "templates"
    templates_dir.mkdir()
    (templates_dir / "starter-workspace.yaml").write_text(
        yaml.dump({
            "template": {
                "name": "Starter Workspace",
                "description": "desc",
                "pipeline_steps": ["signal-collector", "summary-publisher"],
            }
        }),
        encoding="utf-8",
    )

    session = _make_session()
    project_id = await create_project(
        project_name="Pipeline Test",
        keywords=["test"],
        pm_user_id="ou_pm1",
        session=session,
        workspace=tmp_path,
        template_name="starter-workspace",
        templates_root=templates_dir,
    )

    pipeline_path = tmp_path / project_id / "pipeline" / "pipeline.yaml"
    assert pipeline_path.exists()
    pipeline = yaml.safe_load(pipeline_path.read_text())
    assert "signal-collector" in pipeline["steps"]


@pytest.mark.asyncio
async def test_create_project_without_template_unchanged(tmp_path):
    """create_project() without template_name produces same output as before."""
    from hive.gateway.project_service import create_project

    session = _make_session()
    project_id = await create_project(
        project_name="No Template",
        keywords=["kw"],
        pm_user_id="ou_pm1",
        session=session,
        workspace=tmp_path,
    )

    config = yaml.safe_load((tmp_path / project_id / "config.yaml").read_text())
    assert "default_skills" not in config  # no template → no default_skills key
    assert config["project"]["id"] == project_id
