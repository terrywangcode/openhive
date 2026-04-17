from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from hive.installer.cli import main
from hive.installer.errors import InstallerError
from hive.installer.models import SetupOptions
from hive.installer.service import InstallerService


def _make_repo(tmp_path: Path) -> Path:
    (tmp_path / "server").mkdir()
    (tmp_path / "web").mkdir()
    (tmp_path / ".runtime" / "projects").mkdir(parents=True)
    return tmp_path


def _runner(argv: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    if argv[:3] == ["docker", "compose", "ps"]:
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
    if argv[:4] == ["docker", "compose", "up", "-d"]:
        return subprocess.CompletedProcess(argv, 0, stdout="postgres", stderr="")
    if argv[:3] == ["docker", "compose", "stop"]:
        return subprocess.CompletedProcess(argv, 0, stdout="stopped", stderr="")
    if argv[:4] == ["docker", "compose", "rm", "-sf"]:
        return subprocess.CompletedProcess(argv, 0, stdout="removed", stderr="")
    if argv[:3] == ["docker", "volume", "rm"]:
        return subprocess.CompletedProcess(argv, 0, stdout="volume removed", stderr="")
    raise AssertionError(f"Unexpected command: {argv} in {cwd}")


def _seed_installation(monkeypatch: pytest.MonkeyPatch, repo_root: Path) -> InstallerService:
    service = InstallerService(command_runner=_runner)
    monkeypatch.setattr(service, "_wait_for_postgres", lambda *_args, **_kwargs: _async_noop())
    monkeypatch.setattr(service, "_run_migrations", lambda *_args, **_kwargs: None)
    service.setup(
        SetupOptions(
            repo_root=repo_root,
            admin_password="change-me-now",
            skip_postgres_start=True,
            skip_migrate=True,
        )
    )
    return service


def test_update_refreshes_state_and_creates_backups(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)

    result = service.update_installation(repo_root, assume_yes=True, skip_migrate=True)

    assert len(result.backups) == 2
    assert any("Skipped database migrations." == action for action in result.actions)
    assert result.install_state is not None


def test_uninstall_requires_confirmation(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)

    with pytest.raises(InstallerError) as exc_info:
        service.uninstall_installation(repo_root, assume_yes=False)

    assert exc_info.value.code == "OH-UNINSTALL-001"


def test_uninstall_marks_install_state_inactive(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)

    result = service.uninstall_installation(repo_root, assume_yes=True)

    assert result.install_state is not None
    assert result.install_state.installed is False
    assert any("docker compose stop" in action for action in result.actions)


def test_purge_requires_typed_confirmation(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)

    with pytest.raises(InstallerError) as exc_info:
        service.purge_installation(repo_root, confirmation="WRONG")

    assert exc_info.value.code == "OH-PURGE-001"


def test_purge_removes_only_managed_resources(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)
    project_note = repo_root / ".runtime" / "projects" / "keep.txt"
    project_note.write_text("keep me", encoding="utf-8")

    result = service.purge_installation(repo_root, confirmation="PURGE OPENHIVE")

    assert result.backups
    assert not (repo_root / ".env").exists()
    assert not (repo_root / ".openhive" / "install-state.json").exists()
    assert all((repo_root / backup.backup).exists() for backup in result.backups)
    assert project_note.exists()


@pytest.mark.parametrize("command_name", ["update", "uninstall", "purge"])
def test_lifecycle_commands_fail_closed_for_non_preview_modes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command_name: str,
) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)
    state_path = repo_root / ".openhive" / "install-state.json"
    payload = json.loads(state_path.read_text(encoding="utf-8"))
    payload["install_mode"] = "remote_postgres"
    payload["database_mode"] = "remote_postgres"
    state_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(InstallerError) as exc_info:
        if command_name == "update":
            service.update_installation(repo_root, assume_yes=True, skip_migrate=True)
        elif command_name == "uninstall":
            service.uninstall_installation(repo_root, assume_yes=True)
        else:
            service.purge_installation(repo_root, confirmation="PURGE OPENHIVE")

    assert exc_info.value.code == "OH-LIFECYCLE-001"


def test_cli_update_prints_actions(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)
    monkeypatch.setattr("hive.installer.cli.InstallerService", lambda: service)

    exit_code = main(["--repo-root", str(repo_root), "update", "--yes", "--skip-migrate"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "OpenHive update completed." in captured.out
    assert "Actions:" in captured.out


async def _async_noop(*_args, **_kwargs) -> None:
    return None
