#!/usr/bin/env python3
"""One-click helper for public-context scan, validation, and sync workflows."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from public_surfaces_common import (
    changed_paths_from_git_status,
    load_rules,
    render_scan_report,
    run_validation_script,
    scan_changed_paths,
    write_scan_report,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=["scan", "validate", "sync", "all"],
        help="Workflow step to run.",
    )
    parser.add_argument(
        "--changed-path",
        action="append",
        default=[],
        help="Override detected changed paths with explicit repo-relative paths. May be passed multiple times.",
    )
    parser.add_argument(
        "--write-report",
        action="store_true",
        help="Write the scan report to docs/public-context/last-update-report.md.",
    )
    parser.add_argument(
        "--target",
        choices=["site", "marketplace", "all"],
        default="all",
        help="Downstream sync target to operate on for sync/all commands.",
    )
    parser.add_argument(
        "--strict-targets",
        action="store_true",
        help="Fail if a selected downstream repo is missing.",
    )
    parser.add_argument("--site-root", type=Path, help="Override the root of the openhive-site repo.")
    parser.add_argument(
        "--marketplace-root",
        type=Path,
        help="Override the root of the openhive-marketplace repo.",
    )
    return parser.parse_args()


def determine_changed_paths(explicit_paths: list[str]) -> list[str]:
    if explicit_paths:
        return sorted(set(explicit_paths))
    return changed_paths_from_git_status()


def run_scan(args: argparse.Namespace) -> int:
    report = scan_changed_paths(determine_changed_paths(args.changed_path), load_rules())
    print(render_scan_report(report), flush=True)
    if args.write_report:
        report_file = write_scan_report(report)
        print(f"wrote report: {report_file}", flush=True)
    return 0


def run_validate() -> int:
    result = run_validation_script()
    if result.stdout:
        print(result.stdout, end="", flush=True)
    if result.stderr:
        print(result.stderr, end="", flush=True)
    return result.returncode


def run_sync(args: argparse.Namespace) -> int:
    command = ["python3", "scripts/sync_public_context.py", "--write", "--target", args.target]
    if args.strict_targets:
        command.append("--strict-targets")
    if args.site_root is not None:
        command.extend(["--site-root", str(args.site_root)])
    if args.marketplace_root is not None:
        command.extend(["--marketplace-root", str(args.marketplace_root)])
    result = subprocess.run(
        command,
        cwd=Path(__file__).resolve().parent.parent,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.stdout:
        print(result.stdout, end="", flush=True)
    if result.stderr:
        print(result.stderr, end="", flush=True)
    return result.returncode


def run_all(args: argparse.Namespace) -> int:
    report = scan_changed_paths(determine_changed_paths(args.changed_path), load_rules())
    print(render_scan_report(report), flush=True)
    report_file = write_scan_report(report)
    print(f"wrote report: {report_file}", flush=True)

    validate_exit = run_validate()
    if validate_exit != 0:
        return validate_exit

    sync_exit = run_sync(args)
    return sync_exit


def main() -> int:
    args = parse_args()

    if args.command == "scan":
        return run_scan(args)
    if args.command == "validate":
        return run_validate()
    if args.command == "sync":
        return run_sync(args)
    return run_all(args)


if __name__ == "__main__":
    raise SystemExit(main())
