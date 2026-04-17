"""Installer state and request models for the preview-local lifecycle."""

from __future__ import annotations

import platform
import secrets
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class InstallerLanguage(StrEnum):
    """Supported installer UI languages."""

    ZH = "zh"
    EN = "en"
    JA = "ja"


class InstallMode(StrEnum):
    """Supported install ownership modes."""

    PREVIEW_LOCAL = "preview_local"
    DOCKER_QUICKSTART = "docker_quickstart"
    EXISTING_POSTGRES = "existing_postgres"
    REMOTE_POSTGRES = "remote_postgres"


class DatabaseMode(StrEnum):
    """Supported database ownership modes."""

    DOCKER_POSTGRES = "docker_postgres"
    EXISTING_POSTGRES = "existing_postgres"
    REMOTE_POSTGRES = "remote_postgres"


class InstallFeatures(BaseModel):
    """High-level readiness flags stored in install-state.json."""

    llm_configured: bool
    feishu_configured: bool


class InstallPorts(BaseModel):
    """Installer-managed service ports."""

    dashboard: int = Field(ge=1, le=65535)
    api: int = Field(ge=1, le=65535)
    postgres: int | None = Field(default=None, ge=1, le=65535)


class InstallPaths(BaseModel):
    """Important repo-relative paths tracked by the installer."""

    repo_root: str
    projects_dir: str
    backup_dir: str


class ManagedResources(BaseModel):
    """Resources destructive lifecycle commands are allowed to touch."""

    docker_services: list[str]
    docker_volumes: list[str]
    local_files: list[str]
    local_dirs: list[str]


class ExternalResources(BaseModel):
    """Dependencies OpenHive uses but must not destroy blindly."""

    postgres_managed_by_openhive: bool
    postgres_label: str | None


class Integrations(BaseModel):
    """Current integration choices without persisting raw secrets."""

    llm_provider: str | None
    feishu_enabled: bool


class InstallFingerprint(BaseModel):
    """Optional supportability metadata."""

    platform: str
    cli_generation: str


class InstallState(BaseModel):
    """Implementation-ready install-state.json contract."""

    model_config = ConfigDict(extra="allow")

    version: int = 1
    installed: bool
    ui_language: InstallerLanguage
    install_mode: InstallMode
    database_mode: DatabaseMode
    created_at: str
    updated_at: str
    app_env_file: str
    dashboard_url: str
    api_url: str
    features: InstallFeatures
    ports: InstallPorts
    paths: InstallPaths
    managed_resources: ManagedResources
    external_resources: ExternalResources
    integrations: Integrations
    install_fingerprint: InstallFingerprint | None = None


class SetupOptions(BaseModel):
    """Operator-provided setup options for the preview-local flow."""

    repo_root: Path
    ui_language: InstallerLanguage = InstallerLanguage.EN
    dashboard_port: int = Field(default=3000, ge=1, le=65535)
    api_port: int = Field(default=8080, ge=1, le=65535)
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    admin_username: str = "admin"
    admin_password: str = Field(min_length=1)
    admin_feishu_user_id: str = ""
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    deepseek_api_key: str = ""
    qwen_api_key: str = ""
    feishu_app_id: str = ""
    feishu_app_secret: str = ""
    feishu_verification_token: str = ""
    feishu_encrypt_key: str = ""
    dashboard_base_url: str | None = None
    api_base_url: str | None = None
    db_password: str | None = None
    dashboard_session_secret: str | None = None
    hive_internal_secret: str | None = None
    hive_workspace: str = "server"
    hive_max_active_agents: int = 20
    hive_agent_idle_timeout: int = 900
    skip_postgres_start: bool = False
    skip_migrate: bool = False


class SetupResult(BaseModel):
    """Setup completion payload for CLI rendering and tests."""

    install_state: InstallState
    next_steps: list[str]
    warnings: list[str]


class ConfigCategory(StrEnum):
    """Editable installer config categories."""

    LANGUAGE = "language"
    ADMIN = "admin"
    PORTS = "ports"
    DATABASE = "database"
    LLM = "llm"
    FEISHU = "feishu"
    RUNTIME = "runtime"
    DASHBOARD = "dashboard"


class ConfigOptions(BaseModel):
    """Partial config mutation request for an existing installation."""

    repo_root: Path
    category: ConfigCategory
    ui_language: InstallerLanguage | None = None
    admin_username: str | None = None
    admin_password: str | None = None
    admin_feishu_user_id: str | None = None
    dashboard_port: int | None = Field(default=None, ge=1, le=65535)
    api_port: int | None = Field(default=None, ge=1, le=65535)
    postgres_port: int | None = Field(default=None, ge=1, le=65535)
    db_password: str | None = None
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    deepseek_api_key: str | None = None
    qwen_api_key: str | None = None
    feishu_app_id: str | None = None
    feishu_app_secret: str | None = None
    feishu_verification_token: str | None = None
    feishu_encrypt_key: str | None = None
    hive_workspace: str | None = None
    hive_max_active_agents: int | None = None
    hive_agent_idle_timeout: int | None = None
    hive_internal_secret: str | None = None
    dashboard_base_url: str | None = None
    dashboard_session_secret: str | None = None
    assume_yes: bool = False
    dry_run: bool = False


