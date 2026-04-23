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
    "gaia-tool-use-samples",
    "keeper-web-smoke-samples",
    "keeper-web-tool-use-samples",
    "terminal-bench-artifact-workflow-samples",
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
        top_capabilities = _format_rollup_summary(row.get("rollups", {}).get("by_capability", []), key="capability")
        if top_capabilities:
            lines.append(f"- Capability snapshot: {top_capabilities}")
        lines.append("")
    capability_rows = _aggregate_rollup_rows(latest_rows, rollup_key="by_capability", field_name="capability")
    if capability_rows:
        lines.extend(
            [
                "## Capability Snapshot",
                "",
                "| Capability | Passed | Failed | Skipped | Pass rate |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for row in capability_rows:
            lines.append(
                f"| {row['capability']} | {row['passed']} | {row['failed']} | {row['skipped']} | {row['pass_rate']}% |"
            )
        lines.append("")
    if probe_rows:
        lines.extend(
            [
                "## Probe Packs",
                "",
                (
                    "Probe packs are tracked separately from the green smoke aggregate because they "
                    "capture current capability gaps or stretch behavior."
                ),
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


def _aggregate_rollup_rows(
    rows: list[dict[str, Any]],
    *,
    rollup_key: str,
    field_name: str,
) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, int]] = {}
    for row in rows:
        for item in row.get("rollups", {}).get(rollup_key, []):
            value = item.get(field_name)
            if not isinstance(value, str) or not value:
                continue
            bucket = buckets.setdefault(value, {"passed": 0, "failed": 0, "skipped": 0})
            bucket["passed"] += int(item.get("passed", 0))
            bucket["failed"] += int(item.get("failed", 0))
            bucket["skipped"] += int(item.get("skipped", 0))
    result: list[dict[str, Any]] = []
    for key in sorted(buckets):
        bucket = buckets[key]
        executed = bucket["passed"] + bucket["failed"]
        pass_rate = round((bucket["passed"] / executed) * 100, 2) if executed else 0.0
        result.append(
            {
                field_name: key,
                "passed": bucket["passed"],
                "failed": bucket["failed"],
                "skipped": bucket["skipped"],
                "pass_rate": pass_rate,
            }
        )
    return result


def _format_rollup_summary(rows: list[dict[str, Any]], *, key: str) -> str:
    if not rows:
        return ""
    ordered = sorted(rows, key=lambda item: (-float(item.get("pass_rate", 0.0)), str(item.get(key, ""))))
    return ", ".join(f"{item[key]} {item['pass_rate']}%" for item in ordered[:3] if isinstance(item.get(key), str))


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
