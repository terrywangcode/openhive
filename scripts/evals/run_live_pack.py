#!/usr/bin/env python3
"""Run a live OpenHive eval pack, starting missing local services when needed."""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import ensure_directory, parse_metadata, repo_root, resolve_repo_path, utc_now_iso  # noqa: E402,I001
from run import run_pack  # noqa: E402


@dataclass(frozen=True)
class ServiceSpec:
    name: str
    health_url: str
    command: list[str]
    cwd: str
    startup_timeout_sec: float


@dataclass
class ManagedService:
    spec: ServiceSpec
    process: subprocess.Popen[str]
    log_path: Path


def run_live_pack(
    *,
    pack_path: Path,
    label: str | None,
    metadata: dict[str, str],
    record_root: str | None,
    api_base_url: str,
    dashboard_base_url: str,
    sandbox_base_url: str,
    ensure_local_services: bool,
    keep_started_services: bool,
    root: Path | None = None,
) -> dict[str, Any]:
    base = repo_root() if root is None else root
    managed_services: list[ManagedService] = []
    try:
        if ensure_local_services:
            managed_services = ensure_services_ready(
                specs=_service_specs(
                    api_base_url=api_base_url,
                    dashboard_base_url=dashboard_base_url,
                    sandbox_base_url=sandbox_base_url,
                ),
                root=base,
            )
        payload = run_pack(
            pack_path=pack_path,
            label=label,
            metadata=metadata,
            record_root_override=record_root,
            root=base,
        )
        started_services = [
            {"name": item.spec.name, "log_path": str(item.log_path.relative_to(base))}
            for item in managed_services
        ]
        payload["started_services"] = started_services
        return payload
    finally:
        if managed_services and not keep_started_services:
            stop_managed_services(managed_services)


def ensure_services_ready(
    *,
    specs: list[ServiceSpec],
    root: Path,
    health_check=None,
    start_service=None,
) -> list[ManagedService]:
    checker = _service_healthy if health_check is None else health_check
    starter = start_service or _start_service
    managed: list[ManagedService] = []
    try:
        for spec in specs:
            if checker(spec.health_url):
                continue
            managed_service = starter(spec, root)
            managed.append(managed_service)
            deadline = time.monotonic() + spec.startup_timeout_sec
            while time.monotonic() < deadline:
                if checker(spec.health_url):
                    break
                if managed_service.process.poll() is not None:
                    raise RuntimeError(
                        f"Service '{spec.name}' exited before becoming healthy. "
                        f"See {managed_service.log_path}."
                    )
                time.sleep(1.0)
            else:
                raise RuntimeError(
                    f"Timed out waiting for service '{spec.name}' at {spec.health_url}. "
                    f"See {managed_service.log_path}."
                )
        return managed
    except Exception:
        stop_managed_services(managed)
        raise


def stop_managed_services(managed: list[ManagedService]) -> None:
    for item in reversed(managed):
        with suppress(ProcessLookupError):
            os.killpg(item.process.pid, signal.SIGTERM)
        with suppress(subprocess.TimeoutExpired):
            item.process.wait(timeout=10)
        if item.process.poll() is None:
            with suppress(ProcessLookupError):
                os.killpg(item.process.pid, signal.SIGKILL)
            with suppress(subprocess.TimeoutExpired):
                item.process.wait(timeout=5)


def _service_specs(*, api_base_url: str, dashboard_base_url: str, sandbox_base_url: str) -> list[ServiceSpec]:
    return [
        ServiceSpec(
            name="backend",
            health_url=f"{api_base_url.rstrip('/')}/healthz",
            command=["uv", "run", "uvicorn", "hive.main:app", "--port", "8080"],
            cwd="server",
            startup_timeout_sec=90.0,
        ),
        ServiceSpec(
            name="sandbox",
            health_url=f"{sandbox_base_url.rstrip('/')}/healthz",
            command=["uv", "run", "uvicorn", "hive.container.sandbox_entrypoint:app", "--port", "8091"],
            cwd="server",
            startup_timeout_sec=60.0,
        ),
        ServiceSpec(
            name="dashboard",
            health_url=f"{dashboard_base_url.rstrip('/')}/dashboard-healthz",
            command=["npm", "run", "dev"],
            cwd="web",
            startup_timeout_sec=120.0,
        ),
    ]


def _start_service(spec: ServiceSpec, root: Path) -> ManagedService:
    logs_dir = ensure_directory(root / ".artifacts" / "logs" / "eval-services")
    timestamp = utc_now_iso().replace(":", "").replace("-", "").replace("+00:00", "z")
    log_path = logs_dir / f"{timestamp}-{spec.name}.log"
    handle = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        spec.command,
        cwd=resolve_repo_path(spec.cwd, root=root),
        stdout=handle,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    return ManagedService(spec=spec, process=process, log_path=log_path)


def _service_healthy(url: str, timeout_sec: float = 2.0) -> bool:
    request = urllib.request.Request(url, headers={"Accept": "application/json"}, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout_sec) as response:
            return 200 <= response.status < 300
    except (urllib.error.URLError, TimeoutError, ValueError):
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", required=True)
    parser.add_argument("--label", default="live")
    parser.add_argument("--record-root", default="")
    parser.add_argument("--meta", action="append", default=[], help="Attach run metadata in key=value form.")
    parser.add_argument("--api-base-url", default=os.environ.get("HIVE_API_BASE_URL", "http://127.0.0.1:8080"))
    parser.add_argument(
        "--dashboard-base-url",
        default=os.environ.get("HIVE_DASHBOARD_BASE_URL", "http://localhost:3000"),
    )
    parser.add_argument("--sandbox-base-url", default=os.environ.get("HIVE_SANDBOX_URL", "http://127.0.0.1:8091"))
    parser.add_argument(
        "--no-ensure-local-services",
        action="store_true",
        help="Skip auto-starting missing local backend, sandbox, or dashboard services.",
    )
    parser.add_argument(
        "--keep-started-services",
        action="store_true",
        help="Leave any services started by this wrapper running after the eval completes.",
    )
    args = parser.parse_args(argv)

    payload = run_live_pack(
        pack_path=resolve_repo_path(args.pack),
        label=args.label or None,
        metadata=parse_metadata(args.meta),
        record_root=args.record_root or None,
        api_base_url=args.api_base_url,
        dashboard_base_url=args.dashboard_base_url,
        sandbox_base_url=args.sandbox_base_url,
        ensure_local_services=not args.no_ensure_local_services,
        keep_started_services=bool(args.keep_started_services),
    )
    print(json.dumps(payload["summary"], ensure_ascii=True))
    summary_path = (
        resolve_repo_path(payload["run"]["record_root"])
        / payload["pack"]["pack_id"]
        / payload["run"]["run_id"]
        / "summary.md"
    )
    print(f"Summary written to {summary_path}")
    return 0 if payload["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
