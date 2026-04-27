"""HTTP entrypoint for sandbox containers."""

# ruff: noqa: E402

from __future__ import annotations

import json
import os
import shutil
import sys
import tomllib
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

from hive.runtime_workspace import load_repo_env

load_repo_env(_REPO_ROOT_PATH)

from hive.agent.providers import MODEL_REGISTRY
from hive.config import get_settings
from hive.container.dev_task_runtime import SandboxTaskRuntime
from hive.container.dev_task_workspace import DevTaskWorkspaceManager
from hive.container.gateway_relay_client import GatewayRelayClient
from hive.container.sandbox_api import WorkspaceApplyRelayConfig, create_app
from hive.sandbox.backends.local import LocalSandboxBackend
from hive.sandbox.local_command_service import SandboxLocalCommandService
from hive.sandbox.service import SandboxCommandService

_DEFAULT_LOCAL_SANDBOX_HOME = Path(_REPO_ROOT) / ".runtime" / "sandbox" / "home"
_DEFAULT_LOCAL_TASKS_ROOT = Path(_REPO_ROOT) / ".runtime" / "sandbox" / "tasks"
_PROVIDER_ENV_KEYS: dict[str, str] = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "qwen": "QWEN_API_KEY",
}
_SETTINGS_SECRET_FIELDS: dict[str, str] = {
    "ANTHROPIC_API_KEY": "anthropic_api_key",
    "OPENAI_API_KEY": "openai_api_key",
    "DEEPSEEK_API_KEY": "deepseek_api_key",
    "QWEN_API_KEY": "qwen_api_key",
}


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


def _materialize_codex_config(
    *,
    home_dir: Path,
    provider_id: str,
    provider_name: str,
    base_url: str,
    wire_api: str,
    env_key: str,
    requires_openai_auth: bool,
) -> Path | None:
    """Create a minimal Codex config when runtime env supplies provider details."""
    normalized_provider_id = provider_id.strip()
    normalized_base_url = base_url.strip()
    if not normalized_provider_id or not normalized_base_url:
        return None

    codex_dir = home_dir / ".codex"
    config_path = codex_dir / "config.toml"
    if config_path.exists():
        return config_path

    codex_dir.mkdir(parents=True, exist_ok=True)
    display_name = provider_name.strip() or normalized_provider_id
    normalized_wire_api = wire_api.strip() or "responses"
    normalized_env_key = env_key.strip().upper() or "OPENAI_API_KEY"
    config_path.write_text(
        "\n".join(
            [
                f'model_provider = "{normalized_provider_id}"',
                "",
                f"[model_providers.{normalized_provider_id}]",
                f'name = "{display_name}"',
                f'base_url = "{normalized_base_url}"',
                f'wire_api = "{normalized_wire_api}"',
                f"requires_openai_auth = {'true' if requires_openai_auth else 'false'}",
                f'env_key = "{normalized_env_key}"',
                "",
            ]
        ),
        encoding="utf-8",
        )
    return config_path


def _infer_codex_provider_defaults(model: str) -> tuple[str, str, str, str, bool] | None:
    """Infer a local Codex provider bootstrap from the configured model when possible."""
    info = MODEL_REGISTRY.get(model)
    provider_id = info.get("provider") if isinstance(info, dict) else None
    base_url = info.get("base_url") if isinstance(info, dict) else None
    if not isinstance(provider_id, str) or not provider_id:
        return None
    if not isinstance(base_url, str) or not base_url:
        return None
    env_key = _PROVIDER_ENV_KEYS.get(provider_id)
    if not env_key:
        return None
    return (
        provider_id,
        provider_id.replace("_", " ").title(),
        base_url,
        env_key,
        False,
    )


