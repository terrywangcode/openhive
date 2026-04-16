#!/usr/bin/env python3
"""Release-oriented trust-boundary verification for OpenHive."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEST_TARGETS = (
    "server/tests/test_agent/test_memory_search.py::test_text_embedder_uses_fallback_without_reading_settings",
    "server/tests/test_agent/test_tools/test_project_command_executor.py::test_rejects_vendor_api_egress_even_when_allowlisted",
    "server/tests/test_container/test_agent_runtime_bootstrap.py::test_build_agent_runtime_from_env_uses_relay_without_plaintext_api_key",
    "server/tests/test_container/test_sandbox_command_api.py::test_command_api_rejects_vendor_registry_even_when_allowlisted",
    "server/tests/test_pool/test_local_pool.py::test_get_or_create_uses_relay_without_passing_api_key",
    "server/tests/test_container/test_local_agent_runtime.py::test_local_subprocess_runtime_scrubs_sensitive_parent_env_by_default",
    "server/tests/test_container/test_dev_task_backends.py::test_codex_adapter_scrubs_sensitive_env_before_launch",
    "server/tests/test_container/test_dev_task_backends.py::test_codex_adapter_artifacts_do_not_capture_scrubbed_secret_env",
    "server/tests/test_k8s/test_manifests.py::TestNetworkPolicies::test_agent_policy_has_no_external_ipblock_egress",
)
DEFAULT_SCAN_PATHS = (
    REPO_ROOT / "scripts" / "verify" / "fixtures" / "trust_boundary_scan" / "clean",
)
DEFAULT_TEXT_SUFFIXES = {
    ".json",
    ".log",
    ".md",
    ".patch",
    ".py",
    ".sh",
    ".txt",
    ".yaml",
    ".yml",
}
LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("openai-key", re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")),
    ("token-assignment", re.compile(r"\btoken\s*[:=]\s*[A-Za-z0-9._-]{8,}\b", re.IGNORECASE)),
    ("password-assignment", re.compile(r"\bpassword\s*[:=]\s*[^\s]+", re.IGNORECASE)),
)


@dataclass(frozen=True)
class TrustBoundaryIssue:
    name: str
    detail: str


def build_pytest_command(
    *,
    python_executable: str,
    targets: Sequence[str] = DEFAULT_TEST_TARGETS,
) -> list[str]:
    return [python_executable, "-m", "pytest", *targets, "-q"]


def default_scan_paths() -> list[Path]:
    return [path.resolve() for path in DEFAULT_SCAN_PATHS]


def _iter_candidate_files(paths: Sequence[Path]) -> Iterable[Path]:
    for path in paths:
        if path.is_file():
            yield path
            continue
        if path.is_dir():
            for candidate in path.rglob("*"):
                if candidate.is_file():
                    yield candidate


def _should_scan_file(path: Path) -> bool:
    return path.suffix.lower() in DEFAULT_TEXT_SUFFIXES


def scan_paths_for_secret_leaks(paths: Sequence[Path]) -> list[TrustBoundaryIssue]:
    issues: list[TrustBoundaryIssue] = []
    for path in _iter_candidate_files(paths):
        if not _should_scan_file(path):
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for name, pattern in LEAK_PATTERNS:
            match = pattern.search(content)
            if match:
                issues.append(
                    TrustBoundaryIssue(
                        name=f"secret-leak:{name}",
                        detail=f"{path}: matched {match.group(0)!r}",
                    )
                )
    return issues


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--python-executable",
        default=sys.executable,
        help="Python executable to use for the targeted pytest run.",
    )
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="Skip the targeted trust-boundary pytest checks and only run leak scans.",
    )
    parser.add_argument(
        "--scan-path",
        action="append",
        default=[],
        help="Optional file or directory to scan for secret-leak patterns. May be passed multiple times.",
    )
    args = parser.parse_args(argv)

    if not args.skip_tests:
        command = build_pytest_command(python_executable=args.python_executable)
        completed = subprocess.run(command, cwd=REPO_ROOT, check=False)
        if completed.returncode != 0:
            return completed.returncode

    scan_paths = [Path(raw).resolve() for raw in args.scan_path]
    if not scan_paths:
        scan_paths = default_scan_paths()
    issues = scan_paths_for_secret_leaks(scan_paths)
    if issues:
        print(f"Trust-boundary verification found {len(issues)} issue(s):")
        for issue in issues:
            print()
            print(f"{issue.name}: {issue.detail}")
        return 1

    checked = ", ".join(str(path) for path in scan_paths) if scan_paths else "no leak-scan paths"
    print(f"Trust-boundary verification passed ({checked}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
