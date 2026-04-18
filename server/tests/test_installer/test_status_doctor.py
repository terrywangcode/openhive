from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from hive.installer.models import DiagnosticLevel, DoctorCheck, SetupOptions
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
    if argv[:2] == ["docker", "info"]:
        return subprocess.CompletedProcess(argv, 0, stdout="Server Version: 27", stderr="")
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


def test_status_reports_readiness_and_next_steps(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)
    monkeypatch.setattr(service, "_postgres_reachable", lambda _database_url: True)
    monkeypatch.setattr(service, "_http_reachable", lambda _url: False)

    result = service.status(repo_root)

    assert result.installed is True
    assert result.readiness.postgres is True
    assert result.readiness.api is False
    assert result.readiness.dashboard is False
    assert "Start the backend: `make run`" in result.next_steps
    assert "Start the dashboard: `cd web && npm run dev`" in result.next_steps


def test_doctor_returns_support_checks_without_leaking_secrets(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)
    monkeypatch.setattr(service, "_postgres_reachable", lambda _database_url: True)
    monkeypatch.setattr(service, "_http_reachable", lambda _url: False)
    monkeypatch.setattr(
        service,
        "_tool_check",
        lambda check_id, tool_name: DoctorCheck(
            check_id=f"tool.{check_id}",
            status=DiagnosticLevel.OK,
            summary=f"{tool_name} available",
        ),
    )
    monkeypatch.setattr(
        service,
        "_docker_daemon_check",
        lambda _repo_root: DoctorCheck(
            check_id="docker.daemon",
            status=DiagnosticLevel.OK,
            summary="Docker daemon is reachable.",
        ),
    )
    monkeypatch.setattr(
        service,
        "_migration_check",
        lambda _env_values: DoctorCheck(
            check_id="migrations.current",
            status=DiagnosticLevel.OK,
            summary="Database migrations are current.",
        ),
    )
    monkeypatch.setattr(
        service,
        "_port_check",
        lambda check_id, _port: DoctorCheck(
            check_id=check_id,
            status=DiagnosticLevel.WARN,
            summary="Port is not currently accepting connections.",
        ),
    )

    result = service.doctor(repo_root)

    assert any(check.check_id == "api.reachable" and check.status == DiagnosticLevel.WARN for check in result.checks)
    assert any(
        check.check_id == "dashboard.reachable" and check.status == DiagnosticLevel.WARN
        for check in result.checks
    )
    assert all("change-me-now" not in check.summary for check in result.checks)


def test_status_and_doctor_use_strict_feishu_readiness_from_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo_root = _make_repo(tmp_path)
    service = _seed_installation(monkeypatch, repo_root)
    env_path = repo_root / ".env"
    env_path.write_text(
        env_path.read_text(encoding="utf-8") + "\nFEISHU_APP_ID=partial-only\n",
        encoding="utf-8",
    )
    state_path = repo_root / ".openhive" / "install-state.json"
    payload = json.loads(state_path.read_text(encoding="utf-8"))
    payload["features"]["feishu_configured"] = True
    payload["integrations"]["feishu_enabled"] = True
    state_path.write_text(json.dumps(payload), encoding="utf-8")

    monkeypatch.setattr(service, "_postgres_reachable", lambda _database_url: True)
    monkeypatch.setattr(service, "_http_reachable", lambda _url: False)
    monkeypatch.setattr(
        service,
        "_tool_check",
        lambda check_id, tool_name: DoctorCheck(
            check_id=f"tool.{check_id}",
            status=DiagnosticLevel.OK,
            summary=f"{tool_name} available",
        ),
    )
    monkeypatch.setattr(
        service,
        "_docker_daemon_check",
        lambda _repo_root: DoctorCheck(
            check_id="docker.daemon",
            status=DiagnosticLevel.OK,
            summary="Docker daemon is reachable.",
        ),
    )
    monkeypatch.setattr(
        service,
        "_migration_check",
        lambda _env_values: DoctorCheck(
            check_id="migrations.current",
            status=DiagnosticLevel.OK,
            summary="Database migrations are current.",
        ),
    )
    monkeypatch.setattr(
        service,
        "_port_check",
        lambda check_id, _port: DoctorCheck(
            check_id=check_id,
            status=DiagnosticLevel.WARN,
            summary="Port is not currently accepting connections.",
        ),
    )

    status = service.status(repo_root)
    doctor = service.doctor(repo_root)

    assert status.config.feishu_configured is False
    assert any(
        check.check_id == "integrations.feishu" and check.status == DiagnosticLevel.WARN
        for check in doctor.checks
    )


def test_status_handles_partial_install_state_gracefully(tmp_path: Path) -> None:
    repo_root = _make_repo(tmp_path)
    (repo_root / ".openhive").mkdir()
    (repo_root / ".openhive" / "install-state.json").write_text(
        json.dumps({"installed": True, "install_mode": "preview_local"}),
        encoding="utf-8",
    )

    service = InstallerService(command_runner=_runner)
    result = service.status(repo_root)

    assert result.installed is True
    assert result.warnings


async def _async_noop(*_args, **_kwargs) -> None:
    return None
