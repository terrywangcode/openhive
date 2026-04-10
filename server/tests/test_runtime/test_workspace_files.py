"""Tests for bounded workspace file operations."""

from __future__ import annotations

from pathlib import Path

import pytest

from hive.sandbox.workspace_files import WorkspaceFileService, WorkspacePathError


def _build_workspace(tmp_path: Path) -> Path:
    workspace = tmp_path / "repo"
    workspace.mkdir()
    (workspace / "docs").mkdir()
    (workspace / ".git").mkdir()
    (workspace / "docs" / "guide.md").write_text(
        "alpha line\nbeta line\ngamma line\n",
        encoding="utf-8",
    )
    (workspace / "docs" / "notes.txt").write_text(
        "find me once\nfind me twice\n",
        encoding="utf-8",
    )
    (workspace / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    return workspace


def test_read_file_returns_bounded_line_range(tmp_path: Path) -> None:
    workspace = _build_workspace(tmp_path)
    service = WorkspaceFileService()

    result = service.read_file(
        workspace_root=str(workspace),
        path="docs/guide.md",
        start_line=2,
        end_line=3,
        max_bytes=10,
    )

    assert result.path == "docs/guide.md"
    assert result.content == "beta line\n"
    assert result.truncated is True
    assert result.start_line == 2
    assert result.end_line == 3
    assert result.total_lines == 3
    assert result.size_bytes > len(result.content)


def test_list_files_ignores_git_entries_and_reports_truncation(tmp_path: Path) -> None:
    workspace = _build_workspace(tmp_path)
    (workspace / "docs" / "nested").mkdir()
    (workspace / "docs" / "nested" / "deep.txt").write_text("deep\n", encoding="utf-8")
    service = WorkspaceFileService()

    items, truncated = service.list_files(
        workspace_root=str(workspace),
        base_path="docs",
        recursive=True,
        limit=2,
    )

    assert [item.path for item in items] == ["docs/guide.md", "docs/nested"]
    assert truncated is True


def test_search_files_falls_back_without_rg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = _build_workspace(tmp_path)
    service = WorkspaceFileService()
    monkeypatch.setattr("hive.sandbox.workspace_files.which", lambda _: None)

    items, truncated = service.search_files(
        workspace_root=str(workspace),
        query="find me",
        base_path="docs",
        limit=1,
    )

    assert [(item.path, item.line_number, item.line_text) for item in items] == [
        ("docs/notes.txt", 1, "find me once")
    ]
    assert truncated is True


def test_read_file_rejects_escape_outside_workspace(tmp_path: Path) -> None:
    workspace = _build_workspace(tmp_path)
    service = WorkspaceFileService()

    with pytest.raises(WorkspacePathError, match="outside the task workspace root"):
        service.read_file(workspace_root=str(workspace), path="../outside.txt")


def test_read_file_rejects_git_metadata_access(tmp_path: Path) -> None:
    workspace = _build_workspace(tmp_path)
    service = WorkspaceFileService()

    with pytest.raises(WorkspacePathError, match="not accessible"):
        service.read_file(workspace_root=str(workspace), path=".git/config")


def test_list_files_rejects_missing_base_path(tmp_path: Path) -> None:
    workspace = _build_workspace(tmp_path)
    service = WorkspaceFileService()

    with pytest.raises(WorkspacePathError, match="does not exist"):
        service.list_files(workspace_root=str(workspace), base_path="missing")
