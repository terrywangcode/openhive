from __future__ import annotations

import json
import subprocess
from pathlib import Path
from urllib.parse import quote_plus

import pytest

from hive.installer.cli import _build_parser, main
from hive.installer.envfile import EnvDocument
from hive.installer.errors import InstallerError
from hive.installer.models import SetupOptions
from hive.installer.service import InstallerService


def _make_repo(tmp_path: Path) -> Path:
    (tmp_path / "server").mkdir()
    (tmp_path / "web").mkdir()
    return tmp_path


def _runner(argv: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    if argv[:3] == ["docker", "compose", "ps"]:
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
    if argv[:4] == ["docker", "compose", "up", "-d"]:
        return subprocess.CompletedProcess(argv, 0, stdout="postgres", stderr="")
    raise AssertionError(f"Unexpected command: {argv} in {cwd}")


def test_setup_writes_env_and_install_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo_root = _make_repo(tmp_path)
    service = InstallerService(command_runner=_runner)
    monkeypatch.setattr(service, "_wait_for_postgres", lambda *_args, **_kwargs: _async_noop())
    monkeypatch.setattr(service, "_run_migrations", lambda *_args, **_kwargs: None)

    result = service.setup(
        SetupOptions(
            repo_root=repo_root,
            admin_password="change-me-now",
            anthropic_api_key="sk-ant-test",
        )
    )

    env_text = (repo_root / ".env").read_text(encoding="utf-8")
    assert "HIVE_ADMIN_PASSWORD=change-me-now" in env_text
    assert "ANTHROPIC_API_KEY=sk-ant-test" in env_text
    assert "OPENHIVE_INSTALL_MANAGED=true" in env_text

    install_state = json.loads((repo_root / ".openhive" / "install-state.json").read_text(encoding="utf-8"))
    assert install_state["install_mode"] == "preview_local"
    assert install_state["database_mode"] == "docker_postgres"
    assert install_state["features"]["llm_configured"] is True
    assert install_state["features"]["feishu_configured"] is False
    assert result.install_state.dashboard_url == "http://localhost:3000"


def test_setup_rejects_existing_installation(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo_root = _make_repo(tmp_path)
    (repo_root / ".env").write_text("OPENHIVE_INSTALL_MANAGED=true\n", encoding="utf-8")
    service = InstallerService(command_runner=_runner)
    monkeypatch.setattr(service, "_wait_for_postgres", lambda *_args, **_kwargs: _async_noop())
    monkeypatch.setattr(service, "_run_migrations", lambda *_args, **_kwargs: None)

    with pytest.raises(InstallerError) as exc_info:
        service.setup(SetupOptions(repo_root=repo_root, admin_password="change-me-now"))

    assert exc_info.value.code == "OH-SETUP-001"
    assert "existing installation" in str(exc_info.value)


def test_setup_allows_optional_integrations_to_be_skipped(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo_root = _make_repo(tmp_path)
    service = InstallerService(command_runner=_runner)
    monkeypatch.setattr(service, "_wait_for_postgres", lambda *_args, **_kwargs: _async_noop())
    monkeypatch.setattr(service, "_run_migrations", lambda *_args, **_kwargs: None)

    result = service.setup(
        SetupOptions(
            repo_root=repo_root,
            admin_password="change-me-now",
            skip_postgres_start=True,
            skip_migrate=True,
        )
    )

    assert result.install_state.features.llm_configured is False
    assert result.install_state.features.feishu_configured is False
    assert "PostgreSQL bootstrap skipped." in result.warnings
    assert "Database migrations skipped." in result.warnings


def test_cli_setup_writes_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo_root = _make_repo(tmp_path)
    monkeypatch.setattr("hive.installer.service.run_pending_migrations", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(
        "hive.installer.service.InstallerService._wait_for_postgres",
        lambda *_args, **_kwargs: _async_noop(),
    )
    monkeypatch.setattr("hive.installer.service.run_command", _runner)

    exit_code = main(
        [
            "--repo-root",
            str(repo_root),
            "--lang",
            "en",
            "setup",
            "--admin-password",
            "change-me-now",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "OpenHive setup completed" in captured.out
    assert (repo_root / ".env").exists()
    assert (repo_root / ".openhive" / "install-state.json").exists()


def test_cli_setup_rejects_removed_port_flags() -> None:
    parser = _build_parser()

    with pytest.raises(SystemExit):
        parser.parse_args(["setup", "--dashboard-port", "3100"])


async def _async_noop(*_args, **_kwargs) -> None:
    return None


def test_setup_failure_during_postgres_start_leaves_no_install_markers(tmp_path: Path) -> None:
    repo_root = _make_repo(tmp_path)

    def failing_runner(argv: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
        if argv[:3] == ["docker", "compose", "ps"]:
            return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
        if argv[:4] == ["docker", "compose", "up", "-d"]:
            return subprocess.CompletedProcess(argv, 1, stdout="", stderr="docker unavailable")
        raise AssertionError(f"Unexpected command: {argv} in {cwd}")

    service = InstallerService(command_runner=failing_runner)

    with pytest.raises(InstallerError) as exc_info:
        service.setup(SetupOptions(repo_root=repo_root, admin_password="change-me-now"))

    assert exc_info.value.code == "OH-SETUP-003"
    assert not (repo_root / ".env").exists()
    assert not (repo_root / ".openhive" / "install-state.json").exists()


def test_setup_failure_during_migrations_leaves_no_install_markers(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo_root = _make_repo(tmp_path)
    commands: list[list[str]] = []

    def tracking_runner(argv: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
        commands.append(argv)
        if argv[:3] == ["docker", "compose", "ps"]:
            return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
        if argv[:4] == ["docker", "compose", "up", "-d"]:
            return subprocess.CompletedProcess(argv, 0, stdout="postgres", stderr="")
        if argv[:3] == ["docker", "compose", "stop"]:
            return subprocess.CompletedProcess(argv, 0, stdout="stopped", stderr="")
        raise AssertionError(f"Unexpected command: {argv} in {cwd}")

    service = InstallerService(command_runner=tracking_runner)
    monkeypatch.setattr(service, "_wait_for_postgres", lambda *_args, **_kwargs: _async_noop())
    monkeypatch.setattr(
        service,
        "_run_migrations",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            InstallerError("OH-SETUP-005", "Failed to apply database migrations: boom")
        ),
    )

    with pytest.raises(InstallerError) as exc_info:
        service.setup(SetupOptions(repo_root=repo_root, admin_password="change-me-now"))

    assert exc_info.value.code == "OH-SETUP-005"
    assert not (repo_root / ".env").exists()
    assert not (repo_root / ".openhive" / "install-state.json").exists()
    assert ["docker", "compose", "stop", "postgres"] in commands


def test_setup_can_rerun_cleanly_after_failed_first_attempt(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo_root = _make_repo(tmp_path)
    running = False
    migration_attempts = 0

    def stateful_runner(argv: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
        nonlocal running
        if argv[:3] == ["docker", "compose", "ps"]:
            stdout = "postgres\n" if running else ""
            return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr="")
        if argv[:4] == ["docker", "compose", "up", "-d"]:
            running = True
            return subprocess.CompletedProcess(argv, 0, stdout="postgres", stderr="")
        if argv[:3] == ["docker", "compose", "stop"]:
            running = False
            return subprocess.CompletedProcess(argv, 0, stdout="stopped", stderr="")
        raise AssertionError(f"Unexpected command: {argv} in {cwd}")

    service = InstallerService(command_runner=stateful_runner)
    monkeypatch.setattr(service, "_wait_for_postgres", lambda *_args, **_kwargs: _async_noop())

    def flaky_migrations(*_args, **_kwargs) -> None:
        nonlocal migration_attempts
        migration_attempts += 1
        if migration_attempts == 1:
            raise InstallerError("OH-SETUP-005", "Failed to apply database migrations: boom")

    monkeypatch.setattr(service, "_run_migrations", flaky_migrations)

    with pytest.raises(InstallerError):
        service.setup(SetupOptions(repo_root=repo_root, admin_password="change-me-now"))

    result = service.setup(SetupOptions(repo_root=repo_root, admin_password="change-me-now"))

    assert result.install_state.installed is True
    assert (repo_root / ".env").exists()
    assert (repo_root / ".openhive" / "install-state.json").exists()


def test_setup_quotes_reserved_db_password_characters(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo_root = _make_repo(tmp_path)
    service = InstallerService(command_runner=_runner)
    monkeypatch.setattr(service, "_wait_for_postgres", lambda *_args, **_kwargs: _async_noop())
    monkeypatch.setattr(service, "_run_migrations", lambda *_args, **_kwargs: None)
    password = "p@ss word/with:+?#[]"

    service.setup(
        SetupOptions(
            repo_root=repo_root,
            admin_password="change-me-now",
            db_password=password,
        )
    )

    env_values = EnvDocument.from_path(repo_root / ".env").values
    assert env_values["DATABASE_URL"] == (
        f"postgresql+asyncpg://hive:{quote_plus(password)}@localhost:5432/hive"
    )


def test_setup_marks_feishu_unconfigured_until_all_required_fields_exist(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo_root = _make_repo(tmp_path)
    service = InstallerService(command_runner=_runner)
    monkeypatch.setattr(service, "_wait_for_postgres", lambda *_args, **_kwargs: _async_noop())
    monkeypatch.setattr(service, "_run_migrations", lambda *_args, **_kwargs: None)

    result = service.setup(
        SetupOptions(
            repo_root=repo_root,
            admin_password="change-me-now",
            feishu_app_id="cli-app-id",
            skip_postgres_start=True,
            skip_migrate=True,
        )
    )

    assert result.install_state.features.feishu_configured is False
    assert result.install_state.integrations.feishu_enabled is False
