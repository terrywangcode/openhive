#!/usr/bin/env python3
"""Generate a compact inventory snapshot for a file-backed knowledge base."""

from __future__ import annotations

import argparse
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Snapshot:
    total_markdown_files: int
    source_notes: int
    systems: int
    concepts: int
    flows: int
    decisions: int
    answers: int
    audits: int
    prompts: int
    templates: int
    status_counts: dict[str, int]


def _kb_files(kb_root: Path) -> list[Path]:
    return sorted(kb_root.rglob("*.md"))


def _status(path: Path) -> str | None:
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("Status:"):
            return line.split(":", 1)[1].strip()
    return None


def _snapshot(kb_root: Path) -> Snapshot:
    files = _kb_files(kb_root)
    status_counts = Counter()
    for path in files:
        status = _status(path)
        if status:
            status_counts[status] += 1
    return Snapshot(
        total_markdown_files=len(files),
        source_notes=sum(1 for p in files if "/wiki/sources/" in p.as_posix()),
        systems=sum(1 for p in files if "/wiki/systems/" in p.as_posix()),
        concepts=sum(1 for p in files if "/wiki/concepts/" in p.as_posix()),
        flows=sum(1 for p in files if "/wiki/flows/" in p.as_posix()),
        decisions=sum(1 for p in files if "/wiki/decisions/" in p.as_posix()),
        answers=sum(1 for p in files if "/outputs/answers/" in p.as_posix()),
        audits=sum(1 for p in files if "/outputs/audits/" in p.as_posix()),
        prompts=sum(1 for p in files if "/prompts/" in p.as_posix()),
        templates=sum(1 for p in files if "/templates/" in p.as_posix()),
        status_counts=dict(sorted(status_counts.items())),
    )


def _repo_relative_path(path: Path, repo_root: Path) -> str:
    return Path(os.path.relpath(path, repo_root)).as_posix()


def _markdown(snapshot: Snapshot, repo_root: Path, kb_root: Path) -> str:
    index_path = _repo_relative_path(kb_root / "wiki" / "indexes" / "index.md", repo_root)
    repo_map_path = _repo_relative_path(kb_root / "wiki" / "indexes" / "repo-map.md", repo_root)
    lines = [
        "# KB Snapshot",
        "",
        "## Inventory",
        "",
        f"- total markdown files: {snapshot.total_markdown_files}",
        f"- source notes: {snapshot.source_notes}",
        f"- systems: {snapshot.systems}",
        f"- concepts: {snapshot.concepts}",
        f"- flows: {snapshot.flows}",
        f"- decisions: {snapshot.decisions}",
        f"- answers: {snapshot.answers}",
        f"- audits: {snapshot.audits}",
        f"- prompts: {snapshot.prompts}",
        f"- templates: {snapshot.templates}",
        "",
        "## Status counts",
        "",
    ]
    for name, count in snapshot.status_counts.items():
        lines.append(f"- {name}: {count}")
    lines.extend(
        [
            "",
            "## Related KB pages",
            "",
            f"- [[index]] - `{index_path}`",
            f"- [[repo-map]] - `{repo_map_path}`",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=".", help="Target repo root; defaults to current directory")
    parser.add_argument("--kb-root", default="kb", help="KB root relative to repo root; defaults to kb")
    parser.add_argument("--write", action="store_true", help="Write the snapshot to outputs/audits/kb-snapshot.md")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    kb_root = (repo_root / args.kb_root).resolve()
    content = _markdown(_snapshot(kb_root), repo_root, kb_root)
    if not args.write:
        print(content)
        return 0

    out = kb_root / "outputs" / "audits" / "kb-snapshot.md"
    rendered = content + "\n"
    existing = out.read_text(encoding="utf-8") if out.exists() else None
    try:
        out.write_text(rendered, encoding="utf-8")
        print(f"Wrote {out}")
    except PermissionError:
        if existing == rendered:
            print(f"Snapshot unchanged; existing file already matches: {out}")
        else:
            print(f"Could not write {out}; emitting snapshot to stdout instead.")
            print()
            print(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
