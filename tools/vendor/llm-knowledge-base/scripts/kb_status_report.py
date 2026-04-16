#!/usr/bin/env python3
"""Lightweight integrity checks for a file-backed knowledge base."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path


VALID_STATUS_LABELS = {"current-state", "partial", "roadmap", "source-note"}
STATUS_RE = re.compile(r"^Status:\s*(.+?)\s*$", re.MULTILINE)
PATH_RE = re.compile(
    r"`((?:\.\./openhive-internal-docs|internal-docs|docs|server|web|packages|README\.md|kb)[^`\n]*)`"
)
WIKILINK_RE = re.compile(r"\[\[([^\]]+)\]\]")


@dataclass(frozen=True)
class Issue:
    level: str
    path: Path
    message: str


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _status_label(text: str) -> str | None:
    match = STATUS_RE.search(text)
    if match is None:
        return None
    return match.group(1).strip()


def _kb_files(kb_root: Path) -> list[Path]:
    return sorted(kb_root.rglob("*.md"))


def _check_statuses(files: list[Path], kb_root: Path) -> list[Issue]:
    issues: list[Issue] = []
    for path in files:
        text = _read_text(path)
        rel = path.relative_to(kb_root)
        if "wiki" not in rel.parts:
            continue
        status = _status_label(text)
        if status is None:
            issues.append(Issue("warn", path, "missing Status label"))
            continue
        if status not in VALID_STATUS_LABELS:
            issues.append(Issue("warn", path, f"unknown Status label: {status!r}"))
        if rel.parts[:2] == ("wiki", "sources") and status != "source-note":
            issues.append(Issue("warn", path, "source note should use Status: source-note"))
    return issues


def _normalize_link_target(repo_root: Path, target: str) -> Path | None:
    clean = target.strip()
    if clean.startswith("http://") or clean.startswith("https://"):
        return None
    if ":" in clean and clean.split(":", 1)[1].isdigit():
        clean = clean.split(":", 1)[0]
    if "#" in clean:
        clean = clean.split("#", 1)[0]
    return repo_root / clean


def _check_links(files: list[Path], repo_root: Path) -> tuple[list[Issue], dict[Path, set[Path]]]:
    issues: list[Issue] = []
    backlinks: dict[Path, set[Path]] = defaultdict(set)
    for path in files:
        text = _read_text(path)
        for raw in PATH_RE.findall(text):
            target = _normalize_link_target(repo_root, raw)
            if target is None:
                continue
            if not target.exists():
                issues.append(Issue("warn", path, f"missing referenced path: {raw}"))
                continue
            backlinks[target.resolve()].add(path.resolve())
    return issues, backlinks


def _wikilink_graph(files: list[Path]) -> tuple[dict[Path, set[Path]], dict[Path, set[Path]]]:
    by_stem: dict[str, list[Path]] = defaultdict(list)
    outgoing: dict[Path, set[Path]] = defaultdict(set)
    incoming: dict[Path, set[Path]] = defaultdict(set)
    for path in files:
        by_stem[path.stem].append(path.resolve())

    for path in files:
        text = _read_text(path)
        for raw in WIKILINK_RE.findall(text):
            stem = raw.split("|", 1)[0].split("#", 1)[0].strip()
            if not stem:
                continue
            matches = by_stem.get(stem, [])
            if len(matches) != 1:
                continue
            target = matches[0]
            source = path.resolve()
            if target == source:
                continue
            outgoing[source].add(target)
            incoming[target].add(source)
    return outgoing, incoming


def _check_orphan_source_notes(files: list[Path], backlinks: dict[Path, set[Path]], kb_root: Path) -> list[Issue]:
    issues: list[Issue] = []
    for path in files:
        rel = path.relative_to(kb_root)
        if rel.parts[:2] != ("wiki", "sources"):
            continue
        refs = backlinks.get(path.resolve(), set())
        if not [item for item in refs if item != path.resolve()]:
            issues.append(Issue("warn", path, "source note has no inbound references from other KB pages"))
    return issues


def _strict_checks(files: list[Path], backlinks: dict[Path, set[Path]], kb_root: Path) -> list[Issue]:
    issues: list[Issue] = []
    status_counts = Counter()
    wikilink_outgoing, wikilink_incoming = _wikilink_graph(files)
    for path in files:
        text = _read_text(path)
        rel = path.relative_to(kb_root)

        if rel.parts[:2] == ("outputs", "answers"):
            refs = backlinks.get(path.resolve(), set())
            if not [item for item in refs if item != path.resolve()]:
                issues.append(Issue("warn", path, "answer file has no inbound references"))

        if rel.parts[:2] == ("outputs", "audits"):
            refs = backlinks.get(path.resolve(), set())
            if not [item for item in refs if item != path.resolve()]:
                issues.append(Issue("warn", path, "audit file has no inbound references"))

        if "wiki" in rel.parts and rel.parts[:2] != ("wiki", "sources"):
            if "## Related pages" not in text and "## Related evidence" not in text:
                issues.append(Issue("warn", path, "wiki page has no related-pages/evidence section"))
            if not WIKILINK_RE.search(text):
                issues.append(Issue("warn", path, "wiki page has no Obsidian wikilinks"))

        if rel.parts[:2] in {("outputs", "answers"), ("outputs", "audits")}:
            if path.name != "kb-snapshot.md" and not WIKILINK_RE.search(text):
                issues.append(Issue("warn", path, "output file has no Obsidian wikilinks"))

        if rel.parts[:1] in {("wiki",), ("outputs",), ("prompts",), ("templates",)}:
            resolved = path.resolve()
            if not wikilink_outgoing.get(resolved) and not wikilink_incoming.get(resolved):
                issues.append(Issue("warn", path, "KB note is isolated in the Obsidian wikilink graph"))

        if "wiki" in rel.parts:
            status = _status_label(text)
            if status:
                status_counts[status] += 1

    if status_counts.get("partial", 0) > 6:
        issues.append(Issue("warn", kb_root / "wiki/indexes/index.md", f"high number of partial pages: {status_counts['partial']}"))
    return issues


def _print_report(issues: list[Issue], json_mode: bool) -> int:
    if json_mode:
        print(json.dumps([issue.__dict__ | {"path": str(issue.path)} for issue in issues], indent=2))
        return 0 if not issues else 1
    if not issues:
        print("KB check passed: no issues found.")
        return 0
    print("KB check found issues:")
    for issue in issues:
        print(f"- [{issue.level}] {issue.path}: {issue.message}")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=".", help="Target repo root; defaults to current directory")
    parser.add_argument("--kb-root", default="kb", help="KB root relative to repo root; defaults to kb")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output")
    parser.add_argument("--strict", action="store_true", help="Enable stronger backlink and hygiene checks")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    kb_root = (repo_root / args.kb_root).resolve()
    files = _kb_files(kb_root)
    issues: list[Issue] = []
    issues.extend(_check_statuses(files, kb_root))
    link_issues, backlinks = _check_links(files, repo_root)
    issues.extend(link_issues)
    issues.extend(_check_orphan_source_notes(files, backlinks, kb_root))
    if args.strict:
        issues.extend(_strict_checks(files, backlinks, kb_root))
    issues.sort(key=lambda item: (str(item.path), item.message))
    return _print_report(issues, args.json)


if __name__ == "__main__":
    raise SystemExit(main())
