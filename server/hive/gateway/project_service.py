"""Project creation service — shared between GatewayBot and Dashboard API.

Encapsulates the logic for creating a project record, initialising its
directory structure, and registering the Keeper agent in the pool.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

import structlog
import yaml

from hive.runtime_workspace import render_runtime_template

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from hive.pool.base import AgentPool

logger = structlog.get_logger("hive.gateway.project_service")


def slugify(name: str) -> str:
    """Convert a display name to a URL-safe project ID (max 64 chars)."""
    slug = re.sub(r"\W+", "_", name).strip("_").lower()
    return slug[:64] or "project"


async def create_project(
    *,
    project_name: str,
    keywords: list[str],
    pm_user_id: str,
    session: AsyncSession,
    workspace: Path,
    template_name: str | None = None,
    templates_root: Path | None = None,
) -> str:
    """Persist a new project to the DB and initialise its directory structure.

    Args:
        project_name: Human-readable project name (used to generate project_id).
        keywords: Primary keywords for content filtering.
        pm_user_id: Platform username of the PM who owns the project.
        session: Active async DB session.
        workspace: Root directory for project files (e.g. ``projects/``).
        template_name: Optional template key (e.g. ``"starter-workspace"``).
            When supplied, template defaults are merged into config.yaml and
            pipeline/pipeline.yaml is written from template.pipeline_steps.
        templates_root: Override for templates directory (used in tests).

    Returns:
        The generated project_id string.
    """
    from hive.agent.ai_settings import build_default_project_ai_settings
    from hive.db.models import Agent as AgentModel
    from hive.db.models import Project as ProjectModel
    from hive.gateway.template_service import apply_template, get_template

    project_id = slugify(project_name)

    project = ProjectModel(
        id=project_id,
        name=project_name,
        status="active",
        pm_user_id=pm_user_id,
        config_path=f"projects/{project_id}/config.yaml",
    )
    session.add(project)
    # Flush project first so the FK constraint is satisfied when we add the keeper
    await session.flush()

    # Register the Keeper agent in the DB so the dashboard can display it
    keeper = AgentModel(
        id=f"keeper:{project_id}",
        project_id=project_id,
        role="keeper",
        config_path=f"projects/{project_id}/config.yaml",
        status="active",
    )
    session.add(keeper)
    await session.commit()

    project_dir = workspace / project_id
    project_dir.mkdir(parents=True, exist_ok=True)
    (project_dir / "groups").mkdir(exist_ok=True)
    (project_dir / "pipeline").mkdir(exist_ok=True)
    (project_dir / "memory").mkdir(exist_ok=True)

    config: dict = {
        "project": {
            "id": project_id,
            "name": project_name,
            "status": "active",
        },
        # Canonical owner field: platform username. Feishu identity is resolved
        # separately through project_pm_bindings during Keeper pairing.
        "pm_user_id": pm_user_id,
        "keeper_identity": {"name": "Keeper", "vibe": "professional, concise, data-driven"},
        "skill_policy": {
            "compatibility_only": True,
            "note": "Runtime installed-skill compatibility lane; PM product authorization is extension-first.",
            "install_grants": {
                "admin": {
                    "keeper": {"allow_any": True, "allow_override": True, "allowed_skills": []},
                    "scout": {"allow_any": True, "allow_override": True, "allowed_skills": []},
                },
                "system": {
                    "keeper": {"allow_any": True, "allow_override": True, "allowed_skills": []},
                    "scout": {"allow_any": True, "allow_override": True, "allowed_skills": []},
                },
            }
        },
        "llm": build_default_project_ai_settings().model_dump(exclude_none=True),
        "business_config": {
            "keywords": {"primary": keywords},
        },
        "operational_actions": {
            "packs": {},
            "approval_policy": {
                "approval_required": True,
                "required_role": "pm",
            },
            "connector_mode": "local_record_only",
            "external_writeback_enabled": False,
        },
        "schedules": {
            "heartbeat": {
                "cron": "0 * * * *",
                "prompt_file": "HEARTBEAT.md",
            },
        },
    }

    # Apply template defaults (skills, schedules, keeper vibe)
    template = None
    if template_name:
        try:
            template = get_template(template_name, templates_root)
            apply_template(config, template)
            logger.info(
                "project_service.template_applied",
                project_id=project_id,
                template=template_name,
            )
        except Exception as exc:
            logger.warning(
                "project_service.template_failed",
                template=template_name,
                error=str(exc),
            )

    (project_dir / "config.yaml").write_text(yaml.dump(config, allow_unicode=True), encoding="utf-8")

    # Write pipeline.yaml from template steps when available
    if template and template.pipeline_steps:
        pipeline_config = {
            "project_id": project_id,
            "pipeline_name": "main",
            "schedule": "0 * * * *",
            "steps": template.pipeline_steps,
            "step_configs": {},
        }
        (project_dir / "pipeline" / "pipeline.yaml").write_text(
            yaml.dump(pipeline_config, allow_unicode=True), encoding="utf-8"
        )
    (project_dir / "MEMORY.md").write_text(
        render_runtime_template("project/MEMORY.md.tpl", {"project_name": project_name}),
        encoding="utf-8",
    )
    (project_dir / "HEARTBEAT.md").write_text(
        render_runtime_template("project/HEARTBEAT.md.tpl"),
        encoding="utf-8",
    )
    (project_dir / "SCOUTS_REGISTRY.md").write_text(
        render_runtime_template("project/SCOUTS_REGISTRY.md.tpl"),
        encoding="utf-8",
    )

    logger.info("project_service.created", project_id=project_id, pm=pm_user_id)
    return project_id


async def activate_keeper(
    *,
    project_id: str,
    pool: AgentPool,
    workspace: Path,
) -> None:
    """Register the Keeper agent in the pool so it is ready to handle messages."""
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from hive.agent.ai_settings import llm_config_from_effective_settings, resolve_keeper_ai_settings
    from hive.agent.config import build_keeper_config
    from hive.config import get_settings, load_project_config

    project_config = load_project_config(project_id, workspace=workspace)
    settings = get_settings()
    engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with session_factory() as session:
            keeper_ai = await resolve_keeper_ai_settings(
                session,
                project_id=project_id,
                project_config=project_config,
            )
    finally:
        await engine.dispose()

    config = build_keeper_config(
        project_id,
        project_config,
        project_root=(workspace / project_id) if workspace is not None else None,
        llm=llm_config_from_effective_settings(keeper_ai),
        profile_name=keeper_ai.effective_profile,
        llm_source=keeper_ai.effective_source,
    )
    await pool.get_or_create(config)
    logger.info("project_service.keeper_activated", project_id=project_id)
