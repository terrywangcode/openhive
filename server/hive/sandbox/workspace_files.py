"""Bounded workspace file operations for governed dev tasks."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from shutil import which


class WorkspacePathError(ValueError):
    """Raised when a requested workspace path is invalid or out of bounds."""


@dataclass(frozen=True)
class WorkspaceFileEntry:
    """One file-system entry returned by a bounded list operation."""

    path: str
    is_dir: bool
    size_bytes: int


@dataclass(frozen=True)
class WorkspaceReadResult:
    """Normalized bounded file-read payload."""

    path: str
    content: str
    truncated: bool
    start_line: int
    end_line: int
    total_lines: int
    size_bytes: int


@dataclass(frozen=True)
class WorkspaceSearchHit:
    """One structured text-search match."""

    path: str
    line_number: int
    line_text: str


class WorkspaceFileService:
    """Expose path-bounded workspace inspection primitives."""

    def read_file(
        self,
        *,
        workspace_root: str,
        path: str,
        start_line: int | None = None,
        end_line: int | None = None,
        max_bytes: int = 50_000,
    ) -> WorkspaceReadResult:
        root = self.resolve_workspace_root(workspace_root)
        resolved = self.resolve_read_path(root, path)
        if not resolved.is_file():
            raise WorkspacePathError(f"Workspace path {path!r} is not a file.")

        full_text = resolved.read_text(encoding="utf-8", errors="replace")
        lines = full_text.splitlines()
        line_start = start_line or 1
        line_end = end_line or len(lines)
        if line_start < 1 or line_end < line_start:
            raise WorkspacePathError("Invalid line range for workspace file read.")
        sliced_lines = lines[line_start - 1 : line_end]
        sliced_text = "\n".join(sliced_lines)
        content, truncated = self._truncate_text(sliced_text, max_bytes=max_bytes)

        effective_end = line_start - 1 if not sliced_lines else line_start + len(sliced_lines) - 1
        return WorkspaceReadResult(
            path=self._relative_to_root(root, resolved),
            content=content,
            truncated=truncated,
            start_line=line_start,
            end_line=effective_end,
            total_lines=len(lines),
            size_bytes=resolved.stat().st_size,
        )

    def list_files(
        self,
        *,
        workspace_root: str,
        base_path: str = ".",
        recursive: bool = False,
        limit: int = 200,
    ) -> tuple[list[WorkspaceFileEntry], bool]:
        root = self.resolve_workspace_root(workspace_root)
        resolved_base = self.resolve_read_path(root, base_path or ".")
        if not resolved_base.exists():
            raise WorkspacePathError(f"Workspace path {base_path!r} does not exist.")

        if resolved_base.is_file():
            entry = WorkspaceFileEntry(
                path=self._relative_to_root(root, resolved_base),
                is_dir=False,
                size_bytes=resolved_base.stat().st_size,
            )
            return [entry], False

        entries: list[WorkspaceFileEntry] = []
        truncated = False
        iterator = resolved_base.rglob("*") if recursive else resolved_base.iterdir()
        for candidate in sorted(iterator):
            if self._is_ignored(candidate):
                continue
            if len(entries) >= limit:
                truncated = True
                break
            size_bytes = 0 if candidate.is_dir() else candidate.stat().st_size
            entries.append(
                WorkspaceFileEntry(
                    path=self._relative_to_root(root, candidate),
                    is_dir=candidate.is_dir(),
                    size_bytes=size_bytes,
                )
            )
        return entries, truncated

    def search_files(
        self,
        *,
        workspace_root: str,
        query: str,
        base_path: str = ".",
        limit: int = 100,
    ) -> tuple[list[WorkspaceSearchHit], bool]:
        if not query:
            raise WorkspacePathError("Search query must not be empty.")
        root = self.resolve_workspace_root(workspace_root)
        resolved_base = self.resolve_read_path(root, base_path or ".")
        if not resolved_base.exists():
            raise WorkspacePathError(f"Workspace path {base_path!r} does not exist.")

        hits = self._search_with_rg(root=root, base=resolved_base, query=query, limit=limit)
        if hits is None:
            hits = self._search_with_python(root=root, base=resolved_base, query=query, limit=limit)
        return hits[:limit], len(hits) > limit

    def resolve_workspace_root(self, workspace_root: str) -> Path:
        root = Path(workspace_root).resolve()
        if not root.exists():
            raise WorkspacePathError(f"Workspace root {workspace_root!r} does not exist.")
        if not root.is_dir():
            raise WorkspacePathError(f"Workspace root {workspace_root!r} is not a directory.")
        return root

    def resolve_read_path(self, workspace_root: Path, path: str) -> Path:
        raw = Path(path or ".")
        candidate = raw.resolve() if raw.is_absolute() else (workspace_root / raw).resolve()
        if candidate != workspace_root and workspace_root not in candidate.parents:
            raise WorkspacePathError(f"Workspace path {path!r} resolves outside the task workspace root.")
        if self._is_ignored(candidate):
            raise WorkspacePathError(f"Workspace path {path!r} is not accessible.")
        return candidate

    @staticmethod
    def _truncate_text(text: str, *, max_bytes: int) -> tuple[str, bool]:
        encoded = text.encode("utf-8")
        if len(encoded) <= max_bytes:
            return text, False
        truncated = encoded[:max_bytes].decode("utf-8", errors="ignore")
        return truncated, True

    @staticmethod
    def _relative_to_root(workspace_root: Path, candidate: Path) -> str:
        return candidate.relative_to(workspace_root).as_posix()

    @staticmethod
    def _is_ignored(candidate: Path) -> bool:
        return ".git" in candidate.parts

    def _search_with_rg(
        self,
        *,
        root: Path,
        base: Path,
        query: str,
        limit: int,
    ) -> list[WorkspaceSearchHit] | None:
        if which("rg") is None:
            return None

        search_target = self._relative_to_root(root, base) if base != root else "."
        completed = subprocess.run(
            [
                "rg",
                "--line-number",
                "--no-heading",
                "--color",
                "never",
                "--fixed-strings",
                query,
                search_target,
            ],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode not in {0, 1}:
            return None

        hits: list[WorkspaceSearchHit] = []
        for raw_line in completed.stdout.splitlines():
            parts = raw_line.split(":", 2)
            if len(parts) != 3:
                continue
            file_path, line_number, line_text = parts
            hits.append(
                WorkspaceSearchHit(
                    path=file_path,
                    line_number=int(line_number),
                    line_text=line_text,
                )
            )
            if len(hits) > limit:
                break
        return hits

    def _search_with_python(
        self,
        *,
        root: Path,
        base: Path,
        query: str,
        limit: int,
    ) -> list[WorkspaceSearchHit]:
        hits: list[WorkspaceSearchHit] = []
        candidates = [base] if base.is_file() else sorted(base.rglob("*"))
        for candidate in candidates:
            if self._is_ignored(candidate) or not candidate.is_file():
                continue
            for line_number, raw_line in enumerate(
                candidate.read_text(encoding="utf-8", errors="replace").splitlines(),
                start=1,
            ):
                if query not in raw_line:
                    continue
                hits.append(
                    WorkspaceSearchHit(
                        path=self._relative_to_root(root, candidate),
                        line_number=line_number,
                        line_text=raw_line,
                    )
                )
                if len(hits) > limit:
                    return hits
        return hits
