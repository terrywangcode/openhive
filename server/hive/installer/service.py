"""Preview-local installer service for setup and repeated-setup detection."""

from __future__ import annotations

import asyncio
import difflib
import json
import shutil
import socket
import subprocess
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, cast
from urllib.parse import quote_plus

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from hive.db.migration_runner import get_repo_migration_heads, run_pending_migrations
from hive.installer.envfile import EnvDocument
from hive.installer.errors import InstallerError
from hive.installer.models import (
    BackupRecord,
    ConfigCategory,
    ConfigOptions,
    ConfigResult,
    DatabaseMode,
    DiagnosticLevel,
    DoctorCheck,
    DoctorResult,
    InstallMode,
    InstallState,
    LifecycleResult,
    ReconfigureOptions,
    SetupOptions,
    SetupResult,
    StatusConfigSummary,
    StatusReadiness,
    StatusResult,
    build_preview_local_install_state,
    generate_secret,
    utc_now_iso,
)


def build_database_url(*, password: str, port: int) -> str:
    """Build the managed local PostgreSQL URL with safe password quoting."""

    encoded_password = quote_plus(password)
    return f"postgresql+asyncpg://hive:{encoded_password}@localhost:{port}/hive"


class CommandRunner(Protocol):
    """Callable subprocess runner used for shell-backed setup steps."""

    def __call__(self, argv: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
        """Execute a local command and return a text-mode CompletedProcess."""
        ...


def run_command(argv: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Default text-mode subprocess runner for local preview lifecycle steps."""

    return cast(
        subprocess.CompletedProcess[str],
        subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False),
    )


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
        warnings: list[str] = []
        postgres_started = False
        try:
            if not options.skip_postgres_start:
                self._start_postgres(repo_root)
                postgres_started = True
                asyncio.run(self._wait_for_postgres(env_values["DATABASE_URL"]))
            else:
                warnings.append("PostgreSQL bootstrap skipped.")
            if not options.skip_migrate:
                self._run_migrations(env_values["DATABASE_URL"], repo_root / "server")
            else:
                warnings.append("Database migrations skipped.")
            self._write_env_file(repo_root / ".env", env_values)
            self._write_install_state(repo_root / ".openhive" / "install-state.json", state)
        except Exception:
            self._rollback_failed_setup(repo_root, postgres_started=postgres_started)
            raise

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

    def configure(self, options: ConfigOptions) -> ConfigResult:
        """Apply a partial config mutation to an existing preview-local install."""

        repo_root = options.repo_root.resolve()
        state = self._load_install_state(repo_root)
        env_path = repo_root / ".env"
        document = EnvDocument.from_path(env_path)
        env_values = dict(document.values)
        changed_fields: list[str] = []

        next_state = state
        if options.category == ConfigCategory.LANGUAGE:
            if options.ui_language is None:
                raise InstallerError("OH-CONFIG-001", "Language config requires `--lang`.")
            next_state = state.model_copy(update={"ui_language": options.ui_language, "updated_at": utc_now_iso()})
            changed_fields.append("install_state.ui_language")
        elif options.category == ConfigCategory.ADMIN:
            updates = {
                "HIVE_ADMIN_USERNAME": options.admin_username,
                "HIVE_ADMIN_PASSWORD": options.admin_password,
                "HIVE_ADMIN_FEISHU_USER_ID": options.admin_feishu_user_id,
            }
            changed_fields.extend(self._apply_env_updates(env_values, updates))
        elif options.category == ConfigCategory.PORTS:
            changed_fields.extend(self._apply_port_updates(env_values, state, options))
            next_state = self._state_with_updated_ports(state, options)
        elif options.category == ConfigCategory.DATABASE:
            changed_fields.extend(self._apply_database_updates(env_values, state, options))
            next_state = self._state_with_updated_ports(state, options)
        elif options.category == ConfigCategory.LLM:
            updates = {
                "ANTHROPIC_API_KEY": options.anthropic_api_key,
                "OPENAI_API_KEY": options.openai_api_key,
                "DEEPSEEK_API_KEY": options.deepseek_api_key,
                "QWEN_API_KEY": options.qwen_api_key,
            }
            changed_fields.extend(self._apply_env_updates(env_values, updates))
            next_state = self._state_with_updated_llm(state, env_values)
        elif options.category == ConfigCategory.FEISHU:
            updates = {
                "FEISHU_APP_ID": options.feishu_app_id,
                "FEISHU_APP_SECRET": options.feishu_app_secret,
                "FEISHU_VERIFICATION_TOKEN": options.feishu_verification_token,
                "FEISHU_ENCRYPT_KEY": options.feishu_encrypt_key,
            }
            changed_fields.extend(self._apply_env_updates(env_values, updates))
            next_state = self._state_with_updated_feishu(state, env_values)
        elif options.category == ConfigCategory.RUNTIME:
            updates = {
                "HIVE_WORKSPACE": options.hive_workspace,
                "HIVE_MAX_ACTIVE_AGENTS": self._optional_int_str(options.hive_max_active_agents),
                "HIVE_AGENT_IDLE_TIMEOUT": self._optional_int_str(options.hive_agent_idle_timeout),
                "HIVE_INTERNAL_SECRET": options.hive_internal_secret,
            }
            changed_fields.extend(self._apply_env_updates(env_values, updates))
        elif options.category == ConfigCategory.DASHBOARD:
            updates = {
                "DASHBOARD_BASE_URL": options.dashboard_base_url,
                "DASHBOARD_SESSION_SECRET": options.dashboard_session_secret,
            }
            changed_fields.extend(self._apply_env_updates(env_values, updates))
            next_state = state.model_copy(
                update={
                    "dashboard_url": options.dashboard_base_url or state.dashboard_url,
                    "updated_at": utc_now_iso(),
                }
            )
        else:  # pragma: no cover - guarded by enum parsing
            raise InstallerError("OH-CONFIG-002", f"Unsupported config category: {options.category}")

        if not changed_fields:
            return ConfigResult(install_state=state, backups=[], changed_fields=[], applied=False)

        diff_lines = self._build_diff_lines(state, next_state, document.values, env_values)
        if options.dry_run:
            return ConfigResult(
                install_state=next_state,
                backups=[],
                changed_fields=changed_fields,
                diff_lines=diff_lines,
                applied=False,
            )

        backups: list[BackupRecord] = []
        if self._is_risky_change(options.category):
            if not options.assume_yes:
                raise InstallerError(
                    "OH-CONFIG-003",
                    "This config change is marked risky. Re-run with `--yes` to confirm the mutation.",
                )
            backups = self._backup_before_mutation(repo_root, reason=f"config-{options.category.value}")

        document.write(env_path, env_values)
        self._write_install_state(repo_root / ".openhive" / "install-state.json", next_state)
        return ConfigResult(
            install_state=next_state,
            backups=backups,
            changed_fields=changed_fields,
            diff_lines=diff_lines,
        )

    def reconfigure(self, options: ReconfigureOptions) -> ConfigResult:
        """Replay setup for an existing install using current values as defaults."""

        repo_root = options.repo_root.resolve()
        state = self._load_install_state(repo_root)
        env_values = dict(EnvDocument.from_path(repo_root / ".env").values)
        setup_options = self._merge_reconfigure_options(repo_root, state, env_values, options)
        next_state = build_preview_local_install_state(setup_options, created_at=state.created_at).model_copy(
            update={"updated_at": utc_now_iso()}
        )
        next_env_values = self._build_env_values(setup_options)
        changed_fields = self._describe_full_mutation(env_values, next_env_values, state, next_state)
        if not changed_fields:
            return ConfigResult(install_state=state, backups=[], changed_fields=[], applied=False)

        diff_lines = self._build_diff_lines(state, next_state, env_values, next_env_values)
        if options.dry_run:
            return ConfigResult(
                install_state=next_state,
                backups=[],
                changed_fields=changed_fields,
                diff_lines=diff_lines,
                applied=False,
            )
        if not options.assume_yes:
            raise InstallerError(
                "OH-RECONFIGURE-001",
                "Reconfigure needs confirmation. Review the diff and re-run with `--yes` to apply it.",
            )

        backups = self._backup_before_mutation(repo_root, reason="reconfigure")
        EnvDocument.from_path(repo_root / ".env").write(repo_root / ".env", next_env_values)
        self._write_install_state(repo_root / ".openhive" / "install-state.json", next_state)
        if not options.skip_postgres_start:
            self._start_postgres(repo_root)
            asyncio.run(self._wait_for_postgres(next_env_values["DATABASE_URL"]))
        if not options.skip_migrate:
            self._run_migrations(next_env_values["DATABASE_URL"], repo_root / "server")

        return ConfigResult(
            install_state=next_state,
            backups=backups,
            changed_fields=changed_fields,
            diff_lines=diff_lines,
        )

    def status(self, repo_root: Path) -> StatusResult:
        """Return a read-only installer status snapshot."""

        raw_state, warnings = self._read_state_snapshot(repo_root)
        env_values = EnvDocument.from_path(repo_root / ".env").values
        ports = self._object_map(raw_state.get("ports"))
        features = self._object_map(raw_state.get("features"))
        dashboard_url = self._string_or_none(raw_state.get("dashboard_url")) or env_values.get("DASHBOARD_BASE_URL")
        api_url = self._string_or_none(raw_state.get("api_url")) or "http://localhost:8080"
        postgres_ready = self._postgres_reachable(env_values.get("DATABASE_URL", ""))
        api_ready = self._http_reachable(f"{api_url.rstrip('/')}/healthz") if api_url else False
        dashboard_ready = self._http_reachable(dashboard_url) if dashboard_url else False

        next_steps: list[str] = []
        if not postgres_ready:
            next_steps.append("Start PostgreSQL: `docker compose up -d postgres`")
        if not api_ready:
            next_steps.append("Start the backend: `make run`")
        if not dashboard_ready:
            next_steps.append("Start the dashboard: `cd web && npm run dev`")

        return StatusResult(
            installed=bool(raw_state.get("installed", False)),
            install_mode=str(raw_state.get("install_mode", "unknown")),
            database_mode=str(raw_state.get("database_mode", "unknown")),
            dashboard_url=dashboard_url,
            api_url=api_url,
            ports={
                "dashboard": self._optional_int(ports.get("dashboard")),
                "api": self._optional_int(ports.get("api")),
                "postgres": self._optional_int(ports.get("postgres")),
            },
            readiness=StatusReadiness(
                postgres=postgres_ready,
                api=api_ready,
                dashboard=dashboard_ready,
            ),
            config=StatusConfigSummary(
                llm_configured=bool(features.get("llm_configured", False)),
                feishu_configured=bool(features.get("feishu_configured", False)),
                language=str(raw_state.get("ui_language", "en")),
            ),
            warnings=warnings,
            next_steps=next_steps,
        )

    def doctor(self, repo_root: Path) -> DoctorResult:
        """Run read-only diagnostics for the preview-local install surface."""

        raw_state, warnings = self._read_state_snapshot(repo_root)
        env_path = repo_root / ".env"
        env_values = EnvDocument.from_path(env_path).values
        ports = self._object_map(raw_state.get("ports"))
        features = self._object_map(raw_state.get("features"))
        checks: list[DoctorCheck] = [
            DoctorCheck(
                check_id="install_state.exists",
                status=(
                    DiagnosticLevel.OK
                    if (repo_root / ".openhive" / "install-state.json").exists()
                    else DiagnosticLevel.ERROR
                ),
                summary=(
                    "Install-state file is present."
                    if (repo_root / ".openhive" / "install-state.json").exists()
                    else "Install-state file is missing."
                ),
                remediation="Run `openhive setup` to create install-state metadata."
                if not (repo_root / ".openhive" / "install-state.json").exists()
                else None,
            ),
            DoctorCheck(
                check_id="env.exists",
                status=DiagnosticLevel.OK if env_path.exists() else DiagnosticLevel.ERROR,
                summary="Managed env file is present." if env_path.exists() else "Managed env file is missing.",
                remediation=(
                    "Run `openhive setup` or restore the managed `.env` file."
                    if not env_path.exists()
                    else None
                ),
            ),
        ]
        checks.extend(
            [
                self._tool_check("docker", "docker"),
                self._docker_daemon_check(repo_root),
                self._tool_check("uv", "uv"),
                self._tool_check("npm", "npm"),
            ]
        )

        postgres_ready = self._postgres_reachable(env_values.get("DATABASE_URL", ""))
        checks.append(
            DoctorCheck(
                check_id="postgres.reachable",
                status=DiagnosticLevel.OK if postgres_ready else DiagnosticLevel.ERROR,
                summary="PostgreSQL is reachable." if postgres_ready else "PostgreSQL is not reachable.",
                remediation="Start PostgreSQL with `docker compose up -d postgres` and verify `DATABASE_URL`."
                if not postgres_ready
                else None,
            )
        )

        checks.append(self._migration_check(env_values))

        api_url = self._string_or_none(raw_state.get("api_url")) or "http://localhost:8080"
        dashboard_url = self._string_or_none(raw_state.get("dashboard_url")) or env_values.get("DASHBOARD_BASE_URL")
        api_ready = self._http_reachable(f"{api_url.rstrip('/')}/healthz") if api_url else False
        dashboard_ready = self._http_reachable(dashboard_url) if dashboard_url else False
        checks.extend(
            [
                self._port_check("ports.api", self._optional_int(ports.get("api"))),
                self._port_check("ports.dashboard", self._optional_int(ports.get("dashboard"))),
                self._port_check("ports.postgres", self._optional_int(ports.get("postgres"))),
                DoctorCheck(
                    check_id="api.reachable",
                    status=DiagnosticLevel.OK if api_ready else DiagnosticLevel.WARN,
                    summary=(
                        "API health endpoint is reachable."
                        if api_ready
                        else "API health endpoint is not reachable."
                    ),
                    remediation="Start the backend with `make run`." if not api_ready else None,
                ),
                DoctorCheck(
                    check_id="dashboard.reachable",
                    status=DiagnosticLevel.OK if dashboard_ready else DiagnosticLevel.WARN,
                    summary="Dashboard URL is reachable." if dashboard_ready else "Dashboard URL is not reachable.",
                    remediation="Start the dashboard with `cd web && npm run dev`." if not dashboard_ready else None,
                ),
            ]
        )

        llm_configured = bool(features.get("llm_configured", False))
        feishu_configured = bool(features.get("feishu_configured", False))
        checks.extend(
            [
                DoctorCheck(
                    check_id="integrations.llm",
                    status=DiagnosticLevel.OK if llm_configured else DiagnosticLevel.WARN,
                    summary="At least one LLM provider is configured."
                    if llm_configured
                    else "No LLM provider key is configured.",
                    remediation="Set one provider key with `openhive config --category llm`."
                    if not llm_configured
                    else None,
                ),
                DoctorCheck(
                    check_id="integrations.feishu",
                    status=DiagnosticLevel.OK if feishu_configured else DiagnosticLevel.WARN,
                    summary="Feishu integration is configured."
                    if feishu_configured
                    else "Feishu integration is optional and not configured.",
                    remediation="Configure Feishu only if you need bot messaging."
                    if not feishu_configured
                    else None,
                ),
            ]
        )
        checks.extend(
            DoctorCheck(
                check_id=f"install_state.warning.{index}",
                status=DiagnosticLevel.WARN,
                summary=warning,
            )
            for index, warning in enumerate(warnings, start=1)
        )
        return DoctorResult(checks=checks)

    def update_installation(
        self,
        repo_root: Path,
        *,
        assume_yes: bool,
        skip_migrate: bool = False,
    ) -> LifecycleResult:
        """Run the conservative preview-local update flow."""

        repo_root = repo_root.resolve()
        state = self._load_install_state(repo_root)
        self._require_supported_lifecycle_mode(state, command_name="update")
        if not assume_yes:
            raise InstallerError(
                "OH-UPDATE-001",
                "Update needs confirmation. Re-run with `--yes` to refresh installer metadata and migrations.",
            )

        backups = self._backup_before_mutation(repo_root, reason="update")
        actions: list[str] = ["Backed up managed config files."]
        next_state = state.model_copy(
            update={
                "updated_at": utc_now_iso(),
                "install_fingerprint": state.install_fingerprint.model_copy(update={"cli_generation": "installer-v1"})
                if state.install_fingerprint
                else state.install_fingerprint,
            }
        )
        self._write_install_state(repo_root / ".openhive" / "install-state.json", next_state)
        if not skip_migrate:
            env_values = EnvDocument.from_path(repo_root / ".env").values
            database_url = env_values.get("DATABASE_URL", "")
            if database_url:
                self._run_migrations(database_url, repo_root / "server")
                actions.append("Applied pending database migrations.")
            else:
                actions.append("Skipped migrations because DATABASE_URL is missing.")
        else:
            actions.append("Skipped database migrations.")
        return LifecycleResult(backups=backups, actions=actions, install_state=next_state)

    def uninstall_installation(self, repo_root: Path, *, assume_yes: bool) -> LifecycleResult:
        """Perform a preserve-by-default uninstall for preview-local installs."""

        repo_root = repo_root.resolve()
        state = self._load_install_state(repo_root)
        self._require_supported_lifecycle_mode(state, command_name="uninstall")
        if not assume_yes:
            raise InstallerError(
                "OH-UNINSTALL-001",
                "Uninstall needs confirmation. "
                "Re-run with `--yes` to mark the install inactive and stop managed services.",
            )

        backups = self._backup_before_mutation(repo_root, reason="uninstall")
        actions = ["Backed up managed config files."]
        self._run_compose_if_present(
            repo_root,
            ["docker", "compose", "stop", *state.managed_resources.docker_services],
            actions,
        )
        next_state = state.model_copy(update={"installed": False, "updated_at": utc_now_iso()})
        self._write_install_state(repo_root / ".openhive" / "install-state.json", next_state)
        actions.append("Marked install-state as uninstalled while preserving data and config files.")
        return LifecycleResult(backups=backups, actions=actions, install_state=next_state)

    def purge_installation(self, repo_root: Path, *, confirmation: str) -> LifecycleResult:
        """Remove only managed local resources after explicit typed confirmation."""

        repo_root = repo_root.resolve()
        state = self._load_install_state(repo_root)
        self._require_supported_lifecycle_mode(state, command_name="purge")
        if confirmation != "PURGE OPENHIVE":
            raise InstallerError(
                "OH-PURGE-001",
                "Purge requires the exact confirmation string `PURGE OPENHIVE`.",
            )

        backups = self._backup_before_mutation(repo_root, reason="purge")
        actions = ["Backed up managed config files before purge."]
        self._run_compose_if_present(
            repo_root,
            ["docker", "compose", "rm", "-sf", *state.managed_resources.docker_services],
            actions,
        )
        for volume in state.managed_resources.docker_volumes:
            volume_name = f"{repo_root.name}_{volume}"
            result = self._command_runner(["docker", "volume", "rm", volume_name], cwd=repo_root)
            if result.returncode == 0:
                actions.append(f"Removed Docker volume `{volume_name}`.")
            else:
                reason = result.stderr.strip() or result.stdout.strip() or "not present"
                actions.append(f"Skipped Docker volume `{volume_name}`: {reason}")

        for relative_path in state.managed_resources.local_files:
            target = repo_root / relative_path
            if target.exists():
                target.unlink()
                actions.append(f"Removed file `{relative_path}`.")
        backup_dir = state.paths.backup_dir
        for relative_dir in state.managed_resources.local_dirs:
            if relative_dir == backup_dir:
                actions.append(
                    f"Preserved backup directory `{relative_dir}` so the latest lifecycle backups remain available."
                )
                continue
            target = repo_root / relative_dir
            if target.exists():
                shutil.rmtree(target)
                actions.append(f"Removed directory `{relative_dir}`.")
        return LifecycleResult(backups=backups, actions=actions, install_state=None)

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
            "DATABASE_URL": build_database_url(password=db_password, port=options.postgres_port),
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

    def _rollback_failed_setup(self, repo_root: Path, *, postgres_started: bool) -> None:
        env_path = repo_root / ".env"
        install_state_path = repo_root / ".openhive" / "install-state.json"
        if env_path.exists():
            env_path.unlink()
        if install_state_path.exists():
            install_state_path.unlink()
        if postgres_started:
            self._command_runner(["docker", "compose", "stop", "postgres"], cwd=repo_root)

    def _load_install_state(self, repo_root: Path) -> InstallState:
        state_path = repo_root / ".openhive" / "install-state.json"
        if not state_path.exists():
            raise InstallerError(
                "OH-CONFIG-004",
                "OpenHive install-state.json is missing. Run `openhive setup` before `openhive config`.",
            )
        return InstallState.model_validate(json.loads(state_path.read_text(encoding="utf-8")))

    def _read_state_snapshot(self, repo_root: Path) -> tuple[dict[str, object], list[str]]:
        state_path = repo_root / ".openhive" / "install-state.json"
        if not state_path.exists():
            return {}, ["Install-state file is missing."]
        raw_payload = json.loads(state_path.read_text(encoding="utf-8"))
        warnings: list[str] = []
        if not isinstance(raw_payload, Mapping):
            warnings.append("Install-state metadata is not a JSON object.")
            return {}, warnings
        try:
            InstallState.model_validate(raw_payload)
        except Exception as exc:
            warnings.append(f"Install-state metadata is partial or stale: {exc}")
        return {str(key): value for key, value in raw_payload.items()}, warnings

    def _require_supported_lifecycle_mode(self, state: InstallState, *, command_name: str) -> None:
        if state.install_mode != InstallMode.PREVIEW_LOCAL:
            raise InstallerError(
                "OH-LIFECYCLE-001",
                f"`openhive {command_name}` currently supports only `preview_local` installs. "
                f"Found install_mode={state.install_mode.value}.",
            )
        if state.database_mode != DatabaseMode.DOCKER_POSTGRES:
            raise InstallerError(
                "OH-LIFECYCLE-002",
                f"`openhive {command_name}` currently supports only `docker_postgres` preview installs. "
                f"Found database_mode={state.database_mode.value}.",
            )

    def _apply_env_updates(self, env_values: dict[str, str], updates: dict[str, str | None]) -> list[str]:
        changed_fields: list[str] = []
        for key, value in updates.items():
            if value is None:
                continue
            if env_values.get(key) == value:
                continue
            env_values[key] = value
            changed_fields.append(f"env.{key}")
        return changed_fields

    def _apply_port_updates(
        self,
        env_values: dict[str, str],
        state: InstallState,
        options: ConfigOptions,
    ) -> list[str]:
        dashboard_port = options.dashboard_port or state.ports.dashboard
        postgres_port = options.postgres_port or state.ports.postgres or 5432
        db_password = env_values.get("DB_PASSWORD", "")
        return self._apply_env_updates(
            env_values,
            {
                "DATABASE_URL": build_database_url(password=db_password, port=postgres_port),
                "DASHBOARD_BASE_URL": options.dashboard_base_url or f"http://localhost:{dashboard_port}",
            },
        )

    def _apply_database_updates(
        self,
        env_values: dict[str, str],
        state: InstallState,
        options: ConfigOptions,
    ) -> list[str]:
        changed_fields: list[str] = []
        if options.db_password is not None:
            if env_values.get("DB_PASSWORD") != options.db_password:
                changed_fields.append("env.DB_PASSWORD")
            env_values["DB_PASSWORD"] = options.db_password
        changed_fields.extend(self._apply_port_updates(env_values, state, options))
        return changed_fields

    def _state_with_updated_ports(self, state: InstallState, options: ConfigOptions) -> InstallState:
        ports = state.ports.model_copy(
            update={
                "dashboard": options.dashboard_port or state.ports.dashboard,
                "api": options.api_port or state.ports.api,
                "postgres": options.postgres_port or state.ports.postgres,
            }
        )
        return state.model_copy(
            update={
                "ports": ports,
                "dashboard_url": f"http://localhost:{ports.dashboard}",
                "api_url": f"http://localhost:{ports.api}",
                "updated_at": utc_now_iso(),
            }
        )

    def _state_with_updated_llm(self, state: InstallState, env_values: dict[str, str]) -> InstallState:
        llm_provider: str | None = None
        for provider, key in (
            ("anthropic", "ANTHROPIC_API_KEY"),
            ("openai", "OPENAI_API_KEY"),
            ("deepseek", "DEEPSEEK_API_KEY"),
            ("qwen", "QWEN_API_KEY"),
        ):
            if env_values.get(key, "").strip():
                llm_provider = provider
                break
        return state.model_copy(
            update={
                "features": state.features.model_copy(update={"llm_configured": llm_provider is not None}),
                "integrations": state.integrations.model_copy(update={"llm_provider": llm_provider}),
                "updated_at": utc_now_iso(),
            }
        )

    def _state_with_updated_feishu(self, state: InstallState, env_values: dict[str, str]) -> InstallState:
        enabled = all(
            env_values.get(key, "").strip()
            for key in (
                "FEISHU_APP_ID",
                "FEISHU_APP_SECRET",
                "FEISHU_VERIFICATION_TOKEN",
                "FEISHU_ENCRYPT_KEY",
            )
        )
        return state.model_copy(
            update={
                "features": state.features.model_copy(update={"feishu_configured": enabled}),
                "integrations": state.integrations.model_copy(update={"feishu_enabled": enabled}),
                "updated_at": utc_now_iso(),
            }
        )

    def _is_risky_change(self, category: ConfigCategory) -> bool:
        return category in {
            ConfigCategory.ADMIN,
            ConfigCategory.PORTS,
            ConfigCategory.DATABASE,
            ConfigCategory.FEISHU,
            ConfigCategory.RUNTIME,
            ConfigCategory.DASHBOARD,
        }

    def _backup_before_mutation(self, repo_root: Path, *, reason: str) -> list[BackupRecord]:
        backup_dir = repo_root / ".openhive" / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%SZ")
        backups: list[BackupRecord] = []
        for relative_path in (Path(".env"), Path(".openhive") / "install-state.json"):
            source = repo_root / relative_path
            if not source.exists():
                continue
            target = backup_dir / f"{timestamp}-{reason}-{source.name}"
            shutil.copy2(source, target)
            backups.append(BackupRecord(source=str(relative_path), backup=str(target.relative_to(repo_root))))
        return backups

    def _merge_reconfigure_options(
        self,
        repo_root: Path,
        state: InstallState,
        env_values: dict[str, str],
        options: ReconfigureOptions,
    ) -> SetupOptions:
        dashboard_base_url = options.dashboard_base_url
        if dashboard_base_url is None and options.dashboard_port is not None:
            dashboard_base_url = f"http://localhost:{options.dashboard_port}"
        if dashboard_base_url is None:
            dashboard_base_url = env_values.get("DASHBOARD_BASE_URL", state.dashboard_url)

        api_base_url = options.api_base_url
        if api_base_url is None and options.api_port is not None:
            api_base_url = f"http://localhost:{options.api_port}"
        if api_base_url is None:
            api_base_url = state.api_url

        return SetupOptions(
            repo_root=repo_root,
            ui_language=options.ui_language or state.ui_language,
            dashboard_port=options.dashboard_port or state.ports.dashboard,
            api_port=options.api_port or state.ports.api,
            postgres_port=options.postgres_port or state.ports.postgres or 5432,
            admin_username=options.admin_username or env_values.get("HIVE_ADMIN_USERNAME", "admin"),
            admin_password=options.admin_password or env_values.get("HIVE_ADMIN_PASSWORD", "change-me"),
            admin_feishu_user_id=options.admin_feishu_user_id or env_values.get("HIVE_ADMIN_FEISHU_USER_ID", ""),
            anthropic_api_key=options.anthropic_api_key or env_values.get("ANTHROPIC_API_KEY", ""),
            openai_api_key=options.openai_api_key or env_values.get("OPENAI_API_KEY", ""),
            deepseek_api_key=options.deepseek_api_key or env_values.get("DEEPSEEK_API_KEY", ""),
            qwen_api_key=options.qwen_api_key or env_values.get("QWEN_API_KEY", ""),
            feishu_app_id=options.feishu_app_id or env_values.get("FEISHU_APP_ID", ""),
            feishu_app_secret=options.feishu_app_secret or env_values.get("FEISHU_APP_SECRET", ""),
            feishu_verification_token=options.feishu_verification_token
            or env_values.get("FEISHU_VERIFICATION_TOKEN", ""),
            feishu_encrypt_key=options.feishu_encrypt_key or env_values.get("FEISHU_ENCRYPT_KEY", ""),
            dashboard_base_url=dashboard_base_url,
            api_base_url=api_base_url,
            db_password=options.db_password or env_values.get("DB_PASSWORD", ""),
            dashboard_session_secret=options.dashboard_session_secret
            or env_values.get("DASHBOARD_SESSION_SECRET", ""),
            hive_internal_secret=options.hive_internal_secret or env_values.get("HIVE_INTERNAL_SECRET", ""),
            hive_workspace=options.hive_workspace or env_values.get("HIVE_WORKSPACE", ".runtime"),
            hive_max_active_agents=options.hive_max_active_agents
            or int(env_values.get("HIVE_MAX_ACTIVE_AGENTS", "20")),
            hive_agent_idle_timeout=options.hive_agent_idle_timeout
            or int(env_values.get("HIVE_AGENT_IDLE_TIMEOUT", "900")),
            skip_postgres_start=options.skip_postgres_start,
            skip_migrate=options.skip_migrate,
        )

    def _build_diff_lines(
        self,
        current_state: InstallState,
        next_state: InstallState,
        current_env: dict[str, str],
        next_env: dict[str, str],
    ) -> list[str]:
        current_payload = {
            "install_state": current_state.model_dump(mode="json"),
            "env": self._redacted_env_snapshot(current_env, baseline=current_env),
        }
        next_payload = {
            "install_state": next_state.model_dump(mode="json"),
            "env": self._redacted_env_snapshot(next_env, baseline=current_env),
        }
        return list(
            difflib.unified_diff(
                json.dumps(current_payload, indent=2, sort_keys=True).splitlines(),
                json.dumps(next_payload, indent=2, sort_keys=True).splitlines(),
                fromfile="current",
                tofile="next",
                lineterm="",
            )
        )

    def _redacted_env_snapshot(self, env_values: dict[str, str], *, baseline: dict[str, str]) -> dict[str, str]:
        redacted: dict[str, str] = {}
        secret_keys = {
            "DB_PASSWORD",
            "ANTHROPIC_API_KEY",
            "OPENAI_API_KEY",
            "DEEPSEEK_API_KEY",
            "QWEN_API_KEY",
            "FEISHU_APP_SECRET",
            "FEISHU_VERIFICATION_TOKEN",
            "FEISHU_ENCRYPT_KEY",
            "HIVE_INTERNAL_SECRET",
            "DASHBOARD_SESSION_SECRET",
            "HIVE_ADMIN_PASSWORD",
        }
        for key in sorted(env_values):
            value = env_values[key]
            if key not in secret_keys:
                redacted[key] = value
                continue
            previous = baseline.get(key, "")
            if not value:
                redacted[key] = "not configured"
            elif value == previous:
                redacted[key] = "configured"
            else:
                redacted[key] = "updated"
        return redacted

    def _describe_full_mutation(
        self,
        current_env: dict[str, str],
        next_env: dict[str, str],
        current_state: InstallState,
        next_state: InstallState,
    ) -> list[str]:
        changed_fields = [
            f"env.{key}" for key in sorted(next_env) if current_env.get(key) != next_env.get(key)
        ]
        current_state_payload = current_state.model_dump(mode="json")
        next_state_payload = next_state.model_dump(mode="json")
        changed_fields.extend(
            [
                f"install_state.{key}"
                for key in sorted(next_state_payload)
                if current_state_payload.get(key) != next_state_payload.get(key)
            ]
        )
        return changed_fields

    def _optional_int_str(self, value: int | None) -> str | None:
        if value is None:
            return None
        return str(value)

    def _optional_int(self, value: object) -> int | None:
        if value is None:
            return None
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(value)
        if isinstance(value, str):
            try:
                return int(value)
            except ValueError:
                return None
        return None

    def _object_map(self, value: object) -> dict[str, object]:
        if not isinstance(value, Mapping):
            return {}
        return {str(key): item for key, item in value.items()}

    def _string_or_none(self, value: object) -> str | None:
        if value is None:
            return None
        text_value = str(value).strip()
        return text_value or None

    def _tool_check(self, check_id: str, tool_name: str) -> DoctorCheck:
        available = shutil.which(tool_name) is not None
        return DoctorCheck(
            check_id=f"tool.{check_id}",
            status=DiagnosticLevel.OK if available else DiagnosticLevel.ERROR,
            summary=f"{tool_name} is available." if available else f"{tool_name} is not available.",
            remediation=f"Install `{tool_name}` and re-run the installer checks." if not available else None,
        )

    def _docker_daemon_check(self, repo_root: Path) -> DoctorCheck:
        if shutil.which("docker") is None:
            return DoctorCheck(
                check_id="docker.daemon",
                status=DiagnosticLevel.ERROR,
                summary="Docker CLI is missing, so daemon reachability cannot be verified.",
                remediation="Install Docker Desktop or the Docker CLI first.",
            )
        result = self._command_runner(["docker", "info"], cwd=repo_root)
        ok = result.returncode == 0
        return DoctorCheck(
            check_id="docker.daemon",
            status=DiagnosticLevel.OK if ok else DiagnosticLevel.ERROR,
            summary="Docker daemon is reachable." if ok else "Docker daemon is not reachable.",
            remediation="Start Docker and re-run `openhive doctor`." if not ok else None,
        )

    def _http_reachable(self, url: str) -> bool:
        try:
            response = httpx.get(url, timeout=2.0, follow_redirects=True)
        except httpx.HTTPError:
            return False
        return response.status_code < 500

    def _postgres_reachable(self, database_url: str) -> bool:
        if not database_url:
            return False
        try:
            asyncio.run(self._wait_for_postgres(database_url, timeout_seconds=1))
        except InstallerError:
            return False
        return True

    def _migration_check(self, env_values: dict[str, str]) -> DoctorCheck:
        database_url = env_values.get("DATABASE_URL", "")
        if not database_url:
            return DoctorCheck(
                check_id="migrations.current",
                status=DiagnosticLevel.ERROR,
                summary="DATABASE_URL is missing, so migration status cannot be checked.",
                remediation="Restore or configure the managed database settings first.",
            )
        try:
            repo_heads = get_repo_migration_heads()
            current_heads = asyncio.run(self._database_migration_heads(database_url))
        except Exception as exc:
            return DoctorCheck(
                check_id="migrations.current",
                status=DiagnosticLevel.ERROR,
                summary=f"Migration status could not be checked: {exc}",
                remediation="Verify database reachability and the Alembic metadata table.",
            )
        if current_heads == repo_heads:
            return DoctorCheck(
                check_id="migrations.current",
                status=DiagnosticLevel.OK,
                summary="Database migrations are current.",
            )
        return DoctorCheck(
            check_id="migrations.current",
            status=DiagnosticLevel.ERROR,
            summary=f"Database migrations are out of date. Current={sorted(current_heads)} Repo={sorted(repo_heads)}",
            remediation="Run `cd server && uv run alembic upgrade head`.",
        )

    async def _database_migration_heads(self, database_url: str) -> set[str]:
        engine = create_async_engine(database_url)
        try:
            async with engine.connect() as connection:
                result = await connection.execute(text("SELECT version_num FROM alembic_version"))
                return {str(row[0]) for row in result}
        finally:
            await engine.dispose()

    def _port_check(self, check_id: str, port: int | None) -> DoctorCheck:
        if port is None:
            return DoctorCheck(
                check_id=check_id,
                status=DiagnosticLevel.WARN,
                summary="Port metadata is missing.",
                remediation="Repair the install-state metadata or re-run setup.",
            )
        listening = self._is_port_open(port)
        return DoctorCheck(
            check_id=check_id,
            status=DiagnosticLevel.OK if listening else DiagnosticLevel.WARN,
            summary=(
                f"Port {port} is accepting TCP connections."
                if listening
                else f"Port {port} is not accepting TCP connections."
            ),
            remediation="Start the corresponding service or check for port conflicts." if not listening else None,
        )

    def _is_port_open(self, port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.5)
            return sock.connect_ex(("127.0.0.1", port)) == 0

    def _run_compose_if_present(self, repo_root: Path, argv: list[str], actions: list[str]) -> None:
        if shutil.which("docker") is None:
            actions.append("Docker CLI is unavailable; skipped managed service shutdown.")
            return
        result = self._command_runner(argv, cwd=repo_root)
        if result.returncode == 0:
            actions.append(f"Ran `{' '.join(argv)}`.")
        else:
            actions.append(
                f"Skipped `{' '.join(argv)}`: {result.stderr.strip() or result.stdout.strip() or 'command failed'}"
            )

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
