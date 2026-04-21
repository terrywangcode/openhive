from __future__ import annotations

from pathlib import Path

import pytest

from hive.skills.materialization import (
    read_materialized_skill_content,
    write_materialized_skill_content,
)


def _write_local_skill(skill_dir: Path) -> None:
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: local-skill\nversion: 1.0.0\n---\n",
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text(
        'print("original")\n',
        encoding="utf-8",
    )


def test_read_materialized_skill_content_returns_both_files(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    skill_dir = project_root / "agents" / "keeper__proj1" / "skills" / "local-skill"
    _write_local_skill(skill_dir)

    skill_markdown, script_content = read_materialized_skill_content(
        project_root=project_root,
        local_path="agents/keeper__proj1/skills/local-skill",
    )

    assert "name: local-skill" in skill_markdown
    assert 'print("original")' in script_content


def test_write_materialized_skill_content_updates_files(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    skill_dir = project_root / "agents" / "keeper__proj1" / "skills" / "local-skill"
    _write_local_skill(skill_dir)

    write_materialized_skill_content(
        project_root=project_root,
        local_path="agents/keeper__proj1/skills/local-skill",
        skill_markdown="---\nname: local-skill\nversion: 2.0.0\n---\n",
        script_content='print("edited")\n',
    )

    assert (skill_dir / "SKILL.md").read_text(encoding="utf-8") == "---\nname: local-skill\nversion: 2.0.0\n---\n"
    assert (skill_dir / "scripts" / "run.py").read_text(encoding="utf-8") == 'print("edited")\n'


def test_write_materialized_skill_content_rejects_path_escape(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)

    with pytest.raises(ValueError, match="escapes the project workspace"):
        write_materialized_skill_content(
            project_root=project_root,
            local_path="../outside-skill",
            skill_markdown="---\nname: bad\n---\n",
            script_content="print('bad')\n",
        )
