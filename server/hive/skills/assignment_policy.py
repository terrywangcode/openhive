"""Policy helpers for actor-aware installed-skill assignment governance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ActorRole = Literal["pm", "admin", "system"]
TargetAgentRole = Literal["keeper", "scout"]
AssignmentMode = Literal["catalog", "override"]


@dataclass(frozen=True)
class SkillInstallGrant:
    """Resolved install/upgrade grant for one actor-role and target-agent-role pair."""

    allow_any: bool
    allow_override: bool
    allowed_skills: tuple[str, ...] = ()


_DEFAULT_GRANTS: dict[ActorRole, dict[TargetAgentRole, SkillInstallGrant]] = {
    "pm": {
        "keeper": SkillInstallGrant(allow_any=False, allow_override=False),
        "scout": SkillInstallGrant(allow_any=False, allow_override=False),
    },
    "admin": {
        "keeper": SkillInstallGrant(allow_any=True, allow_override=True),
        "scout": SkillInstallGrant(allow_any=True, allow_override=True),
    },
    "system": {
        "keeper": SkillInstallGrant(allow_any=True, allow_override=True),
        "scout": SkillInstallGrant(allow_any=True, allow_override=True),
    },
}


def resolve_skill_install_grant(
    project_config: dict,
    *,
    actor_role: ActorRole,
    target_agent_role: TargetAgentRole,
) -> SkillInstallGrant:
    """Return the resolved assignment grant from project config plus repo defaults."""
    grant = _DEFAULT_GRANTS[actor_role][target_agent_role]
    raw = (
        project_config.get("skill_policy", {})
        .get("install_grants", {})
        .get(actor_role, {})
        .get(target_agent_role, {})
    )
    if not isinstance(raw, dict):
        return grant

    allowed_skills_raw = raw.get("allowed_skills")
    if isinstance(allowed_skills_raw, list):
        allowed_skills = tuple(item for item in allowed_skills_raw if isinstance(item, str) and item)
    else:
        allowed_skills = grant.allowed_skills

    allow_any = raw.get("allow_any")
    allow_override = raw.get("allow_override")
    return SkillInstallGrant(
        allow_any=bool(allow_any) if isinstance(allow_any, bool) else grant.allow_any,
        allow_override=bool(allow_override) if isinstance(allow_override, bool) else grant.allow_override,
        allowed_skills=allowed_skills,
    )


def decide_skill_assignment(
    project_config: dict,
    *,
    actor_role: ActorRole,
    target_agent_role: TargetAgentRole,
    skill_name: str,
    mode: AssignmentMode,
    override_reason: str | None = None,
) -> tuple[bool, str]:
    """Return whether one actor may install or upgrade a skill for a target agent."""
    grant = resolve_skill_install_grant(
        project_config,
        actor_role=actor_role,
        target_agent_role=target_agent_role,
    )

    if mode == "override":
        if not grant.allow_override:
            return (
                False,
                f"Policy denied: actor '{actor_role}' may not use override installs for {target_agent_role}.",
            )
        if not isinstance(override_reason, str) or not override_reason.strip():
            return False, "Policy denied: override installs require a non-empty override_reason."
        return True, ""

    if grant.allow_any or skill_name in grant.allowed_skills:
        return True, ""

    allowlist = ", ".join(grant.allowed_skills) or "(none)"
    return (
        False,
        f"Policy denied: actor '{actor_role}' may not assign skill '{skill_name}' to {target_agent_role}. "
        f"Allowed skills: {allowlist}.",
    )


def list_installable_skills(
    project_config: dict,
    *,
    actor_role: ActorRole,
    target_agent_role: TargetAgentRole,
    available_skill_names: list[str],
) -> list[str]:
    """Return the effective catalog of installable skill names for one actor/target pair."""
    grant = resolve_skill_install_grant(
        project_config,
        actor_role=actor_role,
        target_agent_role=target_agent_role,
    )
    unique_names = list(dict.fromkeys(available_skill_names))
    if grant.allow_any:
        return unique_names
    allowset = set(grant.allowed_skills)
    return [name for name in unique_names if name in allowset]
