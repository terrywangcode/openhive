"""Preview-local installer service for setup and repeated-setup detection."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
from typing import Protocol

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from hive.db.migration_runner import run_pending_migrations
from hive.installer.envfile import EnvDocument
from hive.installer.errors import InstallerError
from hive.installer.models import SetupOptions, SetupResult, build_preview_local_install_state, generate_secret


class CommandRunner(Protocol):
    """Callable subprocess runner used for shell-backed setup steps."""

    def __call__(self, argv: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
        """Execute a local command and return a text-mode CompletedProcess."""


def run_command(argv: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Default text-mode subprocess runner for local preview lifecycle steps."""

    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False)


class InstallerService:
    """Implements the preview-local setup flow for the OpenHive repo checkout."""

    def __init__(self, *, command_runner: CommandRunner | None = None) -> None:
        self._command_runner = command_runner or run_command

    def setup(self, options: SetupOptions) -> SetupResult:
        """Run first-time setup for the supported preview-local path."""

        repo_root = options.repo_root.resolve()
        self._validate_repo_layout(repo_root)
        detection_sources = self._detect_existing_installation(repo_root)
        if detection_sources:
            joined = ", ".join(detection_sources)
            raise InstallerError(
                "OH-SETUP-001",
                "OpenHive setup refused to overwrite an existing installation. "
                f"Detected existing state from: {joined}. "
                "Use `openhive config`, `openhive reconfigure`, or `openhive status` instead.",
            )

        state = build_preview_local_install_state(options)
        env_values = self._build_env_values(options)
        self._write_env_file(repo_root / ".env", env_values)
        self._write_install_state(repo_root / ".openhive" / "install-state.json", state)

        warnings: list[str] = []
        if not options.skip_postgres_start:
            self._start_postgres(repo_root)
            asyncio.run(self._wait_for_postgres(env_values["DATABASE_URL"]))
        else:
            warnings.append("PostgreSQL bootstrap skipped.")
        if not options.skip_migrate:
            self._run_migrations(env_values["DATABASE_URL"], repo_root / "server")
        else:
            warnings.append("Database migrations skipped.")

        return SetupResult(
            install_state=state,
            warnings=warnings,
            next_steps=[
                "Start the backend: `make run`",
                "Start the dashboard: `cd web && npm run dev`",
                f"Open the dashboard: {state.dashboard_url}",
                "Check readiness: `openhive status` or `openhive doctor`",
            ],
        )

    def _validate_repo_layout(self, repo_root: Path) -> None:
        if not (repo_root / "server").is_dir() or not (repo_root / "web").is_dir():
            raise InstallerError(
                "OH-SETUP-002",
                f"Repo root {repo_root} does not look like an OpenHive checkout; "
                "expected `server/` and `web/` directories.",
            )

    def _detect_existing_installation(self, repo_root: Path) -> list[str]:
        detected: list[str] = []
        if (repo_root / ".openhive" / "install-state.json").exists():
            detected.append(".openhive/install-state.json")
        if (repo_root / ".env").exists():
            detected.append(".env")
        docker_result = self._command_runner(
            ["docker", "compose", "ps", "--services", "--status", "running"],
            cwd=repo_root,
        )
        if docker_result.returncode == 0 and "postgres" in docker_result.stdout.split():
            detected.append("docker compose postgres")
        return detected

    def _build_env_values(self, options: SetupOptions) -> dict[str, str]:
        db_password = options.db_password or generate_secret()
        dashboard_base_url = options.dashboard_base_url or f"http://localhost:{options.dashboard_port}"
        return {
            "DATABASE_URL": (
                f"postgresql+asyncpg://hive:{db_password}@localhost:{options.postgres_port}/hive"
            ),
            "DB_PASSWORD": db_password,
            "ANTHROPIC_API_KEY": options.anthropic_api_key,
            "OPENAI_API_KEY": options.openai_api_key,
            "DEEPSEEK_API_KEY": options.deepseek_api_key,
            "QWEN_API_KEY": options.qwen_api_key,
            "FEISHU_APP_ID": options.feishu_app_id,
            "FEISHU_APP_SECRET": options.feishu_app_secret,
            "FEISHU_VERIFICATION_TOKEN": options.feishu_verification_token,
            "FEISHU_ENCRYPT_KEY": options.feishu_encrypt_key,
            "HIVE_WORKSPACE": options.hive_workspace,
            "HIVE_MAX_ACTIVE_AGENTS": str(options.hive_max_active_agents),
            "HIVE_AGENT_IDLE_TIMEOUT": str(options.hive_agent_idle_timeout),
            "HIVE_INTERNAL_SECRET": options.hive_internal_secret or generate_secret(),
            "DASHBOARD_SESSION_SECRET": options.dashboard_session_secret or generate_secret(),
            "DASHBOARD_BASE_URL": dashboard_base_url,
            "HIVE_ADMIN_USERNAME": options.admin_username,
            "HIVE_ADMIN_PASSWORD": options.admin_password,
            "HIVE_ADMIN_FEISHU_USER_ID": options.admin_feishu_user_id,
            "OPENHIVE_INSTALL_MANAGED": "true",
        }

    def _write_env_file(self, path: Path, env_values: dict[str, str]) -> None:
        document = EnvDocument.from_path(path)
        document.write(path, env_values)

    def _write_install_state(self, path: Path, state) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(state.model_dump_json(indent=2) + "\n", encoding="utf-8")

    def _start_postgres(self, repo_root: Path) -> None:
        result = self._command_runner(["docker", "compose", "up", "-d", "postgres"], cwd=repo_root)
        if result.returncode != 0:
            stderr = result.stderr.strip() or result.stdout.strip() or "docker compose up failed"
            raise InstallerError("OH-SETUP-003", f"Failed to start PostgreSQL via docker compose: {stderr}")

    async def _wait_for_postgres(self, database_url: str, *, timeout_seconds: int = 30) -> None:
        deadline = asyncio.get_running_loop().time() + timeout_seconds
        last_error: str | None = None
        while asyncio.get_running_loop().time() < deadline:
            engine = create_async_engine(database_url)
            try:
                async with engine.connect() as connection:
                    await connection.execute(text("SELECT 1"))
                    return
            except Exception as exc:  # pragma: no cover - exercised through retry behavior in tests
                last_error = str(exc)
                await asyncio.sleep(1)
            finally:
                await engine.dispose()
        raise InstallerError("OH-SETUP-004", f"PostgreSQL did not become reachable in time: {last_error or 'timeout'}")

    def _run_migrations(self, database_url: str, server_dir: Path) -> None:
        try:
            run_pending_migrations(database_url, alembic_ini_path=server_dir / "alembic.ini")
        except Exception as exc:  # pragma: no cover - failure path exercised in tests
            raise InstallerError("OH-SETUP-005", f"Failed to apply database migrations: {exc}") from exc
