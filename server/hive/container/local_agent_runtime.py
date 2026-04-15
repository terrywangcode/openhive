"""Local separated-process runtime backend for one agent per HTTP process."""

from __future__ import annotations

import asyncio
import contextlib
import os
import socket
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import httpx

from hive.agent.config import AgentConfig
from hive.container.agent_runtime_bootstrap import encode_agent_config
from hive.pool.runtime_contracts import AgentContainerRecord

_DEFAULT_INHERITED_ENV_KEYS = frozenset(
    {
        "ALL_PROXY",
        "DATABASE_URL",
        "HOME",
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "LOGNAME",
        "NO_PROXY",
        "PATH",
        "PYTHONPATH",
        "REQUESTS_CA_BUNDLE",
        "SHELL",
        "SSL_CERT_DIR",
        "SSL_CERT_FILE",
        "TEMP",
        "TMP",
        "TMPDIR",
        "TZ",
        "USER",
        "VIRTUAL_ENV",
    }
)
_RESERVED_RUNTIME_ENV_KEYS = frozenset(
    {
        "HIVE_AGENT_CONFIG_JSON",
        "HIVE_GATEWAY_URL",
        "HIVE_INTERNAL_SECRET",
        "HIVE_WORKSPACE",
        "PYTHONUNBUFFERED",
    }
)
_SENSITIVE_ENV_SUFFIXES = ("_API_KEY", "_PASSWORD", "_SECRET", "_TOKEN")


@dataclass(slots=True)
class _ProcessRecord:
    process: subprocess.Popen[str]
    record: AgentContainerRecord


class LocalSubprocessAgentRuntime:
    """Start one isolated agent-runtime HTTP process per agent identity.

    This backend intentionally uses the same `agent_entrypoint` contract as the
    future container/Kubernetes implementations. It gives OpenHive a real
    separate-process runtime mode without requiring the full K8s lifecycle
    backend to land first.
    """

    def __init__(
        self,
        *,
        gateway_url: str,
        internal_secret: str,
        workspace_root: Path,
        repo_root: Path | None = None,
        python_executable: str | None = None,
        base_env: dict[str, str] | None = None,
        controller_id: str = "gateway",
        timeout_seconds: float = 15.0,
    ) -> None:
        self._gateway_url = gateway_url.rstrip("/")
        self._internal_secret = internal_secret
        self._workspace_root = workspace_root
        self._repo_root = repo_root or Path(__file__).resolve().parents[3]
        self._server_root = self._repo_root / "server"
        self._python_executable = python_executable or sys.executable
        self._base_env = _default_base_env()
        if base_env:
            self._base_env.update(_scrub_runtime_env(base_env))
        self._controller_id = controller_id
        self._timeout_seconds = timeout_seconds
        self._records: dict[str, _ProcessRecord] = {}
        self._lock = asyncio.Lock()

    async def ensure_agent(self, config: AgentConfig) -> AgentContainerRecord:
        async with self._lock:
            existing = self._records.get(config.agent_id)
            if existing is not None and existing.process.poll() is None:
                return existing.record
            if existing is not None:
                self._records.pop(config.agent_id, None)

            port = _find_free_port()
            base_url = f"http://127.0.0.1:{port}"
            env = self._build_env(config)
            process = subprocess.Popen(
                [
                    self._python_executable,
                    "-m",
                    "uvicorn",
                    "hive.container.agent_entrypoint:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                cwd=self._server_root,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            record = AgentContainerRecord(
                agent_id=config.agent_id,
                container_id=f"proc-{process.pid}",
                base_url=base_url,
                status="running",
                owner_id=self._controller_id,
            )
            self._records[config.agent_id] = _ProcessRecord(process=process, record=record)

        try:
            await self._wait_until_ready(base_url)
        except Exception:
            await self.stop_agent(agent_id=config.agent_id, container_id=record.container_id)
            raise
        return record

    async def stop_agent(self, *, agent_id: str, container_id: str) -> None:
        del container_id
        async with self._lock:
            process_record = self._records.pop(agent_id, None)
        if process_record is None:
            return

        process = process_record.process
        if process.poll() is not None:
            return
        process.terminate()
        try:
            await asyncio.to_thread(process.wait, self._timeout_seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                await asyncio.to_thread(process.wait, 5.0)

    async def list_agents(self) -> list[AgentContainerRecord]:
        rows: list[AgentContainerRecord] = []
        async with self._lock:
            items = list(self._records.items())
        for agent_id, process_record in items:
            status = "running" if process_record.process.poll() is None else "exited"
            rows.append(
                AgentContainerRecord(
                    agent_id=agent_id,
                    container_id=process_record.record.container_id,
                    base_url=process_record.record.base_url,
                    status=status,
                    owner_id=process_record.record.owner_id,
                )
            )
        return rows

    async def close(self) -> None:
        agent_ids = list(self._records)
        for agent_id in agent_ids:
            record = self._records.get(agent_id)
            if record is None:
                continue
            await self.stop_agent(agent_id=agent_id, container_id=record.record.container_id)

    def _build_env(self, config: AgentConfig) -> dict[str, str]:
        env = dict(self._base_env)
        repo_python_path = os.pathsep.join(
            [
                str(self._repo_root),
                str(self._server_root),
                env.get("PYTHONPATH", ""),
            ]
        ).strip(os.pathsep)
        env["PYTHONPATH"] = repo_python_path
        env["PYTHONUNBUFFERED"] = "1"
        env["HIVE_GATEWAY_URL"] = self._gateway_url
        env["HIVE_INTERNAL_SECRET"] = self._internal_secret
        env["HIVE_WORKSPACE"] = str(self._workspace_root)
        env["HIVE_AGENT_CONFIG_JSON"] = encode_agent_config(config)
        return env

    async def _wait_until_ready(self, base_url: str) -> None:
        deadline = asyncio.get_running_loop().time() + self._timeout_seconds
        async with httpx.AsyncClient(timeout=1.0) as client:
            last_error: Exception | None = None
            while asyncio.get_running_loop().time() < deadline:
                try:
                    response = await client.get(f"{base_url}/healthz")
                    body = response.json()
                    if response.status_code < 400 and body.get("runtime_ready") is True:
                        return
                    readiness_reason = body.get("readiness_reason")
                    status = body.get("status")
                    if isinstance(readiness_reason, str) and readiness_reason.strip():
                        last_error = RuntimeError(
                            f"Isolated runtime readiness check returned {response.status_code}: {readiness_reason}"
                        )
                    elif isinstance(status, str) and status.strip():
                        last_error = RuntimeError(
                            f"Isolated runtime readiness check returned {response.status_code}: {status}"
                        )
                    else:
                        response.raise_for_status()
                except Exception as exc:  # pragma: no cover - exercised in retries
                    last_error = exc
                await asyncio.sleep(0.2)
        if last_error is not None:
            raise RuntimeError(f"Timed out waiting for isolated runtime: {last_error}") from last_error
        raise RuntimeError("Timed out waiting for isolated runtime to report ready.")


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        return int(sock.getsockname()[1])


def _default_base_env() -> dict[str, str]:
    return {
        key: value
        for key, value in os.environ.items()
        if key in _DEFAULT_INHERITED_ENV_KEYS and value
    }


def _scrub_runtime_env(source: Mapping[str, str]) -> dict[str, str]:
    sanitized: dict[str, str] = {}
    for key, value in source.items():
        upper_key = key.upper()
        if upper_key in _RESERVED_RUNTIME_ENV_KEYS:
            continue
        if upper_key.endswith(_SENSITIVE_ENV_SUFFIXES):
            continue
        sanitized[key] = value
    return sanitized
