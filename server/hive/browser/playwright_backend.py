"""Playwright-backed browser backend using a long-lived helper subprocess."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from hive.browser.errors import (
    BrowserElementNotInteractableError,
    BrowserElementRefStaleError,
    BrowserRuntimeUnavailableError,
    BrowserSessionNotFoundError,
    BrowserTimeoutError,
)
from hive.browser.types import (
    BrowserCloseSessionRequest,
    BrowserCloseSessionResult,
    BrowserInteractRequest,
    BrowserInteractResult,
    BrowserNavigateRequest,
    BrowserNavigateResult,
    BrowserOpenSessionResult,
    BrowserSnapshotPayload,
    BrowserSnapshotRequest,
    BrowserSnapshotResult,
    BrowserWaitForRequest,
    BrowserWaitForResult,
)


class PlaywrightBrowserBackend:
    """JSON-line client for the Playwright helper process."""

    def __init__(
        self,
        *,
        command: list[str] | None = None,
        env: dict[str, str] | None = None,
        request_timeout_sec: float = 30.0,
        repo_root: Path | None = None,
    ) -> None:
        self._command = command or self._default_command(repo_root=repo_root)
        self._env = env
        self._request_timeout_sec = max(request_timeout_sec, 1.0)
        self._process: asyncio.subprocess.Process | None = None
        self._lock = asyncio.Lock()

    async def open_session(self, *, session_id: str, start_url: str) -> BrowserOpenSessionResult:
        payload = await self._request(
            "open_session",
            {
                "session_id": session_id,
                "start_url": start_url,
            },
        )
        return BrowserOpenSessionResult.model_validate(payload)

    async def navigate(self, request: BrowserNavigateRequest) -> BrowserNavigateResult:
        payload = await self._request("navigate", request.model_dump(mode="json"))
        return BrowserNavigateResult.model_validate(payload)

    async def wait_for(self, request: BrowserWaitForRequest) -> BrowserWaitForResult:
        payload = await self._request("wait_for", request.model_dump(mode="json"))
        return BrowserWaitForResult.model_validate(payload)

    async def snapshot(self, request: BrowserSnapshotRequest) -> BrowserSnapshotResult:
        payload = await self._request("snapshot", request.model_dump(mode="json"))
        if isinstance(payload.get("snapshot"), dict):
            payload["snapshot"] = BrowserSnapshotPayload.model_validate(payload["snapshot"])
        return BrowserSnapshotResult.model_validate(payload)

    async def interact(self, request: BrowserInteractRequest) -> BrowserInteractResult:
        payload = await self._request("interact", request.model_dump(mode="json"))
        return BrowserInteractResult.model_validate(payload)

    async def close_session(self, request: BrowserCloseSessionRequest) -> BrowserCloseSessionResult:
        payload = await self._request("close_session", request.model_dump(mode="json"))
        return BrowserCloseSessionResult.model_validate(payload)

    async def close(self) -> None:
        """Stop the helper subprocess owned by this backend instance."""
        async with self._lock:
            process = self._process
            self._process = None
            if process is None:
                return

            if process.stdin is not None:
                process.stdin.close()
                with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                    await process.stdin.wait_closed()

            if process.returncode is not None:
                return

            try:
                await asyncio.wait_for(process.wait(), timeout=2.0)
            except TimeoutError:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=2.0)
                except TimeoutError:
                    process.kill()
                    await process.wait()

    async def _request(self, command: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with self._lock:
            await self._ensure_process()
            process = self._process
            if process is None or process.stdin is None or process.stdout is None:
                raise BrowserRuntimeUnavailableError("Playwright helper process is unavailable.")

            request = json.dumps({"command": command, "payload": payload}, ensure_ascii=True) + "\n"
            process.stdin.write(request.encode("utf-8"))
            await process.stdin.drain()
            try:
                raw = await asyncio.wait_for(process.stdout.readline(), timeout=self._request_timeout_sec)
            except TimeoutError as exc:
                raise BrowserTimeoutError(f"Playwright helper timed out while handling {command}.") from exc
            if not raw:
                raise BrowserRuntimeUnavailableError("Playwright helper exited before returning a response.")
            response = json.loads(raw.decode("utf-8"))
            return self._parse_response(command=command, response=response)

    async def _ensure_process(self) -> None:
        if self._process is not None and self._process.returncode is None:
            return

        command = self._command
        env = os.environ.copy()
        if self._env is not None:
            env.update(self._env)
        self._process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        if self._process.stdout is None:
            raise BrowserRuntimeUnavailableError("Playwright helper stdout pipe is unavailable.")
        try:
            raw = await asyncio.wait_for(self._process.stdout.readline(), timeout=self._request_timeout_sec)
        except TimeoutError as exc:
            raise BrowserRuntimeUnavailableError("Playwright helper did not become ready in time.") from exc
        if not raw:
            stderr = ""
            if self._process.stderr is not None:
                stderr_bytes = await self._process.stderr.read()
                stderr = stderr_bytes.decode("utf-8", errors="replace")
            raise BrowserRuntimeUnavailableError(
                f"Playwright helper exited during startup. stderr={stderr[:200]}"
            )
        response = json.loads(raw.decode("utf-8"))
        if response.get("status") != "ready":
            raise BrowserRuntimeUnavailableError(f"Unexpected Playwright helper startup response: {response}")

    def _parse_response(self, *, command: str, response: dict[str, Any]) -> dict[str, Any]:
        if response.get("status") == "ok":
            payload = response.get("payload")
            if not isinstance(payload, dict):
                raise BrowserRuntimeUnavailableError(f"Playwright helper returned invalid payload for {command}.")
            return payload

        error = response.get("error")
        if not isinstance(error, dict):
            raise BrowserRuntimeUnavailableError(f"Playwright helper returned invalid error for {command}: {response}")
        kind = error.get("kind")
        message = str(error.get("message") or f"Playwright helper failed for {command}.")
        target = str(error.get("target") or "")
        if kind == "timeout":
            raise BrowserTimeoutError(message)
        if kind == "element_ref_stale":
            raise BrowserElementRefStaleError(target or message)
        if kind == "element_not_interactable":
            raise BrowserElementNotInteractableError(target or message)
        if kind == "session_not_found":
            raise BrowserSessionNotFoundError(target or "unknown")
        raise BrowserRuntimeUnavailableError(message)

    @staticmethod
    def _default_command(*, repo_root: Path | None = None) -> list[str]:
        resolved_repo_root = repo_root or Path(__file__).resolve().parents[3]
        helper_path = resolved_repo_root / "server" / "hive" / "browser" / "playwright_driver.mjs"
        playwright_module = _resolve_repo_asset(
            resolved_repo_root,
            Path("web") / "node_modules" / "playwright" / "index.mjs",
        )
        if not helper_path.exists():
            raise BrowserRuntimeUnavailableError(f"Playwright helper script is missing: {helper_path}")
        if playwright_module is None:
            raise BrowserRuntimeUnavailableError(
                "Playwright Node package is unavailable. Expected web/node_modules/playwright/index.mjs "
                "in this worktree or a sibling worktree."
            )
        return [
            "node",
            str(helper_path),
            str(playwright_module),
        ]


def _resolve_repo_asset(repo_root: Path, relative_path: Path) -> Path | None:
    candidate = repo_root / relative_path
    if candidate.exists():
        return candidate

    for worktree_root in _git_worktree_roots(repo_root):
        sibling_candidate = worktree_root / relative_path
        if sibling_candidate.exists():
            return sibling_candidate
    return None


def _git_worktree_roots(repo_root: Path) -> tuple[Path, ...]:
    try:
        completed = subprocess.run(
            ["git", "worktree", "list", "--porcelain"],
            cwd=repo_root,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return ()
    if completed.returncode != 0:
        return ()

    roots: list[Path] = []
    normalized_repo_root = repo_root.resolve()
    for line in completed.stdout.splitlines():
        if not line.startswith("worktree "):
            continue
        raw_path = line.removeprefix("worktree ").strip()
        if not raw_path:
            continue
        candidate = Path(raw_path).resolve()
        if candidate == normalized_repo_root:
            continue
        roots.append(candidate)
    return tuple(roots)
