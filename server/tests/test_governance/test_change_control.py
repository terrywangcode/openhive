"""Tests for governed proposal review and application."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
import yaml

from hive.governance.change_control import ChangeApplicationEngine, ChangeApplicationError, GovernedChangeService
from hive.governance.operational_actions import build_operational_action_metadata, load_demo_pack
from hive.skills.materialization import fingerprint_skill_tree


def _init_git_repo(project_root: Path) -> None:
    subprocess.run(["git", "init"], cwd=project_root, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "openhive-tests@example.com"],
        cwd=project_root,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "OpenHive Tests"],
        cwd=project_root,
        check=True,
        capture_output=True,
    )


def _commit_all(project_root: Path, message: str) -> None:
    subprocess.run(["git", "add", "-A"], cwd=project_root, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", message],
        cwd=project_root,
        check=True,
        capture_output=True,
    )


def _write_project_config(project_root: Path, *, threshold: float = 0.7) -> None:
    config = {
        "business_config": {
            "classification": {
                "confidence_threshold": threshold,
            }
        }
    }
    (project_root / "config.yaml").write_text(
        yaml.safe_dump(config, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


def _write_installed_local_skill(
    project_root: Path,
    *,
    target_agent_id: str,
    runtime_name: str,
    target_role: str,
) -> str:
    skill_dir = project_root / "agents" / target_agent_id.replace(":", "__") / "skills" / runtime_name
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        (
            "---\n"
            f"name: {runtime_name}\n"
            "version: 1.0.0\n"
            "description: Installed local skill\n"
            "skill_type: handler\n"
            "compatible_agent_roles:\n"
            f"  - {target_role}\n"
            "---\n"
        ),
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text('print("baseline")\n', encoding="utf-8")
    return skill_dir.relative_to(project_root).as_posix()


@pytest.mark.asyncio
async def test_review_change_applies_explicit_config_proposal_and_records_commit(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    _write_project_config(project_root, threshold=0.7)
    _init_git_repo(project_root)
    _commit_all(project_root, "init")

    service = GovernedChangeService(project_id="proj1", workspace=tmp_path)
    service.db.get_by_id = AsyncMock(
        return_value={
            "id": 7,
            "status": "pending",
            "change_type": "config_update",
            "description": "Lower classifier threshold after repeated miss reports.",
            "proposal_metadata": {
                "trigger": "miss_reports",
                "source_signal_ids": [11, 12, 13],
                "application": {
                    "type": "config_update",
                    "key_path": "business_config.classification.confidence_threshold",
                    "delta": -0.05,
                    "minimum": 0.0,
                    "maximum": 1.0,
                },
            },
        }
    )
    service.db.update_one = AsyncMock(return_value=None)

    result = await service.review_change(
        change_id=7,
        approved=True,
        approved_by="keeper:proj1",
        comment="LGTM",
    )

    updated = yaml.safe_load((project_root / "config.yaml").read_text(encoding="utf-8"))
    assert updated["business_config"]["classification"]["confidence_threshold"] == 0.65
    assert result.status == "applied"
    assert result.commit_hash is not None
    assert result.affected_paths == ("config.yaml",)

    assert service.db.update_one.await_count == 2
    approved_call = service.db.update_one.await_args_list[0]
    applied_call = service.db.update_one.await_args_list[1]
    assert approved_call.kwargs["status"] == "approved"
    assert applied_call.kwargs["status"] == "applied"
    assert applied_call.kwargs["git_commit_hash"] == result.commit_hash
    assert applied_call.kwargs["proposal_metadata"]["review"]["decision"] == "approved"
    assert applied_call.kwargs["proposal_metadata"]["application"]["status"] == "applied"
    assert applied_call.kwargs["proposal_metadata"]["application"]["details"]["new_value"] == 0.65


@pytest.mark.asyncio
async def test_review_change_rejects_without_side_effects(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    _write_project_config(project_root, threshold=0.7)

    service = GovernedChangeService(project_id="proj1", workspace=tmp_path)
    service.db.get_by_id = AsyncMock(
        return_value={
            "id": 8,
            "status": "pending",
            "change_type": "config_update",
            "description": "Raise classifier threshold after false positives.",
            "proposal_metadata": {
                "trigger": "false_positives",
                "application": {
                    "type": "config_update",
                    "key_path": "business_config.classification.confidence_threshold",
                    "delta": 0.05,
                    "minimum": 0.0,
                    "maximum": 1.0,
                },
            },
        }
    )
    service.db.update_one = AsyncMock(return_value=None)

    result = await service.review_change(
        change_id=8,
        approved=False,
        approved_by="keeper:proj1",
        comment="Not this week",
    )

    updated = yaml.safe_load((project_root / "config.yaml").read_text(encoding="utf-8"))
    assert updated["business_config"]["classification"]["confidence_threshold"] == 0.7
    assert result.status == "rejected"
    service.db.update_one.assert_awaited_once()
    assert service.db.update_one.await_args.kwargs["status"] == "rejected"


def test_change_application_engine_updates_prompt_file_from_structured_metadata(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    heartbeat = project_root / "HEARTBEAT.md"
    heartbeat.write_text("# Existing checklist\n", encoding="utf-8")
    _init_git_repo(project_root)
    _commit_all(project_root, "init")

    engine = ChangeApplicationEngine(project_id="proj1", workspace=tmp_path)
    result = engine.apply(
        change_id=9,
        change_type="prompt_update",
        description="Add a governance reminder to the heartbeat prompt.",
        proposal_metadata={
            "application": {
                "type": "prompt_update",
                "path": "HEARTBEAT.md",
                "mode": "append",
                "content": "- Review the last high-severity signal batch.\n",
            }
        },
    )

    content = heartbeat.read_text(encoding="utf-8")
    assert "Review the last high-severity signal batch." in content
    assert result.status == "applied"
    assert result.commit_hash is not None
    assert result.affected_paths == ("HEARTBEAT.md",)


def test_change_application_engine_applies_memory_promotion_with_explicit_semantics(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    memory_file = project_root / "MEMORY.md"
    memory_file.write_text("# Memory\n", encoding="utf-8")
    _init_git_repo(project_root)
    _commit_all(project_root, "init")

    engine = ChangeApplicationEngine(project_id="proj1", workspace=tmp_path)
    result = engine.apply(
        change_id=13,
        change_type="memory_promotion",
        description="Promote a durable fact into MEMORY.md.",
        proposal_metadata={
            "application": {
                "type": "memory_promotion",
                "path": "MEMORY.md",
                "mode": "append",
                "content": "- PM prefers the Friday digest.\n",
            }
        },
    )

    content = memory_file.read_text(encoding="utf-8")
    assert "PM prefers the Friday digest." in content
    assert result.status == "applied"
    assert result.details["change_type"] == "memory_promotion"
    assert result.affected_paths == ("MEMORY.md",)


def test_change_application_engine_rejects_missing_application_metadata(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    _write_project_config(project_root, threshold=0.7)

    engine = ChangeApplicationEngine(project_id="proj1", workspace=tmp_path)

    with pytest.raises(ChangeApplicationError, match="missing application instructions"):
        engine.apply(
            change_id=12,
            change_type="config_update",
            description="Missing explicit application metadata.",
            proposal_metadata={"trigger": "miss_reports"},
        )


def test_change_application_engine_records_approved_business_action(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    (project_root / "README.md").write_text("# project\n", encoding="utf-8")
    _init_git_repo(project_root)
    _commit_all(project_root, "init")
    pack = load_demo_pack("customer_signal_triage")
    metadata = build_operational_action_metadata(
        pack=pack,
        rule=pack.exception_rules[0],
        signal={
            "id": 21,
            "raw_content": "If this is not fixed before renewal next week, we will pause expansion.",
            "signal_type": "local_chat",
            "sender_name": "Morgan Lee",
            "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
        },
    ).to_json_map()
    metadata["review"] = {
        "decision": "approved",
        "approved_by": "pm@example.com",
        "comment": "Please follow up today.",
        "reviewed_at": "2026-05-02T10:00:00+00:00",
    }

    engine = ChangeApplicationEngine(project_id="proj1", workspace=tmp_path)
    result = engine.apply(
        change_id=15,
        change_type="business_action",
        description="Renewal or churn risk detected",
        proposal_metadata=metadata,
    )

    action_path = project_root / "actions" / "customer-signal-triage.md"
    content = action_path.read_text(encoding="utf-8")
    assert result.status == "applied"
    assert result.commit_hash is not None
    assert result.affected_paths == ("actions/customer-signal-triage.md",)
    assert "Approved business action #15" in content
    assert "Acme Retail" in content
    assert "Please follow up today." in content


def test_change_application_engine_rejects_business_action_path_traversal(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    pack = load_demo_pack("policy_monitor")
    metadata = build_operational_action_metadata(
        pack=pack,
        rule=pack.exception_rules[0],
        signal={
            "id": 22,
            "raw_content": "A deadline applies within 30 days.",
            "signal_type": "policy_update",
            "extra": {"subject_label": "Policy Bulletin", "subject_kind": "policy"},
        },
    ).to_json_map()
    metadata["application"]["path"] = "../escape.md"

    engine = ChangeApplicationEngine(project_id="proj1", workspace=tmp_path)

    with pytest.raises(ChangeApplicationError, match="Invalid business action metadata"):
        engine.apply(
            change_id=16,
            change_type="business_action",
            description="Compliance deadline detected",
            proposal_metadata=metadata,
        )


@pytest.mark.asyncio
async def test_review_change_rejects_business_action_without_writing_artifact(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    pack = load_demo_pack("customer_signal_triage")
    metadata = build_operational_action_metadata(
        pack=pack,
        rule=pack.exception_rules[0],
        signal={
            "id": 23,
            "raw_content": "We may cancel before renewal.",
            "signal_type": "local_chat",
            "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
        },
    ).to_json_map()

    service = GovernedChangeService(project_id="proj1", workspace=tmp_path)
    service.db.get_by_id = AsyncMock(
        return_value={
            "id": 17,
            "status": "pending",
            "change_type": "business_action",
            "description": "Renewal risk",
            "proposal_metadata": metadata,
        }
    )
    service.db.update_one = AsyncMock(return_value=None)
    service._operational_store.materialize_from_change = AsyncMock(return_value=None)
    service._operational_store.update_proposals_for_change = AsyncMock(return_value=None)

    result = await service.review_change(change_id=17, approved=False, approved_by="pm@example.com")

    assert result.status == "rejected"
    assert not (project_root / "actions").exists()
    service.db.update_one.assert_awaited_once()
    service._operational_store.update_proposals_for_change.assert_awaited_once()


def test_change_application_engine_upgrades_group_skill_version(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    group_dir = project_root / "groups" / "group-a"
    group_dir.mkdir(parents=True)
    (group_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "installed_skills": [
                    {"name": "intent-classifier", "version": "1.0.0"},
                ]
            },
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _init_git_repo(project_root)
    _commit_all(project_root, "init")

    engine = ChangeApplicationEngine(project_id="proj1", workspace=tmp_path)
    result = engine.apply(
        change_id=10,
        change_type="skill_update",
        description="Upgrade the intent classifier skill after review.",
        proposal_metadata={
            "application": {
                "type": "skill_update",
                "action": "upgrade",
                "group_id": "group-a",
                "skill_name": "intent-classifier",
                "version": "1.1.0",
            }
        },
    )

    config = yaml.safe_load((group_dir / "config.yaml").read_text(encoding="utf-8"))
    assert config["installed_skills"][0]["version"] == "1.1.0"
    assert result.status == "applied"
    assert result.commit_hash is not None
    assert result.affected_paths == ("groups/group-a/config.yaml",)


def test_change_application_engine_applies_installed_local_skill_edit(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    group_id = "oc_grp1"
    (project_root / "groups" / group_id).mkdir(parents=True)
    local_path = _write_installed_local_skill(
        project_root,
        target_agent_id="scout:proj1:oc_grp1",
        runtime_name="intent-classifier",
        target_role="scout",
    )
    baseline_fingerprint = fingerprint_skill_tree(project_root / local_path)
    (project_root / "groups" / group_id / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "installed_skills": [
                    {
                        "name": "intent-classifier",
                        "template_name": "intent-classifier",
                        "version": "1.0.0",
                        "source": "project-local",
                        "local_path": local_path,
                        "materialized_fingerprint": baseline_fingerprint,
                    }
                ]
            },
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    _init_git_repo(project_root)
    _commit_all(project_root, "init")

    engine = ChangeApplicationEngine(project_id="proj1", workspace=tmp_path)
    result = engine.apply(
        change_id=14,
        change_type="skill_update",
        description="Apply approved local evolution to the installed scout skill.",
        proposal_metadata={
            "application": {
                "type": "skill_update",
                "action": "edit_local_copy",
                "target_agent_id": "scout:proj1:oc_grp1",
                "skill_name": "intent-classifier",
                "local_path": local_path,
                "skill_markdown": (
                    "---\n"
                    "name: intent-classifier\n"
                    "version: 1.0.1\n"
                    "description: Updated local copy\n"
                    "skill_type: handler\n"
                    "compatible_agent_roles:\n"
                    "  - scout\n"
                    "---\n"
                ),
                "script_content": 'print("approved evolution")\n',
            }
        },
    )

    assert result.status == "applied"
    assert result.commit_hash is not None
    assert result.affected_paths == (
        f"{local_path}/SKILL.md",
        f"{local_path}/scripts/run.py",
    )
    assert (
        project_root / local_path / "scripts" / "run.py"
    ).read_text(encoding="utf-8") == 'print("approved evolution")\n'
    assert result.details is not None
    assert result.details["action"] == "edit_local_copy"
    assert result.details["local_state"] == "dirty"


@pytest.mark.asyncio
async def test_review_change_marks_failed_when_application_errors(tmp_path: Path) -> None:
    project_root = tmp_path / "proj1"
    project_root.mkdir(parents=True)
    _init_git_repo(project_root)

    service = GovernedChangeService(project_id="proj1", workspace=tmp_path)
    service.db.get_by_id = AsyncMock(
        return_value={
            "id": 11,
            "status": "pending",
            "change_type": "skill_update",
            "description": "Upgrade a missing skill.",
            "proposal_metadata": {
                "application": {
                    "type": "skill_update",
                    "action": "upgrade",
                    "group_id": "missing-group",
                    "skill_name": "intent-classifier",
                    "version": "1.1.0",
                }
            },
        }
    )
    service.db.update_one = AsyncMock(return_value=None)

    result = await service.review_change(
        change_id=11,
        approved=True,
        approved_by="keeper:proj1",
    )

    assert result.status == "failed"
    assert "failed" in result.message.lower()
    assert service.db.update_one.await_count == 2
    assert service.db.update_one.await_args_list[0].kwargs["status"] == "approved"
    assert service.db.update_one.await_args_list[1].kwargs["status"] == "failed"
    assert service.db.update_one.await_args_list[1].kwargs["proposal_metadata"]["application"]["error_detail"]
