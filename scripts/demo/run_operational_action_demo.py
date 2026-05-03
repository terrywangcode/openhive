#!/usr/bin/env python3
"""Seed deterministic Operational Action Loop demo data.

Usage:
  cd server
  .venv/bin/python ../scripts/demo/run_operational_action_demo.py
  .venv/bin/python ../scripts/demo/run_operational_action_demo.py all
  .venv/bin/python ../scripts/demo/run_operational_action_demo.py customer_signal_triage
  .venv/bin/python ../scripts/demo/run_operational_action_demo.py policy_monitor
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_ROOT = REPO_ROOT / "server"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(1, str(SERVER_ROOT))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from hive.agent.scope import AgentScope  # noqa: E402
from hive.config import get_settings  # noqa: E402
from hive.db.migration_runner import run_pending_migrations  # noqa: E402
from hive.db.models import Project  # noqa: E402
from hive.db.scoped import ScopedDB  # noqa: E402
from hive.gateway.project_service import create_project  # noqa: E402
from hive.governance.operational_actions import (  # noqa: E402
    OperationalActionRuleProcessor,
    list_demo_pack_ids,
    load_demo_pack,
    seed_pack_sample_signals,
)
from hive.governance.operational_policy import approval_policy_from_project_config  # noqa: E402
from hive.runtime_workspace import default_projects_root, load_repo_env  # noqa: E402


def selected_pack_ids(pack_id: str | None) -> tuple[str, ...]:
    """Resolve the CLI pack selector into one or more deterministic pack ids."""
    available = tuple(list_demo_pack_ids())
    if pack_id is None or pack_id == "all":
        return available
    if pack_id not in available:
        raise ValueError(f"Unknown demo pack {pack_id!r}. Available: all, {', '.join(available)}")
    return (pack_id,)


async def _seed_pack(pack_id: str, *, migrate: bool) -> int:
    load_repo_env(override=False)
    settings = get_settings()
    if migrate:
        await asyncio.to_thread(run_pending_migrations, settings.database_url)
    engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    projects_root = default_projects_root()
    pack = load_demo_pack(pack_id)
    project_id = f"{pack.id}_demo"
    project_name = f"{pack.display_name} Demo"

    try:
        async with session_factory() as session:
            existing = (await session.execute(select(Project).where(Project.id == project_id))).scalars().first()
            if existing is None:
                await create_project(
                    project_name=project_name,
                    keywords=[pack.display_name],
                    pm_user_id="demo-operator",
                    session=session,
                    workspace=projects_root,
                )

        @asynccontextmanager
        async def _scoped_session_factory():
            async with session_factory() as scoped_session:
                yield scoped_session

        db = ScopedDB(
            AgentScope(project_id=project_id, agent_id=f"operational-action-seed:{project_id}"),
            _scoped_session_factory,
        )
        project_config = _enable_pack_in_project_config(
            project_id=project_id,
            pack_id=pack.id,
            projects_root=projects_root,
        )
        signal_ids = await seed_pack_sample_signals(project_id=project_id, pack=pack, db=db)
        result = await OperationalActionRuleProcessor(
            project_id=project_id,
            db=db,
            approval_policy=approval_policy_from_project_config(project_config),
        ).process_pack(pack)
    finally:
        await engine.dispose()

    print(f"Demo ready: {pack.display_name}")
    print(f"Project: {project_id}")
    print(f"Sample signals: {', '.join(str(item) for item in signal_ids) or '(none)'}")
    print(f"New pending actions: {len(result.generated_change_ids)}")
    for change_id in result.generated_change_ids:
        print(f"Pending action id: {change_id}")
    print(f"Open: http://localhost:3000/projects/{project_id}")
    print(f"Audit: http://localhost:3000/audit?scope=project&projectId={project_id}")
    return 0


def _enable_pack_in_project_config(*, project_id: str, pack_id: str, projects_root: Path) -> dict[str, object]:
    config_path = projects_root / project_id / "config.yaml"
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    config = raw if isinstance(raw, dict) else {}
    operational_actions = config.setdefault("operational_actions", {})
    if not isinstance(operational_actions, dict):
        operational_actions = {}
        config["operational_actions"] = operational_actions
    packs = operational_actions.setdefault("packs", {})
    if not isinstance(packs, dict):
        packs = {}
        operational_actions["packs"] = packs
    packs[pack_id] = {"enabled": True}
    operational_actions.setdefault("approval_policy", {"approval_required": True, "required_role": "pm"})
    operational_actions["connector_mode"] = "local_record_only"
    operational_actions["external_writeback_enabled"] = False
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(yaml.dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return config


async def _seed_selected_packs(pack_ids: tuple[str, ...], *, migrate: bool) -> int:
    for index, pack_id in enumerate(pack_ids):
        if index:
            print("")
        await _seed_pack(pack_id, migrate=migrate and index == 0)
    return 0


def main() -> int:
    available = list_demo_pack_ids()
    parser = argparse.ArgumentParser(description="Seed Operational Action Loop demo packs.")
    parser.add_argument(
        "pack_id",
        nargs="?",
        default="all",
        choices=["all", *available],
        help="Demo pack to seed. Defaults to all packs.",
    )
    parser.add_argument("--no-migrate", action="store_true", help="Skip pending DB migrations before seeding")
    args = parser.parse_args()
    return asyncio.run(_seed_selected_packs(selected_pack_ids(args.pack_id), migrate=not args.no_migrate))


if __name__ == "__main__":
    raise SystemExit(main())
