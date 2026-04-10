"""Bounded workspace file operations for governed dev tasks."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from difflib import unified_diff
from pathlib import Path
from shutil import which
from tempfile import NamedTemporaryFile


class WorkspacePathError(ValueError):
    """Raised when a requested workspace path is invalid or out of bounds."""


class WorkspaceMutationError(ValueError):
    """Raised when a requested workspace mutation is invalid or unsafe."""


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


@dataclass(frozen=True)
class WorkspaceWriteResult:
    """Normalized bounded file-write payload."""

    path: str
    created: bool
    overwritten: bool
    size_bytes: int
    preview: str
    truncated_preview: bool


@dataclass(frozen=True)
class WorkspacePatchResult:
    """Normalized deterministic patch payload."""

    path: str
    replacements: int
    size_bytes: int
    diff_preview: str
    truncated_preview: bool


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

    def write_file(
        self,
        *,
        workspace_root: str,
        writable_paths: list[str] | None,
        path: str,
        content: str,
        overwrite: bool = False,
        create_parents: bool = False,
        max_preview_bytes: int = 4_000,
    ) -> WorkspaceWriteResult:
        root = self.resolve_workspace_root(workspace_root)
        resolved = self.resolve_write_path(root, writable_paths=writable_paths, path=path)

        existed = resolved.exists()
        if existed and resolved.is_dir():
            raise WorkspaceMutationError(f"Workspace path {path!r} is a directory, not a file.")
        if existed and not overwrite:
            raise WorkspaceMutationError(f"Workspace path {path!r} already exists.")

        if not resolved.parent.exists():
            if not create_parents:
                raise WorkspaceMutationError(f"Parent directory for workspace path {path!r} does not exist.")
            resolved.parent.mkdir(parents=True, exist_ok=True)
        elif not resolved.parent.is_dir():
            raise WorkspaceMutationError(f"Parent directory for workspace path {path!r} is invalid.")

        self._atomic_write_text(resolved, content)
        preview, truncated_preview = self._truncate_text(content, max_bytes=max_preview_bytes)
        return WorkspaceWriteResult(
            path=self._relative_to_root(root, resolved),
            created=not existed,
            overwritten=existed,
            size_bytes=resolved.stat().st_size,
            preview=preview,
            truncated_preview=truncated_preview,
        )

    def patch_file(
        self,
        *,
        workspace_root: str,
        writable_paths: list[str] | None,
        path: str,
        search_text: str,
        replace_text: str,
        max_preview_bytes: int = 4_000,
    ) -> WorkspacePatchResult:
        if not search_text:
            raise WorkspaceMutationError("Patch search text must not be empty.")

        root = self.resolve_workspace_root(workspace_root)
        resolved = self.resolve_write_path(root, writable_paths=writable_paths, path=path)
        if not resolved.is_file():
            raise WorkspaceMutationError(f"Workspace path {path!r} is not a file.")

        original = resolved.read_text(encoding="utf-8", errors="replace")
        match_count = original.count(search_text)
        if match_count == 0:
            raise WorkspaceMutationError("Patch target text was not found.")
        if match_count != 1:
            raise WorkspaceMutationError("Patch target text matched multiple locations.")

        updated = original.replace(search_text, replace_text, 1)
        self._atomic_write_text(resolved, updated)

        diff_text = "\n".join(
            unified_diff(
                original.splitlines(),
                updated.splitlines(),
                fromfile=self._relative_to_root(root, resolved),
                tofile=self._relative_to_root(root, resolved),
                lineterm="",
            )
        )
        diff_preview, truncated_preview = self._truncate_text(diff_text, max_bytes=max_preview_bytes)
        return WorkspacePatchResult(
            path=self._relative_to_root(root, resolved),
            replacements=1,
            size_bytes=resolved.stat().st_size,
            diff_preview=diff_preview,
            truncated_preview=truncated_preview,
        )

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

    def resolve_write_path(
        self,
        workspace_root: Path,
        *,
        writable_paths: list[str] | None,
        path: str,
    ) -> Path:
        candidate = self.resolve_read_path(workspace_root, path)
        writable_roots = self._resolve_writable_roots(workspace_root, writable_paths)
        if any(self._is_writable_path(candidate, allowed_root) for allowed_root in writable_roots):
            return candidate
        raise WorkspacePathError(f"Workspace path {path!r} is not writable for this task.")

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

    def _resolve_writable_roots(self, workspace_root: Path, writable_paths: list[str] | None) -> list[Path]:
        raw_paths = list(writable_paths or [])
        if not raw_paths:
            return [workspace_root]
        return [self.resolve_read_path(workspace_root, item) for item in raw_paths]

    @staticmethod
    def _is_writable_path(candidate: Path, allowed_root: Path) -> bool:
        if candidate == allowed_root:
            return True
        if allowed_root.exists() and allowed_root.is_dir():
            return allowed_root in candidate.parents
        return False

    @staticmethod
    def _atomic_write_text(path: Path, content: str) -> None:
        temp_path: Path | None = None
        try:
            with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
                handle.write(content)
                temp_path = Path(handle.name)
            temp_path.replace(path)
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink(missing_ok=True)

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
