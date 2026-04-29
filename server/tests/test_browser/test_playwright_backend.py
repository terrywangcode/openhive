"""Tests for the Playwright helper protocol adapter."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from hive.browser import playwright_backend
from hive.browser.errors import (
    BrowserElementRefStaleError,
    BrowserRuntimeUnavailableError,
    BrowserTimeoutError,
)
from hive.browser.playwright_backend import PlaywrightBrowserBackend
from hive.browser.types import (
    BrowserInteractionAction,
    BrowserInteractRequest,
    BrowserOpenSessionResult,
    BrowserSnapshotRequest,
)

_HELPER_TEMPLATE = '''
import json
import sys

MODE = sys.argv[1]
print(json.dumps({"status": "ready"}), flush=True)
for line in sys.stdin:
    request = json.loads(line)
    command = request["command"]
    payload = request["payload"]
    if MODE == "success":
        if command == "open_session":
            print(
                json.dumps(
                    {
                        "status": "ok",
                        "payload": {
                            "session_id": payload["session_id"],
                            "current_url": payload["start_url"],
                            "page_title": "Fixture start",
                            "origin": "http://127.0.0.1:8765",
                        },
                    }
                ),
                flush=True,
            )
        elif command == "snapshot":
            print(
                json.dumps(
                    {
                        "status": "ok",
                        "payload": {
                            "session_id": payload["session_id"],
                            "current_url": "http://127.0.0.1:8765/index.html",
                            "page_title": "Fixture start",
                            "snapshot": {
                                "snapshot_id": "snap-1",
                                "visible_text": "Token",
                                "elements": [],
                            },
                        },
                    }
                ),
                flush=True,
            )
        else:
            print(
                json.dumps(
                    {
                        "status": "ok",
                        "payload": {
                            "session_id": payload.get("session_id", "sess"),
                            "current_url": "http://127.0.0.1:8765/index.html",
                            "page_title": "Fixture start",
                            "interaction_status": "completed",
                            "result_summary": "ok",
                        },
                    }
                ),
                flush=True,
            )
    elif MODE == "stale":
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": {
                        "kind": "element_ref_stale",
                        "message": "stale",
                        "target": "snap-1:button-1",
                    },
                }
            ),
            flush=True,
        )
    elif MODE == "timeout":
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": {
                        "kind": "timeout",
                        "message": "timed out",
                        "target": "",
                    },
                }
            ),
            flush=True,
        )
    elif MODE == "bad-start":
        print(json.dumps({"status": "not-ready"}), flush=True)
'''


def _write_helper(tmp_path: Path) -> Path:
    path = tmp_path / "fake_browser_helper.py"
    path.write_text(_HELPER_TEMPLATE, encoding="utf-8")
    return path


@pytest.mark.asyncio
async def test_playwright_backend_parses_success_payloads(tmp_path: Path) -> None:
    helper = _write_helper(tmp_path)
    backend = PlaywrightBrowserBackend(command=[sys.executable, str(helper), "success"])

    try:
        opened = await backend.open_session(session_id="sess-1", start_url="http://127.0.0.1:8765/index.html")
        snapshot = await backend.snapshot(BrowserSnapshotRequest(session_id="sess-1"))
    finally:
        await backend.close()

    assert isinstance(opened, BrowserOpenSessionResult)
    assert opened.session_id == "sess-1"
    assert snapshot.snapshot.snapshot_id == "snap-1"


@pytest.mark.asyncio
async def test_playwright_backend_maps_stale_element_errors(tmp_path: Path) -> None:
    helper = _write_helper(tmp_path)
    backend = PlaywrightBrowserBackend(command=[sys.executable, str(helper), "stale"])

    try:
        with pytest.raises(BrowserElementRefStaleError):
            await backend.interact(
                BrowserInteractRequest(
                    session_id="sess-1",
                    action=BrowserInteractionAction.CLICK,
                    element_ref="snap-1:button-1",
                )
            )
    finally:
        await backend.close()


@pytest.mark.asyncio
async def test_playwright_backend_maps_timeout_errors(tmp_path: Path) -> None:
    helper = _write_helper(tmp_path)
    backend = PlaywrightBrowserBackend(command=[sys.executable, str(helper), "timeout"])

    try:
        with pytest.raises(BrowserTimeoutError):
            await backend.snapshot(BrowserSnapshotRequest(session_id="sess-1"))
    finally:
        await backend.close()


@pytest.mark.asyncio
async def test_playwright_backend_rejects_invalid_startup_payload(tmp_path: Path) -> None:
    helper = _write_helper(tmp_path)
    backend = PlaywrightBrowserBackend(command=[sys.executable, str(helper), "bad-start"])

    try:
        with pytest.raises(BrowserRuntimeUnavailableError):
            await backend.open_session(session_id="sess-1", start_url="http://127.0.0.1:8765/index.html")
    finally:
        await backend.close()


def test_playwright_backend_default_command_uses_sibling_worktree_playwright_install(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_root = tmp_path / "worktree-a"
    helper_path = repo_root / "server" / "hive" / "browser" / "playwright_driver.mjs"
    helper_path.parent.mkdir(parents=True, exist_ok=True)
    helper_path.write_text("// helper\n", encoding="utf-8")

    sibling_root = tmp_path / "worktree-b"
    sibling_module = sibling_root / "web" / "node_modules" / "playwright" / "index.mjs"
    sibling_module.parent.mkdir(parents=True, exist_ok=True)
    sibling_module.write_text("// playwright\n", encoding="utf-8")

    monkeypatch.setattr(playwright_backend, "_git_worktree_roots", lambda _: (sibling_root,))
    command = PlaywrightBrowserBackend._default_command(repo_root=repo_root)

    assert command == [
        "node",
        str(helper_path),
        str(sibling_module),
    ]