class ReconfigureOptions(BaseModel):
    """Full-setup replay request for an existing installation."""

    repo_root: Path
    ui_language: InstallerLanguage | None = None
    dashboard_port: int | None = Field(default=None, ge=1, le=65535)
    api_port: int | None = Field(default=None, ge=1, le=65535)
    postgres_port: int | None = Field(default=None, ge=1, le=65535)
    admin_username: str | None = None
    admin_password: str | None = None
    admin_feishu_user_id: str | None = None
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    deepseek_api_key: str | None = None
    qwen_api_key: str | None = None
    feishu_app_id: str | None = None
    feishu_app_secret: str | None = None
    feishu_verification_token: str | None = None
    feishu_encrypt_key: str | None = None
    dashboard_base_url: str | None = None
    api_base_url: str | None = None
    db_password: str | None = None
    dashboard_session_secret: str | None = None
    hive_internal_secret: str | None = None
    hive_workspace: str | None = None
    hive_max_active_agents: int | None = None
    hive_agent_idle_timeout: int | None = None
    assume_yes: bool = False
    dry_run: bool = False
    skip_postgres_start: bool = False
    skip_migrate: bool = False


class BackupRecord(BaseModel):
    """One backup artifact created before a risky mutation."""

    source: str
    backup: str


class ConfigResult(BaseModel):
    """Config mutation summary returned to the CLI and tests."""

    install_state: InstallState
    backups: list[BackupRecord]
    changed_fields: list[str]
    diff_lines: list[str] = Field(default_factory=list)
    applied: bool = True


class DiagnosticLevel(StrEnum):
    """Severity/status used by installer diagnostics."""

    OK = "ok"
    WARN = "warn"
    ERROR = "error"


class StatusReadiness(BaseModel):
    """Read-only readiness snapshot for core preview-local surfaces."""

    postgres: bool
    api: bool
    dashboard: bool


class StatusConfigSummary(BaseModel):
    """High-level config state without leaking raw secrets."""

    llm_configured: bool
    feishu_configured: bool
    language: InstallerLanguage | str


class StatusResult(BaseModel):
    """Human-readable installer status payload."""

    installed: bool
    install_mode: str
    database_mode: str
    dashboard_url: str | None
    api_url: str | None
    ports: dict[str, int | None]
    readiness: StatusReadiness
    config: StatusConfigSummary
    warnings: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)


class DoctorCheck(BaseModel):
    """One support-oriented doctor check."""

    check_id: str
    status: DiagnosticLevel
    summary: str
    remediation: str | None = None


class DoctorResult(BaseModel):
    """Installer doctor output for support and troubleshooting."""

    checks: list[DoctorCheck]

    @property
    def has_errors(self) -> bool:
        return any(check.status == DiagnosticLevel.ERROR for check in self.checks)


class LifecycleResult(BaseModel):
    """Summary for update, uninstall, and purge installer commands."""

    backups: list[BackupRecord]
    actions: list[str]
    warnings: list[str] = Field(default_factory=list)
    install_state: InstallState | None = None


def utc_now_iso() -> str:
    """Return a UTC ISO-8601 timestamp with a stable Z suffix."""

    return datetime.now(tz=UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def generate_secret(*, length_bytes: int = 24) -> str:
    """Generate a URL-safe secret for managed local preview config."""

    return secrets.token_urlsafe(length_bytes)


def infer_primary_llm_provider(options: SetupOptions) -> str | None:
    """Pick the first configured LLM provider for summary state."""

    for provider, value in (
        ("anthropic", options.anthropic_api_key),
        ("openai", options.openai_api_key),
        ("deepseek", options.deepseek_api_key),
        ("qwen", options.qwen_api_key),
    ):
        if value.strip():
            return provider
    return None


def build_preview_local_install_state(
    options: SetupOptions,
    *,
    created_at: str | None = None,
) -> InstallState:
    """Build the canonical preview-local install-state model."""

    timestamp = created_at or utc_now_iso()
    dashboard_url = options.dashboard_base_url or f"http://localhost:{options.dashboard_port}"
    api_url = options.api_base_url or f"http://localhost:{options.api_port}"
    llm_provider = infer_primary_llm_provider(options)
    feishu_configured = any(
        value.strip()
        for value in (
            options.feishu_app_id,
            options.feishu_app_secret,
            options.feishu_verification_token,
            options.feishu_encrypt_key,
        )
    )
    return InstallState(
        installed=True,
        ui_language=options.ui_language,
        install_mode=InstallMode.PREVIEW_LOCAL,
        database_mode=DatabaseMode.DOCKER_POSTGRES,
        created_at=timestamp,
        updated_at=timestamp,
        app_env_file=".env",
        dashboard_url=dashboard_url,
        api_url=api_url,
        features=InstallFeatures(
            llm_configured=llm_provider is not None,
            feishu_configured=feishu_configured,
        ),
        ports=InstallPorts(
            dashboard=options.dashboard_port,
            api=options.api_port,
            postgres=options.postgres_port,
        ),
        paths=InstallPaths(
            repo_root=".",
            projects_dir=".runtime/projects",
            backup_dir=".openhive/backups",
        ),
        managed_resources=ManagedResources(
            docker_services=["postgres"],
            docker_volumes=["pgdata"],
            local_files=[".env", ".openhive/install-state.json"],
            local_dirs=[".openhive/backups"],
        ),
        external_resources=ExternalResources(
            postgres_managed_by_openhive=True,
            postgres_label="local_docker",
        ),
        integrations=Integrations(
            llm_provider=llm_provider,
            feishu_enabled=feishu_configured,
        ),
        install_fingerprint=InstallFingerprint(
            platform=platform.system().lower(),
            cli_generation="installer-v1",
        ),
    )
