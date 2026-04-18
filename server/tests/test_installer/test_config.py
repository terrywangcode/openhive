from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from hive.installer.cli import _build_parser, main
from hive.installer.errors import InstallerError
from hive.installer.models import ConfigCategory, ConfigOptions, ReconfigureOptions, SetupOptions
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


def test_config_requires_confirmation_for_risky_changes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)

    with pytest.raises(InstallerError) as exc_info:
        service.configure(
            ConfigOptions(
                repo_root=repo_root,
                category=ConfigCategory.ADMIN,
                admin_password="new-password",
            )
        )

    assert exc_info.value.code == "OH-CONFIG-003"
    assert "risky" in str(exc_info.value)


def test_config_backs_up_managed_files_and_preserves_unknown_keys(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)
    env_path = repo_root / ".env"
    env_path.write_text(
        env_path.read_text(encoding="utf-8") + "\nCUSTOM_OPERATOR_KEY=keep-me\n",
        encoding="utf-8",
    )

    result = service.configure(
        ConfigOptions(
            repo_root=repo_root,
            category=ConfigCategory.ADMIN,
            admin_password="new-password",
            assume_yes=True,
        )
    )

    env_text = env_path.read_text(encoding="utf-8")
    assert "HIVE_ADMIN_PASSWORD=new-password" in env_text
    assert "CUSTOM_OPERATOR_KEY=keep-me" in env_text
    assert len(result.backups) == 2

    backup_dir = repo_root / ".openhive" / "backups"
    assert backup_dir.exists()
    assert any(path.name.endswith("-config-admin-.env") for path in backup_dir.iterdir())
    state = json.loads((repo_root / ".openhive" / "install-state.json").read_text(encoding="utf-8"))
    assert state["installed"] is True


def test_cli_config_prints_backup_paths(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)
    monkeypatch.setattr("hive.installer.cli.InstallerService", lambda: service)

    exit_code = main(
        [
            "--repo-root",
            str(repo_root),
            "config",
            "--category",
            "admin",
            "--admin-password",
            "new-password",
            "--yes",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "OpenHive config updated." in captured.out
    assert "Backups:" in captured.out


@pytest.mark.parametrize(
    ("argv",),
    [
        (["config", "--category", "ports"],),
        (["config", "--category", "database", "--postgres-port", "15432"],),
        (["reconfigure", "--dashboard-port", "3100"],),
    ],
)
def test_cli_rejects_removed_preview_local_port_surface(argv: list[str]) -> None:
    parser = _build_parser()

    with pytest.raises(SystemExit):
        parser.parse_args(argv)


def test_config_dry_run_shows_diff_without_writing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)
    original_env = (repo_root / ".env").read_text(encoding="utf-8")

    result = service.configure(
        ConfigOptions(
            repo_root=repo_root,
            category=ConfigCategory.ADMIN,
            admin_password="new-password",
            dry_run=True,
        )
    )

    assert result.applied is False
    assert result.diff_lines
    assert (repo_root / ".env").read_text(encoding="utf-8") == original_env


def test_reconfigure_replays_setup_with_diff_and_backups(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)

    result = service.reconfigure(
        ReconfigureOptions(
            repo_root=repo_root,
            admin_password="new-password",
            dashboard_base_url="https://preview.example.test",
            assume_yes=True,
            skip_postgres_start=True,
            skip_migrate=True,
        )
    )

    env_text = (repo_root / ".env").read_text(encoding="utf-8")
    state = json.loads((repo_root / ".openhive" / "install-state.json").read_text(encoding="utf-8"))
    assert result.diff_lines
    assert len(result.backups) == 2
    assert "HIVE_ADMIN_PASSWORD=new-password" in env_text
    assert "DASHBOARD_BASE_URL=https://preview.example.test" in env_text
    assert state["ports"]["dashboard"] == 3000


async def _async_noop(*_args, **_kwargs) -> None:
    return None