def _configure_source_local_codex_defaults(*, tasks_root: Path, repo_root: Path) -> Path | None:
    """Isolate source-local sandbox Codex runs from the operator's global home/config."""
    if tasks_root != (repo_root / ".runtime" / "sandbox" / "tasks"):
        return None

    operator_home = Path(os.environ.get("HOME", "")).expanduser()
    codex_home = repo_root / ".runtime" / "sandbox" / "home"
    codex_home.mkdir(parents=True, exist_ok=True)
    os.environ["HOME"] = str(codex_home)
    copied_config = _copy_operator_codex_config(
        operator_home=operator_home,
        sandbox_home=codex_home,
    )
    if copied_config is not None:
        _seed_source_local_codex_env_from_config(copied_config)
        return codex_home

    has_explicit_provider_bootstrap = any(
        os.getenv(key)
        for key in (
            "HIVE_SANDBOX_CODEX_PROVIDER_ID",
            "HIVE_SANDBOX_CODEX_PROVIDER_NAME",
            "HIVE_SANDBOX_CODEX_BASE_URL",
            "HIVE_SANDBOX_CODEX_ENV_KEY",
            "HIVE_SANDBOX_CODEX_REQUIRES_OPENAI_AUTH",
        )
    )
    inferred = None if has_explicit_provider_bootstrap else _infer_codex_provider_defaults(
        os.getenv("HIVE_SANDBOX_CODEX_MODEL", "qwen3-max")
    )
    if inferred is None:
        return codex_home

    provider_id, provider_name, base_url, env_key, requires_openai_auth = inferred
    os.environ.setdefault("HIVE_SANDBOX_CODEX_PROVIDER_ID", provider_id)
    os.environ.setdefault("HIVE_SANDBOX_CODEX_PROVIDER_NAME", provider_name)
    os.environ.setdefault("HIVE_SANDBOX_CODEX_BASE_URL", base_url)
    os.environ.setdefault("HIVE_SANDBOX_CODEX_ENV_KEY", env_key)
    os.environ.setdefault(
        "HIVE_SANDBOX_CODEX_REQUIRES_OPENAI_AUTH",
        "true" if requires_openai_auth else "false",
    )
    return codex_home


def _copy_operator_codex_config(*, operator_home: Path, sandbox_home: Path) -> Path | None:
    """Seed source-local sandbox HOME from the operator's Codex config when available."""
    if not operator_home:
        return None
    source_dir = (operator_home / ".codex").resolve()
    source_config = source_dir / "config.toml"
    if not source_config.exists():
        return None

    target_dir = sandbox_home / ".codex"
    target_dir.mkdir(parents=True, exist_ok=True)
    target_config = target_dir / "config.toml"
    shutil.copy2(source_config, target_config)
    _prefer_api_key_auth_in_sandbox_copy(target_config)
    selected_provider = _read_selected_codex_provider(target_config)
    source_auth = source_dir / "auth.json"
    if source_auth.exists():
        _copy_operator_codex_auth(
            source_auth=source_auth,
            target_auth=(target_dir / "auth.json"),
            selected_provider=selected_provider,
        )
    return target_config


