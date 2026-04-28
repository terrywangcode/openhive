"""Tests for project_service — create_project + slugify."""

import pytest

from hive.gateway.project_service import slugify


def test_slugify_ascii():
    assert slugify("Test Project") == "test_project"


def test_slugify_chinese():
    """Chinese characters produce a non-empty slug."""
    result = slugify("运营评审示例")
    assert len(result) > 0


def test_slugify_max_length():
    """Slug is capped at 64 characters."""
    assert len(slugify("a" * 200)) <= 64


def test_slugify_special_chars():
    """Special characters are replaced with underscores."""
    assert slugify("foo-bar baz!@#") == "foo_bar_baz"


def test_slugify_empty_fallback():
    """Empty or whitespace-only input falls back to 'project'."""
    assert slugify("   ") == "project"


@pytest.mark.asyncio
async def test_create_project_writes_files(tmp_path):
    """create_project creates the expected directory structure and files."""
    from unittest.mock import AsyncMock, MagicMock

    from hive.gateway.project_service import create_project

    session = MagicMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()

    project_id = await create_project(
        project_name="Demo Project",
        keywords=["demo", "test"],
        pm_user_id="pm_alice",
        session=session,
        workspace=tmp_path,
    )

    assert project_id == "demo_project"
    project_dir = tmp_path / "demo_project"
    assert project_dir.is_dir()
    assert (project_dir / "config.yaml").exists()
    assert (project_dir / "MEMORY.md").exists()
    assert (project_dir / "HEARTBEAT.md").exists()
    assert (project_dir / "SCOUTS_REGISTRY.md").exists()
    assert (project_dir / "groups").is_dir()
    assert (project_dir / "pipeline").is_dir()
    assert (project_dir / "memory").is_dir()

    # Verify config.yaml contains the keywords
    import yaml

    config = yaml.safe_load((project_dir / "config.yaml").read_text())
    assert config["project"]["name"] == "Demo Project"
    assert config["business_config"]["keywords"]["primary"] == ["demo", "test"]
    assert config["pm_user_id"] == "pm_alice"
    assert config["skill_policy"]["compatibility_only"] is True
    assert "pm" not in config["skill_policy"]["install_grants"]
    assert config["llm"]["default_profile"] == "balanced"
    assert config["llm"]["allowed_profiles"] == ["economy", "balanced", "premium"]

    # Verify DB session was called (Project + Agent)
    assert session.add.call_count == 2
    session.commit.assert_awaited_once()
