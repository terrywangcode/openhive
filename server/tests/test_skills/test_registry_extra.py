"""Additional SkillRegistry coverage — missing root and lazy-search error paths."""

from pathlib import Path

import pytest

from hive.errors import NotFoundError
from hive.skills.registry import SkillRegistry


def _make_skill(root: Path, name: str) -> None:
    skill_dir = root / name
    (skill_dir / "scripts").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\nversion: 1.0.0\ndescription: x\nskill_type: handler\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text("", encoding="utf-8")


def test_get_raises_not_found_when_root_missing():
    """get() with a non-existent skills root should raise NotFoundError."""
    registry = SkillRegistry(skills_root=Path("/nonexistent/skills/path"))
    with pytest.raises(NotFoundError, match="skills root missing"):
        registry.get("any-skill")


def test_get_lazy_search_skips_unparseable_skill_md(tmp_path):
    """Skill directories with malformed SKILL.md are silently skipped during lazy search."""
    # Create a bad skill (no frontmatter)
    bad_dir = tmp_path / "bad-skill"
    (bad_dir / "scripts").mkdir(parents=True)
    (bad_dir / "SKILL.md").write_text("# No frontmatter here", encoding="utf-8")
    (bad_dir / "scripts" / "run.py").write_text("", encoding="utf-8")

    # Create a good skill
    _make_skill(tmp_path, "good-skill")

    registry = SkillRegistry(skills_root=tmp_path)

    # good-skill is findable
    meta = registry.get("good-skill")
    assert meta.name == "good-skill"

    # bad-skill raises NotFoundError (silently skipped, not cached)
    with pytest.raises(NotFoundError):
        registry.get("bad-skill")


def test_get_lazy_search_raises_if_no_skill_found_after_full_scan(tmp_path):
    """If a skill name doesn't match anything after full scan, raise NotFoundError."""
    _make_skill(tmp_path, "existing-skill")
    registry = SkillRegistry(skills_root=tmp_path)
    with pytest.raises(NotFoundError):
        registry.get("definitely-does-not-exist")
