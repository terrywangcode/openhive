"""L4 — Sandbox container entrypoint integration tests.

Tests the sandbox API (create_app from sandbox_api.py) via FastAPI TestClient:
- healthz reports role="sandbox"
- Routes include /commands/ and /dev-tasks/
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from time import sleep
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from hive.container.sandbox_api import create_app
from hive.sandbox.local_command_service import SandboxLocalCommandService


def _mock_session_factory():
    """Return a mock session factory suitable for sandbox_api.create_app."""
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session.execute = AsyncMock(return_value=MagicMock())
    session.commit = AsyncMock()
    factory = MagicMock(return_value=session)
    return factory


class TestSandboxHealthz:
    """Sandbox container healthz endpoint."""

    def test_healthz_reports_sandbox_role(self):
        app = create_app(session_factory=_mock_session_factory())
        client = TestClient(app)

        response = client.get("/healthz")

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert body["role"] == "sandbox"


class TestSandboxRoutes:
    """Sandbox API includes expected route prefixes."""

    def test_sandbox_has_command_routes(self):
        app = create_app(session_factory=_mock_session_factory())
        routes = {r.path for r in app.routes}
        # /commands/ router should be included
        assert any("/commands" in r for r in routes), f"No /commands route in {routes}"

    def test_sandbox_has_dev_task_routes(self):
        app = create_app(session_factory=_mock_session_factory())
        routes = {r.path for r in app.routes}
        assert any("/dev-tasks" in r for r in routes), f"No /dev-tasks route in {routes}"

    def test_sandbox_executes_one_real_command_with_tmp_storage(self, tmp_path: Path):
        app = create_app(
            session_factory=_mock_session_factory(),
            command_service=SandboxLocalCommandService(commands_root=tmp_path / "commands"),
        )
        client = TestClient(app)

        created = client.post(
            "/commands",
            headers={"X-Project-Id": "proj_1"},
            json={
                "project_id": "proj_1",
                "command": ["python3", "--version"],
                "cwd": str(tmp_path),
                "network_mode": "disabled",
            },
        )

        assert created.status_code == 201
        payload = created.json()
        command_id = payload["command_id"]

        for _ in range(80):
            fetched = client.get(f"/commands/{command_id}", headers={"X-Project-Id": "proj_1"})
            assert fetched.status_code == 200
            payload = fetched.json()
            if payload["state"] == "completed":
                break
            sleep(0.05)
        else:
            raise AssertionError(f"Sandbox command {command_id} never completed: {payload}")

        assert payload["state"] == "completed"
        logs = client.get(f"/commands/{command_id}/logs", headers={"X-Project-Id": "proj_1"})
        assert logs.status_code == 200
        assert "Python" in logs.json()["stdout"]


def test_sandbox_entrypoint_imports_packages_shared_in_live_startup_layout():
    repo_root = Path(__file__).resolve().parents[3]
    server_root = repo_root / "server"
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)

    result = subprocess.run(
        [sys.executable, "-c", "import hive.container.sandbox_entrypoint"],
        cwd=server_root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_sandbox_entrypoint_resolves_container_image_app_root(tmp_path: Path):
    from hive.container.sandbox_entrypoint import _resolve_repo_root

    app_root = tmp_path / "app"
    module_path = app_root / "hive" / "container" / "sandbox_entrypoint.py"
    module_path.parent.mkdir(parents=True)
    module_path.write_text("", encoding="utf-8")
    (app_root / "packages").mkdir()

    assert _resolve_repo_root(module_path) == app_root


def test_sandbox_entrypoint_falls_back_to_runtime_storage_when_default_is_unusable(
    tmp_path: Path,
    monkeypatch,
):
    from hive.container.sandbox_entrypoint import _resolve_sandbox_storage_path

    configured = tmp_path / "not-a-directory"
    configured.write_text("blocked\n", encoding="utf-8")
    fallback = tmp_path / "runtime" / "sandbox" / "tasks"
    monkeypatch.delenv("HIVE_SANDBOX_TASKS_ROOT", raising=False)

    resolved = _resolve_sandbox_storage_path(
        configured=configured,
        env_key="HIVE_SANDBOX_TASKS_ROOT",
        local_fallback=fallback,
    )

    assert resolved == fallback
    assert fallback.is_dir()


def test_sandbox_entrypoint_materializes_codex_config_from_runtime_env(tmp_path: Path):
    from hive.container.sandbox_entrypoint import _materialize_codex_config

    config_path = _materialize_codex_config(
        home_dir=tmp_path,
        provider_id="club",
        provider_name="ai code club",
        base_url="https://claude-code.club/openai",
        wire_api="responses",
        env_key="OPENAI_API_KEY",
        requires_openai_auth=True,
    )

    assert config_path == tmp_path / ".codex" / "config.toml"
    assert config_path is not None
    text = config_path.read_text(encoding="utf-8")
    assert 'model_provider = "club"' in text
    assert "[model_providers.club]" in text
    assert 'base_url = "https://claude-code.club/openai"' in text
    assert 'env_key = "OPENAI_API_KEY"' in text
    assert "requires_openai_auth = true" in text


def test_sandbox_entrypoint_infers_codex_provider_defaults_from_qwen_model():
    from hive.container.sandbox_entrypoint import _infer_codex_provider_defaults

    assert _infer_codex_provider_defaults("qwen3-max") == (
        "qwen",
        "Qwen",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "QWEN_API_KEY",
        False,
    )


def test_sandbox_entrypoint_reads_provider_secret_from_settings():
    from types import SimpleNamespace

    from hive.container.sandbox_entrypoint import _provider_secret_from_settings

    settings = SimpleNamespace(qwen_api_key="sk-qwen-test")

    assert _provider_secret_from_settings(settings, "QWEN_API_KEY") == "sk-qwen-test"
    assert _provider_secret_from_settings(settings, "OPENAI_API_KEY") == ""
    assert _provider_secret_from_settings(settings, "UNKNOWN") == ""


def test_sandbox_entrypoint_bootstraps_source_local_codex_defaults(tmp_path: Path, monkeypatch):
    from hive.container.sandbox_entrypoint import _configure_source_local_codex_defaults

    repo_root = tmp_path / "repo"
    tasks_root = repo_root / ".runtime" / "sandbox" / "tasks"
    monkeypatch.setenv("HOME", str(tmp_path / "no-codex-home"))
    for key in (
        "HIVE_SANDBOX_CODEX_MODEL",
        "HIVE_SANDBOX_CODEX_PROVIDER_ID",
        "HIVE_SANDBOX_CODEX_PROVIDER_NAME",
        "HIVE_SANDBOX_CODEX_BASE_URL",
        "HIVE_SANDBOX_CODEX_ENV_KEY",
        "HIVE_SANDBOX_CODEX_REQUIRES_OPENAI_AUTH",
    ):
        monkeypatch.delenv(key, raising=False)

    resolved = _configure_source_local_codex_defaults(tasks_root=tasks_root, repo_root=repo_root)

    assert resolved == repo_root / ".runtime" / "sandbox" / "home"
    assert os.environ["HOME"] == str(resolved)
    assert os.environ["HIVE_SANDBOX_CODEX_PROVIDER_ID"] == "qwen"
    assert os.environ["HIVE_SANDBOX_CODEX_PROVIDER_NAME"] == "Qwen"
    assert os.environ["HIVE_SANDBOX_CODEX_BASE_URL"] == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert os.environ["HIVE_SANDBOX_CODEX_ENV_KEY"] == "QWEN_API_KEY"
    assert os.environ["HIVE_SANDBOX_CODEX_REQUIRES_OPENAI_AUTH"] == "false"


def test_sandbox_entrypoint_copies_operator_codex_config_for_source_local_runs(tmp_path: Path, monkeypatch):
    from hive.container.sandbox_entrypoint import _configure_source_local_codex_defaults

    operator_home = tmp_path / "operator-home"
    operator_codex_dir = operator_home / ".codex"
    operator_codex_dir.mkdir(parents=True)
    (operator_codex_dir / "config.toml").write_text(
        "\n".join(
            [
                'model = "gpt-5.4"',
                'model_provider = "club"',
                'preferred_auth_method = "apikey"',
                "",
                "[model_providers.club]",
                'name = "ai code club"',
                'base_url = "https://claude-code.club/openai"',
                'wire_api = "responses"',
                "requires_openai_auth = true",
                'api_key = "club-secret"',
                'env_key = "OPENAI_API_KEY"',
                "",
            ]
        ),
        encoding="utf-8",
    )
    (operator_codex_dir / "auth.json").write_text(
        json.dumps(
            {
                "OPENAI_API_KEY": "azure-secret",
                "ANTHROPIC_API_KEY": "anthropic-secret",
            },
            ensure_ascii=True,
        )
        + "\n",
        encoding="utf-8",
    )
    repo_root = tmp_path / "repo"
    tasks_root = repo_root / ".runtime" / "sandbox" / "tasks"
    monkeypatch.setenv("HOME", str(operator_home))
    for key in (
        "OPENAI_API_KEY",
        "HIVE_SANDBOX_CODEX_PROVIDER_ID",
        "HIVE_SANDBOX_CODEX_PROVIDER_NAME",
        "HIVE_SANDBOX_CODEX_BASE_URL",
        "HIVE_SANDBOX_CODEX_ENV_KEY",
        "HIVE_SANDBOX_CODEX_REQUIRES_OPENAI_AUTH",
        "HIVE_SANDBOX_CODEX_MODEL",
    ):
        monkeypatch.delenv(key, raising=False)

    resolved = _configure_source_local_codex_defaults(tasks_root=tasks_root, repo_root=repo_root)

    assert resolved == repo_root / ".runtime" / "sandbox" / "home"
    copied_config = resolved / ".codex" / "config.toml"
    copied_auth = resolved / ".codex" / "auth.json"
    copied_text = copied_config.read_text(encoding="utf-8")
    copied_auth_payload = json.loads(copied_auth.read_text(encoding="utf-8"))
    assert 'preferred_auth_method = "apikey"' in copied_text
    assert "requires_openai_auth = false" in copied_text
    assert copied_auth_payload["OPENAI_API_KEY"] == "club-secret"
    assert copied_auth_payload["ANTHROPIC_API_KEY"] == "anthropic-secret"
    assert os.environ["HOME"] == str(resolved)
    assert os.environ["HIVE_SANDBOX_CODEX_MODEL"] == "gpt-5.4"
    assert os.environ["HIVE_SANDBOX_CODEX_PROVIDER_ID"] == "club"
    assert os.environ["HIVE_SANDBOX_CODEX_PROVIDER_NAME"] == "ai code club"
    assert os.environ["HIVE_SANDBOX_CODEX_BASE_URL"] == "https://claude-code.club/openai"
    assert os.environ["HIVE_SANDBOX_CODEX_ENV_KEY"] == "OPENAI_API_KEY"
    assert os.environ["HIVE_SANDBOX_CODEX_REQUIRES_OPENAI_AUTH"] == "false"
    assert os.environ["OPENAI_API_KEY"] == "club-secret"


def test_sandbox_entrypoint_preserves_existing_codex_config(tmp_path: Path):
    from hive.container.sandbox_entrypoint import _materialize_codex_config

    config_dir = tmp_path / ".codex"
    config_dir.mkdir(parents=True)
    config_path = config_dir / "config.toml"
    config_path.write_text('model_provider = "existing"\n', encoding="utf-8")

    resolved = _materialize_codex_config(
        home_dir=tmp_path,
        provider_id="club",
        provider_name="ai code club",
        base_url="https://claude-code.club/openai",
        wire_api="responses",
        env_key="OPENAI_API_KEY",
        requires_openai_auth=True,
    )

    assert resolved == config_path
    assert config_path.read_text(encoding="utf-8") == 'model_provider = "existing"\n'


def test_sandbox_dockerfile_packages_shared_contracts():
    repo_root = Path(__file__).resolve().parents[3]
    dockerfile = repo_root / "Dockerfile.sandbox"

    assert "COPY packages ./packages" in dockerfile.read_text(encoding="utf-8")


def test_sandbox_dockerfile_installs_real_codex_cli():
    repo_root = Path(__file__).resolve().parents[3]
    dockerfile = repo_root / "Dockerfile.sandbox"
    text = dockerfile.read_text(encoding="utf-8")

    assert "apt-get install -y --no-install-recommends git" in text
    assert "FROM node:22-bookworm-slim AS codex-builder" in text
    assert 'npm install -g --include=optional "@openai/codex@${CODEX_CLI_VERSION}"' in text
    assert 'CODEX_NATIVE_ALIAS="@openai/codex-linux-x64"' in text
    assert 'CODEX_NATIVE_ALIAS="@openai/codex-linux-arm64"' in text
    assert '"${CODEX_NATIVE_ALIAS}@npm:${CODEX_NATIVE_PACKAGE}"' in text
    assert 'CODEX_GLOBAL_ROOT="$(npm root -g)"' in text
    assert "codex/node_modules/@openai" in text
    assert text.count("RUN codex --version") == 1
    assert "&& codex --version" in text
    assert "COPY --from=codex-builder /usr/local/bin/node /usr/local/bin/node" in text
    assert "ln -sf /usr/local/lib/node_modules/@openai/codex/bin/codex.js /usr/local/bin/codex" in text
