from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from filecmp import cmp
from pathlib import Path, PurePosixPath
from typing import Iterable, Sequence

REQUIRED_CONTEXT_FILES = [
    "index.md",
    "product-overview.md",
    "glossary.md",
    "capability-matrix.md",
    "plugin-skill-model.md",
    "public-architecture.md",
    "faq-source.md",
    "claims-policy.md",
]

OPTIONAL_CONTEXT_FILES = [
    "integrations-and-boundaries.md",
    "changelog-for-web-properties.md",
]

DANGEROUS_PHRASES = [
    r"\bfully autonomous\b",
    r"\bany workflow\b",
    r"\bsupports all\b",
    r"\bworks with everything\b",
    r"\benterprise-ready\b",
    r"\bsecure by default\b",
]

REQUIRED_INDEX_PHRASES = [
    "## Purpose",
    "## Source of Truth Rules",
    "## Read Order",
]

REQUIRED_CLAIMS_PHRASES = [
    "## Allowed",
    "## Not Allowed",
    "## Required Writer Behavior",
]

REQUIRED_GLOSSARY_PHRASES = [
    "# Glossary",
    "## HiveAgent",
    "## Plugin",
    "## Skill",
]


@dataclass(frozen=True)
class ValidationIssue:
    level: str
    path: Path
    message: str


@dataclass(frozen=True)
class SyncTarget:
    name: str
    path: Path


@dataclass(frozen=True)
class UpdateRule:
    name: str
    match: tuple[str, ...]
    must_update: tuple[str, ...]
    should_review: tuple[str, ...]
    sync_targets: tuple[str, ...]
    notes: tuple[str, ...]


@dataclass(frozen=True)
class ScanReport:
    changed_paths: tuple[str, ...]
    matched_rules: tuple[str, ...]
    must_update: tuple[str, ...]
    should_review: tuple[str, ...]
    sync_targets: tuple[str, ...]
    notes: tuple[str, ...]


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def public_context_dir() -> Path:
    return repo_root() / "docs" / "public-context"


def rules_path() -> Path:
    return public_context_dir() / "update-rules.json"


def report_path() -> Path:
    return public_context_dir() / "last-update-report.md"


def _python_executable() -> str:
    return shutil.which("python3") or sys.executable


def default_targets() -> dict[str, SyncTarget]:
    sibling_root = repo_root().parent
    return {
        "site": SyncTarget("site", sibling_root / "openhive-site" / "kb" / "product-context"),
        "marketplace": SyncTarget(
            "marketplace",
            sibling_root / "openhive-marketplace" / "kb" / "product-context",
        ),
    }


def file_names_to_sync(src: Path | None = None) -> list[str]:
    source = src or public_context_dir()
    names = list(REQUIRED_CONTEXT_FILES)
    for name in OPTIONAL_CONTEXT_FILES:
        if (source / name).is_file():
            names.append(name)
    return names


