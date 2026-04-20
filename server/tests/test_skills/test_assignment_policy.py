"""Tests for actor-aware installed-skill assignment policy helpers."""

from __future__ import annotations

from hive.skills.assignment_policy import (
    decide_skill_assignment,
    list_installable_skills,
    resolve_skill_install_grant,
)


def test_default_pm_grant_requires_explicit_catalog_grants_for_keeper_and_scout() -> None:
    keeper_grant = resolve_skill_install_grant({}, actor_role="pm", target_agent_role="keeper")
    scout_grant = resolve_skill_install_grant({}, actor_role="pm", target_agent_role="scout")

    assert keeper_grant.allow_any is False
    assert keeper_grant.allow_override is False
    assert scout_grant.allow_any is False
    assert scout_grant.allow_override is False


def test_configured_allowlist_restricts_catalog_installs() -> None:
    project_config = {
        "skill_policy": {
            "install_grants": {
                "pm": {
                    "keeper": {
                        "allow_any": False,
                        "allow_override": False,
                        "allowed_skills": ["project-planner"],
                    }
                }
            }
        }
    }

    allowed, reason = decide_skill_assignment(
        project_config,
        actor_role="pm",
        target_agent_role="keeper",
        skill_name="incident-responder",
        mode="catalog",
    )

    assert allowed is False
    assert "project-planner" in reason


def test_override_requires_permission_and_reason() -> None:
    project_config = {
        "skill_policy": {
            "install_grants": {
                "admin": {
                    "keeper": {
                        "allow_any": False,
                        "allow_override": True,
                        "allowed_skills": [],
                    }
                }
            }
        }
    }

    allowed, reason = decide_skill_assignment(
        project_config,
        actor_role="admin",
        target_agent_role="keeper",
        skill_name="incident-responder",
        mode="override",
        override_reason="Urgent production triage",
    )
    assert allowed is True
    assert reason == ""

    denied, deny_reason = decide_skill_assignment(
        project_config,
        actor_role="admin",
        target_agent_role="keeper",
        skill_name="incident-responder",
        mode="override",
        override_reason="",
    )
    assert denied is False
    assert "override_reason" in deny_reason


def test_list_installable_skills_reflects_allowlist() -> None:
    project_config = {
        "skill_policy": {
            "install_grants": {
                "pm": {
                    "scout": {
                        "allow_any": False,
                        "allow_override": False,
                        "allowed_skills": ["intent-classifier", "data-query-basic"],
                    }
                }
            }
        }
    }

    visible = list_installable_skills(
        project_config,
        actor_role="pm",
        target_agent_role="scout",
        available_skill_names=["intent-classifier", "secret-skill", "data-query-basic"],
    )

    assert visible == ["intent-classifier", "data-query-basic"]
