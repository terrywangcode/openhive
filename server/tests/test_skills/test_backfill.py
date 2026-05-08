from __future__ import annotations

from pathlib import Path

import yaml

from hive.skills.backfill import InstalledSkillBackfillService
from hive.skills.materialization import materialize_skill_copy, materialized_skill_dir


def _write_promoted_skill(project_root: Path, *, skill_name: str, role: str) -> None:
    skill_dir = project_root / "skills" / "promoted" / skill_name
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        (
            f"---\nname: {skill_name}\nversion: 1.0.0\n"
            "description: Test skill\nskill_type: handler\n"
            "compatible_agent_roles:\n"
            f"  - {role}\n"
            "---\n"
        ),
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text('print("ok")\n', encoding="utf-8")


def test_backfill_keeper_assignment_materializes_local_copy_and_persists_metadata(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    (project_root / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "project": {"id": "proj1"},
                "keeper": {
                    "installed_skills": [
                        {"name": "project-planner", "version": "1.0.0", "source": "project-local"}
                    ]
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _write_promoted_skill(project_root, skill_name="project-planner", role="keeper")

    result = InstalledSkillBackfillService(project_root).backfill_keeper_assignments()

    assert result.changed is True
    assert result.assignment_count == 1
    record = result.records[0]
    assert record.materialized is True
    assert record.assignment.template_name == "project-planner"
    assert record.assignment.local_path == "agents/keeper__proj1/skills/project-planner"
    assert record.assignment.materialized_fingerprint is not None
    assert (project_root / record.assignment.local_path).exists()

    saved = yaml.safe_load((project_root / "config.yaml").read_text(encoding="utf-8"))
    saved_entry = saved["keeper"]["installed_skills"][0]
    assert saved_entry["template_name"] == "project-planner"
    assert saved_entry["local_path"] == "agents/keeper__proj1/skills/project-planner"
    assert saved_entry["materialized_fingerprint"]


def test_backfill_scout_assignment_uses_target_agent_id_for_local_copy_path(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    group_id = "chat-001"
    group_dir = project_root / "groups" / group_id
    group_dir.mkdir(parents=True)
    (group_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "group": {"id": group_id},
                "installed_skills": [
                    {"name": "intent-classifier", "version": "1.0.0", "source": "project-local"}
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _write_promoted_skill(project_root, skill_name="intent-classifier", role="scout")

    result = InstalledSkillBackfillService(project_root).backfill_scout_assignments(
        group_id=group_id,
        target_agent_id="scout:proj1:agent-uuid",
    )

    record = result.records[0]
    assert record.assignment.local_path == "agents/scout__proj1__agent-uuid/skills/intent-classifier"
    assert (project_root / record.assignment.local_path).exists()


def test_backfill_adopts_existing_deterministic_local_copy_and_is_idempotent(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    (project_root / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "project": {"id": "proj1"},
                "keeper": {"installed_skills": [{"name": "project-planner", "version": "1.0.0"}]},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    skill_dir = materialized_skill_dir(
        project_root=project_root,
        agent_id="keeper:proj1",
        runtime_name="project-planner",
    )
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text("---\nname: project-planner\nversion: 1.0.0\n---\n", encoding="utf-8")
    (skill_dir / "scripts" / "run.py").write_text('print("baseline")\n', encoding="utf-8")

    service = InstalledSkillBackfillService(project_root)
    first = service.backfill_keeper_assignments()
    second = service.backfill_keeper_assignments()

    assert first.changed is True
    assert first.records[0].adopted_existing_copy is True
    assert second.changed is False
    assert second.records[0].changed is False


def test_backfill_preserves_extension_management_metadata(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    (project_root / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "project": {"id": "proj1"},
                "keeper": {
                    "installed_skills": [
                        {
                            "name": "project-planner",
                            "version": "1.0.0",
                            "source": "project-local",
                            "managed_assignment_source": "extension",
                            "managed_assignment_type": "project",
                            "managed_target_id": "proj1",
                            "managed_by_extensions": ["plugin.alpha"],
                            "managed_extension_versions": {"plugin.alpha": "0.9.0"},
                            "managed_resolution_paths": {"plugin.alpha": ["plugin.alpha"]},
                        }
                    ]
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _write_promoted_skill(project_root, skill_name="project-planner", role="keeper")

    result = InstalledSkillBackfillService(project_root).backfill_keeper_assignments()

    assert result.changed is True
    assert result.records[0].persisted_entry["managed_by_extensions"] == ["plugin.alpha"]
    saved = yaml.safe_load((project_root / "config.yaml").read_text(encoding="utf-8"))
    saved_entry = saved["keeper"]["installed_skills"][0]
    assert saved_entry["managed_assignment_source"] == "extension"
    assert saved_entry["managed_by_extensions"] == ["plugin.alpha"]
    assert saved_entry["local_path"] == "agents/keeper__proj1/skills/project-planner"


def test_materialize_skill_copy_mirrors_shared_helper_package(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    source_root = tmp_path / "builtin-skills"
    source_dir = source_root / "handlers" / "document-reader-html"
    (source_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (source_dir / "SKILL.md").write_text(
        "---\nname: document-reader-html\nversion: 1.0.0\n---\n",
        encoding="utf-8",
    )
    (source_dir / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")
    shared_dir = source_root / "_shared"
    shared_dir.mkdir(parents=True, exist_ok=True)
    (shared_dir / "document_readers.py").write_text("VALUE = 'shared'\n", encoding="utf-8")

    snapshot = materialize_skill_copy(
        project_root=project_root,
        agent_id="keeper:proj1",
        runtime_name="document-reader-html",
        source_dir=source_dir,
    )

    assert snapshot.local_path == "agents/keeper__proj1/skills/document-reader-html"
    assert (
        project_root / "agents" / "keeper__proj1" / "skills" / "_shared" / "document_readers.py"
    ).read_text(encoding="utf-8") == "VALUE = 'shared'\n"
