"""Kubernetes job entrypoint for one Forager pipeline run."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import structlog

from hive.forager.runner import ForagerRunner
from hive.runtime_workspace import projects_root_from_workspace_root

logger = structlog.get_logger("hive.forager.job_entrypoint")


async def _run_once() -> int:
    project_id = os.getenv("FORAGER_PROJECT_ID", "").strip()
    if not project_id:
        raise RuntimeError("FORAGER_PROJECT_ID must be set for the Forager workload entrypoint.")

    workspace_value = os.getenv("HIVE_WORKSPACE", "").strip()
    workspace_root = Path(workspace_value) if workspace_value else None
    workspace = projects_root_from_workspace_root(workspace_root)

    result = await ForagerRunner(workspace=workspace).run(project_id)
    logger.info(
        "forager.job_entrypoint.completed",
        project_id=project_id,
        pipeline_name=result.pipeline_name,
        success=result.success,
        error=result.error,
    )
    return 0 if result.success else 1


def main() -> int:
    return asyncio.run(_run_once())


if __name__ == "__main__":
    raise SystemExit(main())
