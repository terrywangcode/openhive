"""Tests for AgentConfig factory functions."""

from pathlib import Path

import yaml

from hive.agent.ai_settings import (
    build_default_platform_ai_settings,
    llm_config_from_effective_settings,
    resolve_effective_agent_ai_settings,
)
from hive.agent.config import build_keeper_config, build_scout_config

_SAMPLE_PROJECT_CONFIG = {
    "project": {"id": "test_proj", "name": "Test Project", "status": "active"},
    "pm_user_id": "ou_test",
    "keeper_identity": {"name": "TestKeeper", "vibe": "professional"},
    "keeper": {
        "installed_skills": [
            {"name": "project-planner", "version": "2.0.0", "source": "project-local"},
        ]
    },
    "business_config": {"keywords": {"primary": ["test"]}},
    "rate_limits": {
        "default": {"requests_per_minute": 30, "tokens_per_hour": 10_000},
        "per_model": {
            "qwen3-max": {"requests_per_minute": 5, "tokens_per_hour": 1_000},
        },
    },
}

_SAMPLE_GROUP_CONFIG = {
    "group": {"id": "oc_group_001", "name": "Test Group", "type": "internal"},
    "scout": {"role": "You are a test group assistant."},
    "installed_skills": [
        {"name": "intent-classifier-hybrid"},
        "data-query-basic",  # bare string format
    ],
}


def test_build_keeper_config():
    cfg = build_keeper_config("test_proj", _SAMPLE_PROJECT_CONFIG)

    assert cfg.agent_id == "keeper:test_proj"
    assert cfg.role == "keeper"
    assert cfg.scope.project_id == "test_proj"
    assert cfg.scope.group_id is None
    assert cfg.memory_config.compact_enabled is True
    assert cfg.memory_config.path == "projects/test_proj/MEMORY.md"
    assert "browser_open_session" in cfg.tools
    assert "browser_navigate" in cfg.tools
    assert "browser_wait_for" in cfg.tools
    assert "browser_snapshot" in cfg.tools
    assert "browser_interact" in cfg.tools
    assert "browser_close_session" in cfg.tools
    assert "list_assigned_skills" in cfg.tools
    assert "create_scout" in cfg.tools
    assert "delegate_task" in cfg.tools
    assert "wait_for_delegation" in cfg.tools
    assert "list_delegations" in cfg.tools
    assert "close_delegation" in cfg.tools
    assert "upsert_draft" in cfg.tools
    assert "evaluate_draft" in cfg.tools
    assert "promote_draft" in cfg.tools
    assert "propose_installed_skill_edit" in cfg.tools
    assert "install_keeper_skill" in cfg.tools
    assert "deploy_pipeline" in cfg.tools
    assert "remove_keeper_skill" in cfg.tools
    assert "upgrade_keeper_skill" in cfg.tools
    assert "remove_skill" in cfg.tools
    assert "run_keeper_skill" in cfg.tools
    assert "upgrade_skill" in cfg.tools
    assert cfg.skills[0].name == "project-planner"
    assert cfg.skills[0].version == "2.0.0"
    assert cfg.skills[0].source == "project-local"
    assert cfg.delegation.allow_child_agents is True
    assert cfg.delegation.max_child_depth == 1
    assert cfg.delegation.scheduling_mode == "serial"
    assert cfg.llm.model == "qwen3-max"
    assert cfg.profile_name == "keeper_default"
    assert cfg.rate_limits is not None
    assert cfg.rate_limits.default_rpm == 30
    assert cfg.rate_limits.default_tph == 10_000
    assert cfg.rate_limits.per_model["qwen3-max"]["requests_per_minute"] == 5


def test_build_scout_config():
    cfg = build_scout_config(
        "test_proj",
        "oc_group_001",
        _SAMPLE_GROUP_CONFIG,
        project_config=_SAMPLE_PROJECT_CONFIG,
    )

    assert cfg.agent_id == "scout:test_proj:oc_group_001"
    assert cfg.role == "scout"
    assert cfg.scope.project_id == "test_proj"
    assert cfg.scope.group_id == "oc_group_001"
    assert cfg.memory_config.compact_enabled is False
    assert cfg.skills[0].name == "intent-classifier-hybrid"
    assert cfg.skills[0].version == "latest"
    assert cfg.skills[0].source == "builtin"
    assert cfg.skills[1].name == "data-query-basic"
    assert cfg.llm.model == "qwen3-max"
    assert cfg.profile_name == "scout_default"
    assert cfg.rate_limits is not None
    assert cfg.rate_limits.default_rpm == 30
    assert "search_live" in cfg.tools


