#!/usr/bin/env python3
"""Sync docs/public-context into sibling public-web repositories."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from public_surfaces_common import (
    default_targets,
    git_commit_sha,
    iter_selected_targets,
    public_context_dir,
    sync_public_context,
    target_is_available,
    target_missing_or_outdated,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Check whether target repos are in sync.")
    mode.add_argument("--write", action="store_true", help="Write files into target repos.")
    parser.add_argument("--target", choices=["site", "marketplace", "all"], default="all")
    parser.add_argument("--strict-targets", action="store_true", help="Fail when a target repo is unavailable.")
    parser.add_argument("--site-root", type=Path, help="Override the root of the openhive-site repo.")
    parser.add_argument(
        "--marketplace-root",
        type=Path,
        help="Override the root of the openhive-marketplace repo.",
    )
    return parser.parse_args()


def resolve_targets(args: argparse.Namespace):
    targets = default_targets()
    if args.site_root is not None:
        targets["site"] = targets["site"].__class__(
            name="site",
            path=args.site_root.resolve() / "kb" / "product-context",
        )
    if args.marketplace_root is not None:
        targets["marketplace"] = targets["marketplace"].__class__(
            name="marketplace",
            path=args.marketplace_root.resolve() / "kb" / "product-context",
        )
    return targets


def main() -> int:
    args = parse_args()
    source = public_context_dir()
    targets = resolve_targets(args)
    commit_sha = git_commit_sha()
    has_outdated = False
    missing_targets = False

    for target in iter_selected_targets(args.target, targets):
        if not target_is_available(target.path):
            message = f"{target.name}: SKIPPED -> {target.path} (target repo not found)"
            print(message)
            missing_targets = True
            continue

        outdated = target_missing_or_outdated(source, target.path)
        status = "OUTDATED" if outdated else "OK"
        print(f"{target.name}: {status} -> {target.path}")
        has_outdated = has_outdated or outdated

        if args.write:
            sync_public_context(source, target.path, commit_sha)
            print(f"{target.name}: synced")

    if args.strict_targets and missing_targets:
        return 2
    if args.check and has_outdated:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
