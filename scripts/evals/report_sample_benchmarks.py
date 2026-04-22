#!/usr/bin/env python3
"""Render a consolidated markdown report for the benchmark sample packs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import ensure_directory, read_history, resolve_repo_path  # noqa: E402,I001


DEFAULT_PACK_IDS = (
    "gaia-smoke-samples",
    "terminal-bench-smoke-samples",
    "swebench-verified-smoke-samples",
)
DEFAULT_PROBE_PACK_IDS = (
    "gaia-memory-probes",
)


def build_sample_benchmark_report(
    *,
    pack_ids: list[str],
    probe_pack_ids: list[str],
    record_root: Path,
) -> str:
    latest_rows: list[dict[str, Any]] = []
    for pack_id in pack_ids:
        history_path = record_root / "history" / f"{pack_id}.jsonl"
        rows = read_history(history_path)
        if rows:
            latest_rows.append(rows[-1])
    probe_rows: list[dict[str, Any]] = []
    for pack_id in probe_pack_ids:
        history_path = record_root / "history" / f"{pack_id}.jsonl"
        rows = read_history(history_path)
        if rows:
            probe_rows.append(rows[-1])

    lines = [
        "# Benchmark Sample Report",
        "",
        f"- Sample packs requested: {len(pack_ids)}",
        f"- Sample packs found: {len(latest_rows)}",
        "",
    ]
    if not latest_rows:
        lines.append("No benchmark sample history found yet.")
        lines.append("")
        return "\n".join(lines)

    total_cases = sum(int(row["counts"]["total"]) for row in latest_rows)
    total_passed = sum(int(row["counts"]["passed"]) for row in latest_rows)
    total_failed = sum(int(row["counts"]["failed"]) for row in latest_rows)
    total_skipped = sum(int(row["counts"]["skipped"]) for row in latest_rows)
    aggregate_pass_rate = round((total_passed / total_cases) * 100, 2) if total_cases else 0.0
    latest_finished_at = max(str(row.get("finished_at", "")) for row in latest_rows)

    lines.extend(
        [
            "## Aggregate",
            "",
            f"- Latest finished run: `{latest_finished_at}`",
            f"- Total cases: {total_cases}",
            f"- Passed: {total_passed}",
            f"- Failed: {total_failed}",
            f"- Skipped: {total_skipped}",
            f"- Aggregate pass rate: {aggregate_pass_rate}%",
            "",
            "## Latest Pack Runs",
            "",
            "| Pack | Latest run | Label | Pass rate | Passed | Failed | Skipped | Commit |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for row in latest_rows:
        counts = row["counts"]
        git = row.get("git", {})
        commit = git.get("commit")
        commit_short = commit[:12] if isinstance(commit, str) and commit else "n/a"
        lines.append(
            "| "
            f"`{row['pack_id']}` | `{row['run_id']}` | {row.get('label') or 'default'} | "
            f"{counts['pass_rate']}% | {counts['passed']} | {counts['failed']} | {counts['skipped']} | "
            f"`{commit_short}` |"
        )

    lines.extend(
        [
            "",
            "## Per-Pack Highlights",
            "",
        ]
    )
    for row in latest_rows:
        counts = row["counts"]
        lines.extend(
            [
                f"### {row.get('display_name', row['pack_id'])}",
                "",
                f"- Pack ID: `{row['pack_id']}`",
                f"- Latest run: `{row['run_id']}`",
                f"- Pass rate: {counts['pass_rate']}% ({counts['passed']}/{counts['total']})",
            ]
        )
        delta = row.get("delta")
        if delta:
            lines.append(
                f"- Delta vs previous run: pass_rate {delta['pass_rate_delta']}pp, "
                f"passed {delta['passed_delta']}, failed {delta['failed_delta']}"
            )
        slowest = row.get("rollups", {}).get("slowest_cases", [])
        if slowest:
            case = slowest[0]
            lines.append(
                f"- Slowest latest case: `{case['case_id']}` at {case['duration_sec']}s ({case['status']})"
            )
        lines.append("")
    if probe_rows:
        lines.extend(
            [
                "## Probe Packs",
                "",
                "Probe packs are tracked separately from the green smoke aggregate because they capture current capability gaps or stretch behavior.",
                "",
                "| Pack | Latest run | Label | Pass rate | Passed | Failed | Skipped | Commit |",
                "| --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for row in probe_rows:
            counts = row["counts"]
            git = row.get("git", {})
            commit = git.get("commit")
            commit_short = commit[:12] if isinstance(commit, str) and commit else "n/a"
            lines.append(
                "| "
                f"`{row['pack_id']}` | `{row['run_id']}` | {row.get('label') or 'default'} | "
                f"{counts['pass_rate']}% | {counts['passed']} | {counts['failed']} | {counts['skipped']} | "
                f"`{commit_short}` |"
            )
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record-root", default=".artifacts/evals")
    parser.add_argument("--write", default=".artifacts/evals/sample-benchmark-report.md")
    parser.add_argument("--pack-id", action="append", default=[], help="Optional pack id override; repeatable.")
    parser.add_argument(
        "--probe-pack-id",
        action="append",
        default=[],
        help="Optional probe pack id override; repeatable.",
    )
    args = parser.parse_args(argv)

    pack_ids = args.pack_id or list(DEFAULT_PACK_IDS)
    probe_pack_ids = args.probe_pack_id or list(DEFAULT_PROBE_PACK_IDS)
    report = build_sample_benchmark_report(
        pack_ids=pack_ids,
        probe_pack_ids=probe_pack_ids,
        record_root=resolve_repo_path(args.record_root),
    )
    output_path = resolve_repo_path(args.write)
    ensure_directory(output_path.parent)
    output_path.write_text(report, encoding="utf-8")
    print(f"Wrote report to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
