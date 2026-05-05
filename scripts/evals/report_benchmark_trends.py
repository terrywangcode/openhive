#!/usr/bin/env python3
"""Render a cross-pack benchmark trend report from persisted OpenHive eval history."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import ensure_directory, read_history, resolve_repo_path  # noqa: E402,I001
from report_sample_benchmarks import (  # noqa: E402
    DEFAULT_PACK_IDS as DEFAULT_SAMPLE_PACK_IDS,
    DEFAULT_PROBE_PACK_IDS,
)

DEFAULT_PACK_IDS = (
    "openhive-agent-scenarios",
    "openhive-dogfooding-core",
    "openhive-customer-signal-triage",
    "openhive-customer-delivery-risk",
    *DEFAULT_SAMPLE_PACK_IDS,
)


def build_benchmark_trend_report(
    *,
    pack_ids: list[str],
    probe_pack_ids: list[str],
    record_root: Path,
    limit: int,
) -> str:
    stable_histories = _load_histories(pack_ids=pack_ids, record_root=record_root)
    probe_histories = _load_histories(pack_ids=probe_pack_ids, record_root=record_root)
    stable_snapshots = [_build_pack_snapshot(pack_id, rows, limit) for pack_id, rows in stable_histories]
    probe_snapshots = [_build_pack_snapshot(pack_id, rows, limit) for pack_id, rows in probe_histories]

    lines = [
        "# Benchmark Trend Report",
        "",
        f"- Stable packs requested: {len(pack_ids)}",
        f"- Stable packs found: {len(stable_snapshots)}",
        f"- Probe packs requested: {len(probe_pack_ids)}",
        f"- Probe packs found: {len(probe_snapshots)}",
        f"- Recent run window per pack: {limit}",
        "",
    ]
    if not stable_snapshots and not probe_snapshots:
        lines.append("No benchmark history found yet.")
        lines.append("")
        return "\n".join(lines)

    if stable_snapshots:
        latest_finished_at = max(snapshot["latest_finished_at"] for snapshot in stable_snapshots)
        aggregate_cases = sum(snapshot["latest_counts"]["total"] for snapshot in stable_snapshots)
        aggregate_passed = sum(snapshot["latest_counts"]["passed"] for snapshot in stable_snapshots)
        aggregate_failed = sum(snapshot["latest_counts"]["failed"] for snapshot in stable_snapshots)
        aggregate_skipped = sum(snapshot["latest_counts"]["skipped"] for snapshot in stable_snapshots)
        aggregate_pass_rate = round((aggregate_passed / aggregate_cases) * 100, 2) if aggregate_cases else 0.0
        lines.extend(
            [
                "## Stable Snapshot",
                "",
                f"- Latest finished run across stable packs: `{latest_finished_at}`",
                f"- Stable aggregate pass rate: {aggregate_pass_rate}%",
                (
                    "- Latest stable cases: "
                    f"{aggregate_cases} total / {aggregate_passed} passed / "
                    f"{aggregate_failed} failed / {aggregate_skipped} skipped"
                ),
                "",
                "| Pack | Latest run | Pass rate | Delta | Recent avg | Runs | Commit |",
                "| --- | --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for snapshot in stable_snapshots:
            delta = snapshot["delta_text"]
            lines.append(
                "| "
                f"`{snapshot['pack_id']}` | `{snapshot['latest_run_id']}` | "
                f"{snapshot['latest_counts']['pass_rate']}% | {delta} | "
                f"{snapshot['recent_average_pass_rate']}% | {snapshot['recorded_runs']} | "
                f"`{snapshot['commit_short']}` |"
            )
        lines.append("")
        capability_snapshot = _aggregate_rollup_snapshot(
            stable_snapshots,
            rollup_key="by_capability",
            field_name="capability",
        )
        if capability_snapshot:
            lines.extend(
                [
                    "## Stable Capability Snapshot",
                    "",
                    "| Capability | Passed | Failed | Skipped | Pass rate |",
                    "| --- | ---: | ---: | ---: | ---: |",
                ]
            )
            for row in capability_snapshot:
                lines.append(
                    "| "
                    f"{row['capability']} | {row['passed']} | {row['failed']} | "
                    f"{row['skipped']} | {row['pass_rate']}% |"
                )
            lines.append("")
        _append_recent_run_tables(lines, stable_snapshots, heading="Stable Pack History")

    if probe_snapshots:
        lines.extend(
            [
                "## Probe Snapshot",
                "",
                (
                    "Probe packs stay separate from the stable aggregate so stretch-case regressions "
                    "remain visible without diluting the green smoke baseline."
                ),
                "",
                "| Pack | Latest run | Pass rate | Delta | Recent avg | Runs | Commit |",
                "| --- | --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for snapshot in probe_snapshots:
            lines.append(
                "| "
                f"`{snapshot['pack_id']}` | `{snapshot['latest_run_id']}` | "
                f"{snapshot['latest_counts']['pass_rate']}% | {snapshot['delta_text']} | "
                f"{snapshot['recent_average_pass_rate']}% | {snapshot['recorded_runs']} | "
                f"`{snapshot['commit_short']}` |"
            )
        lines.append("")
        capability_snapshot = _aggregate_rollup_snapshot(
            probe_snapshots,
            rollup_key="by_capability",
            field_name="capability",
        )
        if capability_snapshot:
            lines.extend(
                [
                    "## Probe Capability Snapshot",
                    "",
                    "| Capability | Passed | Failed | Skipped | Pass rate |",
                    "| --- | ---: | ---: | ---: | ---: |",
                ]
            )
            for row in capability_snapshot:
                lines.append(
                    "| "
                    f"{row['capability']} | {row['passed']} | {row['failed']} | "
                    f"{row['skipped']} | {row['pass_rate']}% |"
                )
            lines.append("")
        _append_recent_run_tables(lines, probe_snapshots, heading="Probe Pack History")

    return "\n".join(lines)


def _append_recent_run_tables(lines: list[str], snapshots: list[dict[str, Any]], *, heading: str) -> None:
    lines.extend([f"## {heading}", ""])
    for snapshot in snapshots:
        capability_snapshot = _format_rollup_summary(
            snapshot["latest_rollups"].get("by_capability", []),
            key="capability",
        ) or "n/a"
        lines.extend(
            [
                f"### {snapshot['display_name']}",
                "",
                f"- Pack ID: `{snapshot['pack_id']}`",
                f"- Recorded runs: {snapshot['recorded_runs']}",
                f"- Latest run: `{snapshot['latest_run_id']}`",
                f"- Latest pass rate: {snapshot['latest_counts']['pass_rate']}%",
                f"- Recent average pass rate: {snapshot['recent_average_pass_rate']}%",
                f"- Capability snapshot: {capability_snapshot}",
                "",
                "| Run ID | Label | Finished | Pass rate | Passed | Failed | Skipped | Commit |",
                "| --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for row in snapshot["recent_rows"]:
            counts = row["counts"]
            git = row.get("git", {})
            commit = git.get("commit")
            commit_short = commit[:12] if isinstance(commit, str) and commit else "n/a"
            lines.append(
                "| "
                f"`{row['run_id']}` | {row.get('label') or 'default'} | "
                f"{row.get('finished_at', '')} | {counts['pass_rate']}% | "
                f"{counts['passed']} | {counts['failed']} | {counts['skipped']} | "
                f"`{commit_short}` |"
            )
        lines.append("")


def _load_histories(*, pack_ids: list[str], record_root: Path) -> list[tuple[str, list[dict[str, Any]]]]:
    histories: list[tuple[str, list[dict[str, Any]]]] = []
    for pack_id in pack_ids:
        rows = read_history(record_root / "history" / f"{pack_id}.jsonl")
        if rows:
            histories.append((pack_id, rows))
    return histories


def _build_pack_snapshot(pack_id: str, rows: list[dict[str, Any]], limit: int) -> dict[str, Any]:
    recent_rows = rows[-limit:]
    latest = recent_rows[-1]
    recent_average_pass_rate = round(
        sum(float(row["counts"]["pass_rate"]) for row in recent_rows) / len(recent_rows),
        2,
    )
    git = latest.get("git", {})
    commit = git.get("commit")
    delta = latest.get("delta")
    return {
        "pack_id": pack_id,
        "display_name": latest.get("display_name", pack_id),
        "recorded_runs": len(rows),
        "latest_run_id": latest["run_id"],
        "latest_finished_at": str(latest.get("finished_at", "")),
        "latest_counts": latest["counts"],
        "recent_average_pass_rate": recent_average_pass_rate,
        "recent_rows": list(reversed(recent_rows)),
        "latest_rollups": latest.get("rollups", {}),
        "delta_text": f"{delta['pass_rate_delta']}pp" if isinstance(delta, dict) else "n/a",
        "commit_short": commit[:12] if isinstance(commit, str) and commit else "n/a",
    }


def _aggregate_rollup_snapshot(
    snapshots: list[dict[str, Any]],
    *,
    rollup_key: str,
    field_name: str,
) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, int]] = {}
    for snapshot in snapshots:
        for row in snapshot.get("latest_rollups", {}).get(rollup_key, []):
            value = row.get(field_name)
            if not isinstance(value, str) or not value:
                continue
            bucket = buckets.setdefault(value, {"passed": 0, "failed": 0, "skipped": 0})
            bucket["passed"] += int(row.get("passed", 0))
            bucket["failed"] += int(row.get("failed", 0))
            bucket["skipped"] += int(row.get("skipped", 0))
    results: list[dict[str, Any]] = []
    for key in sorted(buckets):
        bucket = buckets[key]
        executed = bucket["passed"] + bucket["failed"]
        pass_rate = round((bucket["passed"] / executed) * 100, 2) if executed else 0.0
        results.append(
            {
                field_name: key,
                "passed": bucket["passed"],
                "failed": bucket["failed"],
                "skipped": bucket["skipped"],
                "pass_rate": pass_rate,
            }
        )
    return results


def _format_rollup_summary(rows: list[dict[str, Any]], *, key: str) -> str:
    if not rows:
        return ""
    ordered = sorted(rows, key=lambda item: (-float(item.get("pass_rate", 0.0)), str(item.get(key, ""))))
    return ", ".join(f"{item[key]} {item['pass_rate']}%" for item in ordered[:3] if isinstance(item.get(key), str))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record-root", default=".artifacts/evals")
    parser.add_argument("--write", default=".artifacts/evals/benchmark-trend-report.md")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--pack-id", action="append", default=[], help="Optional stable pack id override; repeatable.")
    parser.add_argument(
        "--probe-pack-id",
        action="append",
        default=[],
        help="Optional probe pack id override; repeatable.",
    )
    args = parser.parse_args(argv)

    pack_ids = args.pack_id or list(DEFAULT_PACK_IDS)
    probe_pack_ids = args.probe_pack_id or list(DEFAULT_PROBE_PACK_IDS)
    report = build_benchmark_trend_report(
        pack_ids=pack_ids,
        probe_pack_ids=probe_pack_ids,
        record_root=resolve_repo_path(args.record_root),
        limit=args.limit,
    )
    output_path = resolve_repo_path(args.write)
    ensure_directory(output_path.parent)
    output_path.write_text(report, encoding="utf-8")
    print(f"Wrote report to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
