#!/usr/bin/env python3
"""Render a longitudinal report from persisted OpenHive eval records."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import ensure_directory, read_history, resolve_repo_path  # noqa: E402


def build_history_report(
    *,
    pack_id: str,
    record_root: Path,
    limit: int = 10,
) -> str:
    history_path = record_root / "history" / f"{pack_id}.jsonl"
    rows = read_history(history_path)
    if not rows:
        return (
            f"# {pack_id}\n\n"
            "No evaluation history found yet.\n"
        )
    selected = rows[-limit:]
    latest = selected[-1]
    lines = [
        f"# {latest.get('display_name', pack_id)}",
        "",
        f"- Pack ID: `{pack_id}`",
        f"- Recorded runs: {len(rows)}",
        f"- Latest run: `{latest['run_id']}`",
        f"- Latest pass rate: {latest['counts']['pass_rate']}%",
        "",
        "## Recent Runs",
        "",
        "| Run ID | Label | Started | Pass rate | Passed | Failed | Skipped | Commit |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in reversed(selected):
        counts = row["counts"]
        git = row.get("git", {})
        commit = git.get("commit")
        commit_short = commit[:12] if isinstance(commit, str) and commit else "n/a"
        lines.append(
            "| "
            f"`{row['run_id']}` | {row.get('label') or 'default'} | {row['started_at']} | "
            f"{counts['pass_rate']}% | {counts['passed']} | {counts['failed']} | "
            f"{counts['skipped']} | `{commit_short}` |"
        )
    latest_delta = latest.get("delta")
    if latest_delta:
        lines.extend(
            [
                "",
                "## Latest Delta",
                "",
                f"- Previous run: `{latest_delta['previous_run_id']}`",
                f"- Pass rate delta: {latest_delta['pass_rate_delta']}pp",
                f"- Passed delta: {latest_delta['passed_delta']}",
                f"- Failed delta: {latest_delta['failed_delta']}",
                f"- Skipped delta: {latest_delta['skipped_delta']}",
            ]
        )
    for heading, key in (
        ("Role Rollup", "by_role"),
        ("Lane Rollup", "by_lane"),
        ("Capability Rollup", "by_capability"),
    ):
        lines.extend(
            [
                "",
                f"## {heading}",
                "",
                f"| {key.split('_')[1].title()} | Passed | Failed | Skipped | Pass rate |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for row in latest.get("rollups", {}).get(key, []):
            value_key = "role" if key == "by_role" else "lane" if key == "by_lane" else "capability"
            lines.append(
                f"| {row[value_key]} | {row['passed']} | {row['failed']} | {row['skipped']} | {row['pass_rate']}% |"
            )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack-id", required=True, help="Pack id to summarize.")
    parser.add_argument("--limit", type=int, default=10, help="Number of latest runs to include.")
    parser.add_argument(
        "--record-root",
        default=".artifacts/evals",
        help="Directory that contains the persisted eval run history.",
    )
    parser.add_argument(
        "--write",
        default="",
        help="Optional output path for the rendered markdown report.",
    )
    args = parser.parse_args(argv)

    report = build_history_report(
        pack_id=args.pack_id,
        record_root=resolve_repo_path(args.record_root),
        limit=args.limit,
    )
    if args.write:
        output_path = resolve_repo_path(args.write)
        ensure_directory(output_path.parent)
        output_path.write_text(report, encoding="utf-8")
        print(f"Wrote report to {output_path}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