def _copy_operator_codex_auth(
    *,
    source_auth: Path,
    target_auth: Path,
    selected_provider: dict[str, str | bool] | None,
) -> None:
    """Copy auth.json while ensuring the selected provider env key matches the copied config."""
    try:
        payload = json.loads(source_auth.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        shutil.copy2(source_auth, target_auth)
        return
    if not isinstance(payload, dict):
        shutil.copy2(source_auth, target_auth)
        return

    normalized = {str(key): value for key, value in payload.items()}
    env_key = selected_provider.get("env_key") if isinstance(selected_provider, dict) else None
    api_key = selected_provider.get("api_key") if isinstance(selected_provider, dict) else None
    if isinstance(env_key, str) and env_key and isinstance(api_key, str) and api_key:
        normalized[env_key] = api_key

    target_auth.write_text(
        json.dumps(normalized, ensure_ascii=True, indent=2) + "\n",
        encoding="utf-8",
    )


def _read_codex_default_model(config_path: Path) -> str | None:
    """Read the top-level Codex default model from config.toml when present."""
    try:
        payload = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    model = payload.get("model")
    return model if isinstance(model, str) and model.strip() else None


def _read_selected_codex_provider(config_path: Path) -> dict[str, str | bool] | None:
    """Read the selected provider metadata from config.toml when present."""
    try:
        payload = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None

    provider_id = payload.get("model_provider")
    providers = payload.get("model_providers")
    if not isinstance(provider_id, str) or not provider_id.strip():
        return None
    if not isinstance(providers, dict):
        return None
    provider_payload = providers.get(provider_id)
    if not isinstance(provider_payload, dict):
        return None

    result: dict[str, str | bool] = {"provider_id": provider_id.strip()}
    model = payload.get("model")
    if isinstance(model, str) and model.strip():
        result["model"] = model.strip()
    name = provider_payload.get("name")
    if isinstance(name, str) and name.strip():
        result["provider_name"] = name.strip()
    base_url = provider_payload.get("base_url")
    if isinstance(base_url, str) and base_url.strip():
        result["base_url"] = base_url.strip()
    env_key = provider_payload.get("env_key")
    if isinstance(env_key, str) and env_key.strip():
        result["env_key"] = env_key.strip().upper()
    api_key = provider_payload.get("api_key")
    if isinstance(api_key, str) and api_key.strip():
        result["api_key"] = api_key.strip()
    requires_openai_auth = provider_payload.get("requires_openai_auth")
    if isinstance(requires_openai_auth, bool):
        result["requires_openai_auth"] = requires_openai_auth
    return result


def _seed_source_local_codex_env_from_config(config_path: Path) -> None:
    """Expose selected provider details from the copied Codex config to sandbox settings."""
    selected = _read_selected_codex_provider(config_path)
    if not selected:
        copied_model = _read_codex_default_model(config_path)
        if copied_model:
            os.environ.setdefault("HIVE_SANDBOX_CODEX_MODEL", copied_model)
        return

    copied_model = selected.get("model")
    if isinstance(copied_model, str) and copied_model:
        os.environ.setdefault("HIVE_SANDBOX_CODEX_MODEL", copied_model)
    provider_id = selected.get("provider_id")
    if isinstance(provider_id, str) and provider_id:
        os.environ.setdefault("HIVE_SANDBOX_CODEX_PROVIDER_ID", provider_id)
    provider_name = selected.get("provider_name")
    if isinstance(provider_name, str) and provider_name:
        os.environ.setdefault("HIVE_SANDBOX_CODEX_PROVIDER_NAME", provider_name)
    base_url = selected.get("base_url")
    if isinstance(base_url, str) and base_url:
        os.environ.setdefault("HIVE_SANDBOX_CODEX_BASE_URL", base_url)
    env_key = selected.get("env_key")
    if isinstance(env_key, str) and env_key:
        os.environ.setdefault("HIVE_SANDBOX_CODEX_ENV_KEY", env_key)
        api_key = selected.get("api_key")
        if isinstance(api_key, str) and api_key:
            os.environ.setdefault(env_key, api_key)
    requires_openai_auth = selected.get("requires_openai_auth")
    if isinstance(requires_openai_auth, bool):
        os.environ.setdefault(
            "HIVE_SANDBOX_CODEX_REQUIRES_OPENAI_AUTH",
            "true" if requires_openai_auth else "false",
        )


def _prefer_api_key_auth_in_sandbox_copy(config_path: Path) -> None:
    """Prefer API-key auth in sandbox copies when the operator config explicitly requests it."""
    try:
        original = config_path.read_text(encoding="utf-8")
        payload = tomllib.loads(original)
    except (OSError, tomllib.TOMLDecodeError):
        return

    preferred_auth = payload.get("preferred_auth_method")
    provider_id = payload.get("model_provider")
    providers = payload.get("model_providers")
    if preferred_auth != "apikey" or not isinstance(provider_id, str) or not provider_id.strip():
        return
    if not isinstance(providers, dict):
        return
    provider_payload = providers.get(provider_id)
    if not isinstance(provider_payload, dict):
        return

    has_api_key_path = any(
        isinstance(provider_payload.get(key), str) and provider_payload.get(key, "").strip()
        for key in ("api_key", "env_key")
    )
    if not has_api_key_path:
        return

    section_header = f"[model_providers.{provider_id}]"
    updated_lines: list[str] = []
    in_target_section = False
    inserted = False

    for line in original.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_target_section and not inserted:
                updated_lines.append("requires_openai_auth = false")
                inserted = True
            in_target_section = stripped == section_header
        if in_target_section and stripped.startswith("requires_openai_auth"):
            line = "requires_openai_auth = false"
            inserted = True
        updated_lines.append(line)

    if in_target_section and not inserted:
        updated_lines.append("requires_openai_auth = false")

    updated = "\n".join(updated_lines) + ("\n" if original.endswith("\n") else "")
    if updated != original:
        config_path.write_text(updated, encoding="utf-8")


def _provider_secret_from_settings(settings, env_key: str) -> str:
    field_name = _SETTINGS_SECRET_FIELDS.get(env_key.strip().upper())
    if not field_name:
        return ""
    value = getattr(settings, field_name, "")
    return value if isinstance(value, str) else ""


tasks_root = _resolve_sandbox_storage_path(
    configured=Path(os.environ.get("HIVE_SANDBOX_TASKS_ROOT", "/sandbox/tasks")),
    env_key="HIVE_SANDBOX_TASKS_ROOT",
    local_fallback=_DEFAULT_LOCAL_TASKS_ROOT,
)
source_local_codex_home = _configure_source_local_codex_defaults(tasks_root=tasks_root, repo_root=_REPO_ROOT_PATH)
settings = get_settings()
effective_codex_auth_mode = settings.hive_sandbox_codex_auth_mode
effective_codex_env_allowlist = settings.hive_sandbox_codex_env_allowlist
if effective_codex_auth_mode == "env":
    for env_key in effective_codex_env_allowlist:
        secret_value = _provider_secret_from_settings(settings, env_key)
        if secret_value:
            os.environ.setdefault(env_key, secret_value)
elif source_local_codex_home is not None and not os.getenv("HIVE_SANDBOX_CODEX_AUTH_MODE"):
    inferred_env_key = settings.hive_sandbox_codex_env_key.strip().upper()
    secret_value = _provider_secret_from_settings(settings, inferred_env_key)
    if inferred_env_key and secret_value:
        effective_codex_auth_mode = "env"
        effective_codex_env_allowlist = (inferred_env_key,)
        os.environ.setdefault(inferred_env_key, secret_value)
_materialize_codex_config(
    home_dir=Path(os.environ.get("HOME", "/tmp")),
    provider_id=settings.hive_sandbox_codex_provider_id,
    provider_name=settings.hive_sandbox_codex_provider_name,
    base_url=settings.hive_sandbox_codex_base_url,
    wire_api=settings.hive_sandbox_codex_wire_api,
    env_key=settings.hive_sandbox_codex_env_key,
    requires_openai_auth=settings.hive_sandbox_codex_requires_openai_auth,
)
engine = create_async_engine(settings.database_url, echo=False)
session_factory = async_sessionmaker(engine, expire_on_commit=False)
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
        codex_auth_mode=effective_codex_auth_mode,
        codex_auth_env_allowlist=effective_codex_env_allowlist,
        codex_model=settings.hive_sandbox_codex_model,
        codex_sandbox_mode=settings.hive_sandbox_codex_sandbox_mode,
    )
)

app = create_app(
    session_factory=session_factory,
    task_runtime=task_runtime,
    command_service=command_service,
    workspace_manager=workspace_manager,
    sandbox_coding_backend=settings.hive_sandbox_coding_backend,
    workspace_apply_relay_config=WorkspaceApplyRelayConfig(
        url=settings.hive_sandbox_workspace_apply_relay_url,
        token=settings.hive_sandbox_workspace_apply_relay_token,
    ),
)
