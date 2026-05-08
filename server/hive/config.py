"""Hive platform configuration via Pydantic Settings + project YAML loader."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings

from hive.errors import ConfigError, NotFoundError
from hive.runtime_workspace import default_projects_root, resolve_runtime_database_url, resolve_runtime_path


class HiveSettings(BaseSettings):
    """Platform-level settings loaded from environment variables."""

    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://hive:password@localhost:5432/hive",
        alias="DATABASE_URL",
    )

    # LLM API keys (proxied via CredentialProxy — agents never hold these directly)
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    deepseek_api_key: str = Field(default="", alias="DEEPSEEK_API_KEY")
    qwen_api_key: str = Field(default="", alias="QWEN_API_KEY")

    # Feishu
    feishu_app_id: str = Field(default="", alias="FEISHU_APP_ID")
    feishu_app_secret: str = Field(default="", alias="FEISHU_APP_SECRET")
    feishu_verification_token: str = Field(default="", alias="FEISHU_VERIFICATION_TOKEN")
    feishu_encrypt_key: str = Field(default="", alias="FEISHU_ENCRYPT_KEY")

    # Telegram
    telegram_bot_token: str = Field(default="", alias="TELEGRAM_BOT_TOKEN")
    telegram_webhook_secret: str = Field(default="", alias="TELEGRAM_WEBHOOK_SECRET")
    telegram_api_base_url: str = Field(default="https://api.telegram.org", alias="TELEGRAM_API_BASE_URL")

    # DingTalk
    dingtalk_client_id: str = Field(default="", alias="DINGTALK_CLIENT_ID")
    dingtalk_client_secret: str = Field(default="", alias="DINGTALK_CLIENT_SECRET")
    dingtalk_webhook_cache_ttl_seconds: int = Field(default=900, alias="DINGTALK_WEBHOOK_CACHE_TTL_SECONDS")
    dingtalk_require_mention: bool = Field(default=False, alias="DINGTALK_REQUIRE_MENTION")

    # Hive runtime
    hive_workspace: Path = Field(default=Path("/data/hive"), alias="HIVE_WORKSPACE")
    hive_max_active_agents: int = Field(default=20, alias="HIVE_MAX_ACTIVE_AGENTS")
    hive_agent_idle_timeout: int = Field(default=900, alias="HIVE_AGENT_IDLE_TIMEOUT")
    hive_pool_backend: Literal["local", "container"] = Field(default="local", alias="HIVE_POOL_BACKEND")
    hive_container_runtime_backend: Literal["local_subprocess", "kubernetes"] = Field(
        default="local_subprocess",
        alias="HIVE_CONTAINER_RUNTIME_BACKEND",
    )
    hive_deployment_backend: Literal["none", "docker", "kubernetes"] = Field(
        default="none",
        alias="HIVE_DEPLOYMENT_BACKEND",
    )
    hive_pool_controller_id: str = Field(default="", alias="HIVE_POOL_CONTROLLER_ID")
    hive_agent_runtime_gateway_url: str = Field(default="", alias="HIVE_AGENT_RUNTIME_GATEWAY_URL")
    hive_agent_runtime_image: str = Field(default="openhive-agent:dev", alias="HIVE_AGENT_RUNTIME_IMAGE")
    hive_k8s_agent_namespace: str = Field(default="hive-agents", alias="HIVE_K8S_AGENT_NAMESPACE")
    hive_pipeline_image: str = Field(default="openhive-sandbox:dev", alias="HIVE_PIPELINE_IMAGE")
    hive_k8s_pipeline_namespace: str = Field(default="hive-sandbox", alias="HIVE_K8S_PIPELINE_NAMESPACE")
    hive_sandbox_coding_backend: Literal["codex_cli", "relay_helper", "deterministic_proof"] = Field(
        default="codex_cli",
        alias="HIVE_SANDBOX_CODING_BACKEND",
    )
    hive_sandbox_codex_auth_mode: Literal["scrubbed", "env"] = Field(
        default="scrubbed",
        alias="HIVE_SANDBOX_CODEX_AUTH_MODE",
    )
    hive_sandbox_codex_env_allowlist_raw: str = Field(
        default="",
        alias="HIVE_SANDBOX_CODEX_ENV_ALLOWLIST",
    )
    hive_sandbox_codex_model: str = Field(
        default="qwen3-max",
        alias="HIVE_SANDBOX_CODEX_MODEL",
    )
    hive_sandbox_codex_sandbox_mode: Literal["read-only", "workspace-write", "danger-full-access"] = Field(
        default="workspace-write",
        alias="HIVE_SANDBOX_CODEX_SANDBOX_MODE",
    )
    hive_sandbox_codex_provider_id: str = Field(
        default="",
        alias="HIVE_SANDBOX_CODEX_PROVIDER_ID",
    )
    hive_sandbox_codex_provider_name: str = Field(
        default="",
        alias="HIVE_SANDBOX_CODEX_PROVIDER_NAME",
    )
    hive_sandbox_codex_base_url: str = Field(
        default="",
        alias="HIVE_SANDBOX_CODEX_BASE_URL",
    )
    hive_sandbox_codex_wire_api: str = Field(
        default="responses",
        alias="HIVE_SANDBOX_CODEX_WIRE_API",
    )
    hive_sandbox_codex_env_key: str = Field(
        default="OPENAI_API_KEY",
        alias="HIVE_SANDBOX_CODEX_ENV_KEY",
    )
    hive_sandbox_codex_requires_openai_auth: bool = Field(
        default=True,
        alias="HIVE_SANDBOX_CODEX_REQUIRES_OPENAI_AUTH",
    )
    hive_sandbox_workspace_apply_relay_url: str = Field(
        default="",
        alias="HIVE_SANDBOX_WORKSPACE_APPLY_RELAY_URL",
    )
    hive_sandbox_workspace_apply_relay_token: str = Field(
        default="",
        alias="HIVE_SANDBOX_WORKSPACE_APPLY_RELAY_TOKEN",
    )
    hive_sandbox_tasks_root: Path = Field(default=Path("/sandbox/tasks"), alias="HIVE_SANDBOX_TASKS_ROOT")
    hive_sandbox_commands_root: Path = Field(default=Path("/sandbox/commands"), alias="HIVE_SANDBOX_COMMANDS_ROOT")
    hive_community_marketplace_url: str | None = Field(
        default=None,
        alias="HIVE_COMMUNITY_MARKETPLACE_URL",
    )
    hive_private_marketplace_url: str | None = Field(
        default=None,
        alias="HIVE_PRIVATE_MARKETPLACE_URL",
    )

    # Bootstrap admin (created on first boot if not exists)
    hive_admin_username: str = Field(default="admin", alias="HIVE_ADMIN_USERNAME")
    hive_admin_password: str = Field(default="", alias="HIVE_ADMIN_PASSWORD")
    hive_admin_feishu_user_id: str = Field(default="", alias="HIVE_ADMIN_FEISHU_USER_ID")

    # Dashboard
    dashboard_session_secret: str = Field(
        default="change-me-in-production",
        alias="DASHBOARD_SESSION_SECRET",
    )
    dashboard_base_url: str = Field(
        default="http://localhost:3000",
        alias="DASHBOARD_BASE_URL",
    )
    gateway_internal_secret: str = Field(
        default="dev-task-internal-secret",
        alias="HIVE_INTERNAL_SECRET",
    )
    hive_strict_startup: bool = Field(default=False, alias="HIVE_STRICT_STARTUP")
    hive_enable_channel_ws_startup: bool = Field(default=True, alias="HIVE_ENABLE_CHANNEL_WS_STARTUP")
    hive_startup_migration_mode: Literal["apply", "check"] = Field(
        default="apply",
        alias="HIVE_STARTUP_MIGRATION_MODE",
    )
    hive_metadata_create_on_startup: bool = Field(
        default=True,
        alias="HIVE_METADATA_CREATE_ON_STARTUP",
    )

    # Rate limiting
    rate_limit_api_per_user: int = Field(default=60, alias="RATE_LIMIT_API_PER_USER")
    rate_limit_bot_per_user: int = Field(default=10, alias="RATE_LIMIT_BOT_PER_USER")
    rate_limit_bot_per_group: int = Field(default=30, alias="RATE_LIMIT_BOT_PER_GROUP")

    model_config = {
        "populate_by_name": True,
        "extra": "ignore",
        # Search for .env in CWD, then one level up (repo root when running from server/)
        "env_file": (".env", "../.env"),
        "env_file_encoding": "utf-8",
    }

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        return resolve_runtime_database_url(str(value or ""))

    @property
    def hive_sandbox_codex_env_allowlist(self) -> tuple[str, ...]:
        return tuple(
            item.strip().upper() for item in self.hive_sandbox_codex_env_allowlist_raw.split(",") if item.strip()
        )


def load_project_config(project_id: str, workspace: Path | None = None) -> dict:
    """Load and parse a project's config.yaml.

    Raises:
        NotFoundError: if the config file does not exist.
        ConfigError: if the YAML is invalid.
    """
    base = workspace or default_projects_root()
    config_path = resolve_runtime_path(base / project_id / "config.yaml", projects_root=base)
    if not config_path.exists():
        raise NotFoundError(f"Project config not found: {config_path}")
    try:
        with config_path.open(encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {config_path}: {exc}") from exc


def load_group_config(project_id: str, group_id: str, workspace: Path | None = None) -> dict:
    """Load and parse a Scout group's config.yaml.

    Raises:
        NotFoundError: if the config file does not exist.
        ConfigError: if the YAML is invalid.
    """
    base = workspace or default_projects_root()
    config_path = resolve_runtime_path(base / project_id / "groups" / group_id / "config.yaml", projects_root=base)
    if not config_path.exists():
        raise NotFoundError(f"Group config not found: {config_path}")
    try:
        with config_path.open(encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {config_path}: {exc}") from exc


# Module-level singleton — lazy init so tests can override env vars
_settings: HiveSettings | None = None


def get_settings() -> HiveSettings:
    global _settings
    if _settings is None:
        _settings = HiveSettings()
    return _settings
