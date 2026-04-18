"""HTTP entrypoint for sandbox containers."""

# ruff: noqa: E402

from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


def _resolve_repo_root(module_path: Path) -> Path:
    """Resolve repo/package root for both source checkout and container image layouts."""
    resolved = module_path.resolve()
    for parent_index in (2, 3):
        candidate = resolved.parents[parent_index]
        if (candidate / "packages").exists():
            return candidate
    return resolved.parents[3]


# Add repo root to sys.path so packages.shared is importable when uvicorn starts
# this module from the `server/` working directory or from the sandbox image.
_REPO_ROOT_PATH = _resolve_repo_root(Path(__file__))
_REPO_ROOT = str(_REPO_ROOT_PATH)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from hive.config import get_settings
from hive.container.dev_task_runtime import SandboxTaskRuntime
from hive.container.dev_task_workspace import DevTaskWorkspaceManager
from hive.container.gateway_relay_client import GatewayRelayClient
from hive.container.sandbox_api import create_app
from hive.sandbox.backends.local import LocalSandboxBackend
from hive.sandbox.local_command_service import SandboxLocalCommandService
from hive.sandbox.service import SandboxCommandService


def _resolve_sandbox_storage_path(*, configured: Path, env_key: str, local_fallback: Path) -> Path:
    """Return writable sandbox storage, falling back for source-local startup."""
    if os.getenv(env_key):
        configured.mkdir(parents=True, exist_ok=True)
        return configured

    try:
        configured.mkdir(parents=True, exist_ok=True)
        probe = configured / ".openhive-write-test"
        probe.write_text("ok\n", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return configured
    except OSError:
        local_fallback.mkdir(parents=True, exist_ok=True)
        return local_fallback


settings = get_settings()
engine = create_async_engine(settings.database_url, echo=False)
session_factory = async_sessionmaker(engine, expire_on_commit=False)
tasks_root = _resolve_sandbox_storage_path(
    configured=settings.hive_sandbox_tasks_root,
    env_key="HIVE_SANDBOX_TASKS_ROOT",
    local_fallback=Path(_REPO_ROOT) / ".runtime" / "sandbox" / "tasks",
)
commands_root = _resolve_sandbox_storage_path(
    configured=settings.hive_sandbox_commands_root,
    env_key="HIVE_SANDBOX_COMMANDS_ROOT",
    local_fallback=Path(_REPO_ROOT) / ".runtime" / "sandbox" / "commands",
)
workspace_manager = DevTaskWorkspaceManager(tasks_root=tasks_root)
command_service = SandboxLocalCommandService(commands_root=commands_root)
relay_client = GatewayRelayClient() if settings.hive_sandbox_coding_backend == "relay_helper" else None
task_runtime = SandboxTaskRuntime(
    service=SandboxCommandService(
        session_factory=session_factory,
        backends={
            "codex": LocalSandboxBackend(
                workspace_manager=workspace_manager,
                command_service=command_service,
                relay_client=relay_client,
            )
        },
        codex_execution_mode=settings.hive_sandbox_coding_backend,
        codex_auth_mode=settings.hive_sandbox_codex_auth_mode,
        codex_auth_env_allowlist=settings.hive_sandbox_codex_env_allowlist,
        codex_model=settings.hive_sandbox_codex_model,
    )
)

app = create_app(
    session_factory=session_factory,
    task_runtime=task_runtime,
    command_service=command_service,
    workspace_manager=workspace_manager,
    sandbox_coding_backend=settings.hive_sandbox_coding_backend,
)