def missing_required_files(src: Path | None = None) -> list[str]:
    source = src or public_context_dir()
    missing: list[str] = []
    for name in REQUIRED_CONTEXT_FILES:
        if not (source / name).is_file():
            missing.append(name)
    return missing


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _check_required_phrases(path: Path, text: str, phrases: Sequence[str]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for phrase in phrases:
        if phrase not in text:
            issues.append(ValidationIssue("ERROR", path, f"missing required section or phrase: {phrase}"))
    return issues


def _check_markdown_title(path: Path, text: str) -> list[ValidationIssue]:
    stripped = text.lstrip()
    if not stripped.startswith("# "):
        return [ValidationIssue("ERROR", path, "file should start with a level-1 heading")]
    return []


def _check_empty_headings(path: Path, text: str) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        if line.startswith("#"):
            next_idx = idx + 1
            while next_idx < len(lines) and not lines[next_idx].strip():
                next_idx += 1
            if next_idx >= len(lines):
                issues.append(ValidationIssue("WARN", path, f"heading appears empty: {line}"))
    return issues


def _check_dangerous_phrases(path: Path, text: str) -> list[ValidationIssue]:
    if path.name in {"capability-matrix.md", "claims-policy.md"}:
        return []
    issues: list[ValidationIssue] = []
    for pattern in DANGEROUS_PHRASES:
        if re.search(pattern, text, flags=re.IGNORECASE):
            issues.append(ValidationIssue("WARN", path, f"contains risky phrase matching pattern: {pattern}"))
    return issues


def _validate_file(path: Path) -> list[ValidationIssue]:
    if not path.is_file():
        return []
    text = _read_text(path)
    issues: list[ValidationIssue] = []
    issues.extend(_check_markdown_title(path, text))
    issues.extend(_check_empty_headings(path, text))
    issues.extend(_check_dangerous_phrases(path, text))
    return issues


def validate_public_context(src: Path | None = None) -> list[ValidationIssue]:
    source = src or public_context_dir()
    issues: list[ValidationIssue] = []

    if not source.exists():
        return [ValidationIssue("ERROR", source, "public-context directory is missing")]
    if not source.is_dir():
        return [ValidationIssue("ERROR", source, "public-context path is not a directory")]

    missing = missing_required_files(source)
    if missing:
        return [ValidationIssue("ERROR", source / name, "missing required file") for name in missing]

    for name in file_names_to_sync(source):
        issues.extend(_validate_file(source / name))

    issues.extend(_check_required_phrases(source / "index.md", _read_text(source / "index.md"), REQUIRED_INDEX_PHRASES))
    issues.extend(
        _check_required_phrases(
            source / "claims-policy.md",
            _read_text(source / "claims-policy.md"),
            REQUIRED_CLAIMS_PHRASES,
        )
    )
    issues.extend(
        _check_required_phrases(
            source / "glossary.md",
            _read_text(source / "glossary.md"),
            REQUIRED_GLOSSARY_PHRASES,
        )
    )

    changelog = source / "changelog-for-web-properties.md"
    if not changelog.is_file():
        issues.append(ValidationIssue("WARN", changelog, "optional but recommended file is missing"))
    else:
        text = _read_text(changelog)
        if "## Entries" not in text:
            issues.append(ValidationIssue("WARN", changelog, "expected an '## Entries' section"))

    return issues


def issues_exit_code(issues: Sequence[ValidationIssue]) -> int:
    return 1 if any(issue.level == "ERROR" for issue in issues) else 0


def git_commit_sha(root: Path | None = None) -> str:
    repo = root or repo_root()
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return "UNKNOWN"
    return result.stdout.strip()


def synced_from_text(commit_sha: str) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    return "\n".join(
        [
            "# Synced From",
            "",
            "Source repo: openhive",
            "Source path: docs/public-context/",
            f"Source commit: {commit_sha}",
            f"Synced at: {timestamp}",
            "",
        ]
    )


def target_is_available(dest: Path) -> bool:
    repo_candidate = dest.parents[1]
    return repo_candidate.exists()


def target_missing_or_outdated(src: Path, dest: Path) -> bool:
    if not dest.exists():
        return True
    for name in file_names_to_sync(src):
        src_file = src / name
        dest_file = dest / name
        if not dest_file.is_file():
            return True
        if not cmp(src_file, dest_file, shallow=False):
            return True
    marker = dest / "SYNCED_FROM.md"
    return not marker.is_file()


def sync_public_context(src: Path, dest: Path, commit_sha: str) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for name in file_names_to_sync(src):
        shutil.copy2(src / name, dest / name)
    (dest / "SYNCED_FROM.md").write_text(synced_from_text(commit_sha), encoding="utf-8")


def load_rules(path: Path | None = None) -> list[UpdateRule]:
    source = path or rules_path()
    data = json.loads(source.read_text(encoding="utf-8"))
    rules: list[UpdateRule] = []
    for item in data.get("rules", []):
        rules.append(
            UpdateRule(
                name=item["name"],
                match=tuple(item.get("match", [])),
                must_update=tuple(item.get("must_update", [])),
                should_review=tuple(item.get("should_review", [])),
                sync_targets=tuple(item.get("sync_targets", [])),
                notes=tuple(item.get("notes", [])),
            )
        )
    return rules


def parse_status_lines(lines: Sequence[str]) -> list[str]:
    paths: list[str] = []
    for raw_line in lines:
        line = raw_line.rstrip("\n")
        if not line:
            continue
        path_fragment = line[3:] if len(line) > 3 else ""
        if " -> " in path_fragment:
            path_fragment = path_fragment.split(" -> ", 1)[1]
        normalized = path_fragment.strip()
        if normalized:
            paths.append(normalized)
    return sorted(set(paths))


def changed_paths_from_git_status(root: Path | None = None) -> list[str]:
    repo = root or repo_root()
    result = subprocess.run(
        ["git", "status", "--short", "--untracked-files=all"],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return []
    return parse_status_lines(result.stdout.splitlines())


def _matches(path: str, pattern: str) -> bool:
    return PurePosixPath(path).match(pattern)


def scan_changed_paths(changed_paths: Sequence[str], rules: Sequence[UpdateRule]) -> ScanReport:
    matched_rules: list[str] = []
    must_update: list[str] = []
    should_review: list[str] = []
    sync_targets: list[str] = []
    notes: list[str] = []

    for rule in rules:
        if any(_matches(path, pattern) for path in changed_paths for pattern in rule.match):
            matched_rules.append(rule.name)
            must_update.extend(rule.must_update)
            should_review.extend(rule.should_review)
            sync_targets.extend(rule.sync_targets)
            notes.extend(rule.notes)

    return ScanReport(
        changed_paths=tuple(sorted(set(changed_paths))),
        matched_rules=tuple(sorted(set(matched_rules))),
        must_update=tuple(sorted(set(must_update))),
        should_review=tuple(sorted(set(should_review))),
        sync_targets=tuple(sorted(set(sync_targets))),
        notes=tuple(sorted(set(notes))),
    )


def render_scan_report(report: ScanReport) -> str:
    lines = [
        "# Public Surface Update Report",
        "",
        f"Generated at: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')}",
        "",
        "## Changed Paths",
    ]
    if report.changed_paths:
        lines.extend(f"- `{path}`" for path in report.changed_paths)
    else:
        lines.append("- none detected")

    lines.extend(["", "## Matched Rules"])
    if report.matched_rules:
        lines.extend(f"- {name}" for name in report.matched_rules)
    else:
        lines.append("- none")

    lines.extend(["", "## Must Update"])
    if report.must_update:
        lines.extend(f"- `{path}`" for path in report.must_update)
    else:
        lines.append("- none")

    lines.extend(["", "## Should Review"])
    if report.should_review:
        lines.extend(f"- `{path}`" for path in report.should_review)
    else:
        lines.append("- none")

    lines.extend(["", "## Sync Targets"])
    if report.sync_targets:
        lines.extend(f"- `{target}`" for target in report.sync_targets)
    else:
        lines.append("- none")

    lines.extend(["", "## Notes"])
    if report.notes:
        lines.extend(f"- {note}" for note in report.notes)
    else:
        lines.append("- none")

    lines.append("")
    return "\n".join(lines)


def write_scan_report(report: ScanReport, path: Path | None = None) -> Path:
    target = path or report_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_scan_report(report), encoding="utf-8")
    return target


def run_validation_script() -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [_python_executable(), "scripts/validate_public_context.py"],
        cwd=repo_root(),
        check=False,
        capture_output=True,
        text=True,
    )


def iter_selected_targets(selector: str, targets: dict[str, SyncTarget]) -> Iterable[SyncTarget]:
    if selector == "all":
        return (targets[name] for name in ("site", "marketplace"))
    return (targets[selector],)