def test_keeper_system_prompt_contains_project_name():
    cfg = build_keeper_config("test_proj", _SAMPLE_PROJECT_CONFIG)
    assert "Test Project" in cfg.system_prompt
    assert "list_assigned_skills" in cfg.system_prompt
    assert "run_project_command" in cfg.system_prompt
    assert "discover_capabilities" in cfg.system_prompt
    assert "recipe.presentation_authoring" in cfg.system_prompt
    assert "do not call discover_capabilities first" in cfg.system_prompt
    assert "include the explicit target_paths" in cfg.system_prompt
    assert "real array of project-relative strings" in cfg.system_prompt
    assert "wait_for_status=awaiting_approval" in cfg.system_prompt


def test_scout_system_prompt_comes_from_config():
    cfg = build_scout_config("test_proj", "oc_group_001", _SAMPLE_GROUP_CONFIG)
    assert "test group assistant" in cfg.system_prompt
    assert "list_assigned_skills" in cfg.system_prompt
    assert "discover_capabilities" in cfg.system_prompt
    assert "search_live" in cfg.system_prompt


def test_keeper_tools_list_non_empty():
    cfg = build_keeper_config("test_proj", _SAMPLE_PROJECT_CONFIG)
    assert len(cfg.tools) > 0


def test_scout_tools_list():
    cfg = build_scout_config("test_proj", "oc_group_001", _SAMPLE_GROUP_CONFIG)
    assert set(cfg.tools) == {
        "list_assigned_skills",
        "run_skill",
        "search_live",
        "send_message",
        "record_signal",
        "recall_memory",
    }


def test_build_keeper_config_accepts_resolved_ai_settings():
    resolved = resolve_effective_agent_ai_settings(
        project_id="test_proj",
        agent_id="keeper:test_proj",
        role="keeper",
        platform_settings=build_default_platform_ai_settings(),
    )

    cfg = build_keeper_config(
        "test_proj",
        _SAMPLE_PROJECT_CONFIG,
        llm=llm_config_from_effective_settings(resolved),
        profile_name=resolved.effective_profile,
        llm_source=resolved.effective_source,
    )

    assert cfg.profile_name == "balanced"
    assert cfg.llm_source == "project_default"
    assert cfg.llm.model == "qwen3-max"


def test_build_scout_config_backfills_legacy_assignment_when_project_root_provided(tmp_path: Path):
    project_root = tmp_path / "test_proj"
    group_dir = project_root / "groups" / "oc_group_001"
    group_dir.mkdir(parents=True)
    (group_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "group": {"id": "oc_group_001"},
                "scout": {"role": "You are a test group assistant."},
                "installed_skills": [
                    {"name": "intent-classifier-hybrid", "version": "1.0.0", "source": "project-local"}
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    skill_dir = project_root / "skills" / "promoted" / "intent-classifier-hybrid"
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        (
            "---\nname: intent-classifier-hybrid\nversion: 1.0.0\n"
            "description: Test skill\nskill_type: handler\n"
            "compatible_agent_roles:\n  - scout\n---\n"
        ),
        encoding="utf-8",
    )
    (skill_dir / "scripts" / "run.py").write_text('print("ok")\n', encoding="utf-8")

    cfg = build_scout_config(
        "test_proj",
        "oc_group_001",
        {
            "group": {"id": "oc_group_001"},
            "scout": {"role": "You are a test group assistant."},
            "installed_skills": [{"name": "intent-classifier-hybrid", "version": "1.0.0", "source": "project-local"}],
        },
        group_uuid="agent-uuid",
        project_root=project_root,
        project_config=_SAMPLE_PROJECT_CONFIG,
    )

    assert cfg.skills[0].local_path == "agents/scout__test_proj__agent-uuid/skills/intent-classifier-hybrid"
    saved = yaml.safe_load((group_dir / "config.yaml").read_text(encoding="utf-8"))
    assert saved["installed_skills"][0]["local_path"] == cfg.skills[0].local_path
