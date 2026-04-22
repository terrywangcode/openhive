#!/usr/bin/env python3
"""Run a repeatable OpenHive evaluation pack and persist longitudinal records."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (  # noqa: E402
    append_history,
    display_path,
    ensure_directory,
    git_metadata,
    load_cases,
    load_pack,
    parse_metadata,
    read_history,
    repo_root,
    resolve_repo_path,
    slugify,
    utc_now_iso,
)


def run_pack(
    *,
    pack_path: Path,
    label: str | None = None,
    metadata: dict[str, str] | None = None,
    record_root_override: str | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    base = repo_root() if root is None else root
    pack = load_pack(pack_path, root=base)
    cases = load_cases(pack, root=base)
    record_root = resolve_repo_path(record_root_override or pack.record_root, root=base)
    history_path = record_root / "history" / f"{pack.pack_id}.jsonl"
    previous_entries = read_history(history_path)
    previous_entry = previous_entries[-1] if previous_entries else None

    started_at = utc_now_iso()
    timestamp_slug = started_at.replace(":", "").replace("-", "").replace("+00:00", "z")
    run_label = slugify(label) if label else "default"
    run_id = f"{timestamp_slug}-{pack.pack_id}-{run_label}"
    run_dir = ensure_directory(record_root / pack.pack_id / run_id)
    cases_dir = ensure_directory(run_dir / "cases")

    results: list[dict[str, Any]] = []
    for case in cases:
        results.append(
            _run_case(
                case=case,
                pack_timeout_sec=pack.default_timeout_sec,
                cases_dir=cases_dir,
                root=base,
            )
        )

    finished_at = utc_now_iso()
    summary = _build_summary(
        pack_id=pack.pack_id,
        display_name=pack.display_name,
        description=pack.description,
        started_at=started_at,
        finished_at=finished_at,
        label=label,
        metadata=metadata or {},
        results=results,
        git=git_metadata(root=base),
        previous_entry=previous_entry,
    )
    payload = {
        "pack": {
            "pack_id": pack.pack_id,
            "display_name": pack.display_name,
            "description": pack.description,
            "dataset_path": pack.dataset_path,
            "default_timeout_sec": pack.default_timeout_sec,
        },
        "run": {
            "run_id": run_id,
            "label": label,
            "started_at": started_at,
            "finished_at": finished_at,
            "record_root": display_path(record_root, root=base),
        },
        "metadata": metadata or {},
        "git": summary["git"],
        "summary": summary["counts"],
        "rollups": summary["rollups"],
        "delta": summary["delta"],
        "results": results,
    }
    (run_dir / "results.json").write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
    (run_dir / "results.jsonl").write_text(
        "\n".join(json.dumps(item, ensure_ascii=True, sort_keys=True) for item in results) + "\n",
        encoding="utf-8",
    )
    (run_dir / "summary.md").write_text(_render_summary_markdown(payload), encoding="utf-8")

    history_entry = {
        "run_id": run_id,
        "pack_id": pack.pack_id,
        "display_name": pack.display_name,
        "label": label,
        "started_at": started_at,
        "finished_at": finished_at,
        "counts": summary["counts"],
        "rollups": summary["rollups"],
        "delta": summary["delta"],
        "metadata": metadata or {},
        "git": summary["git"],
        "run_dir": display_path(run_dir, root=base),
    }
    append_history(history_path, history_entry)
    return payload


def _run_case(
    *,
    case,
    pack_timeout_sec: int,
    cases_dir: Path,
    root: Path,
) -> dict[str, Any]:
    effective_timeout = case.timeout_sec or pack_timeout_sec
    case_dir = ensure_directory(cases_dir / case.case_id)
    effective_env = {**os.environ, **case.env}
    missing_env = [name for name in case.required_env if not effective_env.get(name)]
    started_at = utc_now_iso()
    if missing_env:
        result = {
            "case_id": case.case_id,
            "title": case.title,
            "role": case.role,
            "lane": case.lane,
            "summary": case.summary,
            "tags": list(case.tags),
            "status": "skipped",
            "reason": f"Missing required env vars: {', '.join(sorted(missing_env))}",
            "cwd": case.cwd,
            "command": list(case.command),
            "timeout_sec": effective_timeout,
            "started_at": started_at,
            "finished_at": utc_now_iso(),
            "duration_sec": 0.0,
            "stdout_path": None,
            "stderr_path": None,
            "exit_code": None,
        }
        return result

    cwd = resolve_repo_path(case.cwd, root=root)
    start = time.monotonic()
    try:
        completed = subprocess.run(
            list(case.command),
            cwd=cwd,
            env=effective_env,
            capture_output=True,
            text=True,
            timeout=effective_timeout,
            check=False,
        )
        stdout_path = case_dir / "stdout.log"
        stderr_path = case_dir / "stderr.log"
        stdout_path.write_text(completed.stdout, encoding="utf-8")
        stderr_path.write_text(completed.stderr, encoding="utf-8")
        status = "passed" if completed.returncode == case.expected_exit_code else "failed"
        reason = None
        if status == "failed":
            reason = (
                f"Expected exit code {case.expected_exit_code}, got {completed.returncode}."
            )
        return {
            "case_id": case.case_id,
            "title": case.title,
            "role": case.role,
            "lane": case.lane,
            "summary": case.summary,
            "tags": list(case.tags),
            "status": status,
            "reason": reason,
            "cwd": case.cwd,
            "command": list(case.command),
            "timeout_sec": effective_timeout,
            "started_at": started_at,
            "finished_at": utc_now_iso(),
            "duration_sec": round(time.monotonic() - start, 3),
            "stdout_path": display_path(stdout_path, root=root),
            "stderr_path": display_path(stderr_path, root=root),
            "exit_code": completed.returncode,
        }
    except subprocess.TimeoutExpired as exc:
        stdout_path = case_dir / "stdout.log"
        stderr_path = case_dir / "stderr.log"
        stdout_path.write_text(_coerce_text(exc.stdout), encoding="utf-8")
        stderr_path.write_text(_coerce_text(exc.stderr), encoding="utf-8")
        return {
            "case_id": case.case_id,
            "title": case.title,
            "role": case.role,
            "lane": case.lane,
            "summary": case.summary,
            "tags": list(case.tags),
            "status": "failed",
            "reason": f"Timed out after {effective_timeout} seconds.",
            "cwd": case.cwd,
            "command": list(case.command),
            "timeout_sec": effective_timeout,
            "started_at": started_at,
            "finished_at": utc_now_iso(),
            "duration_sec": round(time.monotonic() - start, 3),
            "stdout_path": display_path(stdout_path, root=root),
            "stderr_path": display_path(stderr_path, root=root),
            "exit_code": None,
        }


def _build_summary(
    *,
    pack_id: str,
    display_name: str,
    description: str,
    started_at: str,
    finished_at: str,
    label: str | None,
    metadata: dict[str, str],
    results: list[dict[str, Any]],
    git: dict[str, Any],
    previous_entry: dict[str, Any] | None,
) -> dict[str, Any]:
    counts = Counter(item["status"] for item in results)
    executed = counts["passed"] + counts["failed"]
    total = len(results)
    pass_rate = round((counts["passed"] / executed) * 100, 2) if executed else 0.0
    rollups = {
        "by_role": _rollup(results, "role"),
        "by_lane": _rollup(results, "lane"),
        "by_capability": _rollup_tag_prefix(results, prefix="capability:", field_name="capability"),
        "slowest_cases": sorted(
            (
                {
                    "case_id": item["case_id"],
                    "duration_sec": item["duration_sec"],
                    "status": item["status"],
                }
                for item in results
            ),
            key=lambda item: item["duration_sec"],
            reverse=True,
        )[:5],
    }
    counts_payload = {
        "total": total,
        "executed": executed,
        "passed": counts["passed"],
        "failed": counts["failed"],
        "skipped": counts["skipped"],
        "pass_rate": pass_rate,
    }
    delta = None
    if previous_entry:
        previous_counts = previous_entry.get("counts", {})
        delta = {
            "previous_run_id": previous_entry.get("run_id"),
            "pass_rate_delta": round(pass_rate - float(previous_counts.get("pass_rate", 0.0)), 2),
            "passed_delta": counts["passed"] - int(previous_counts.get("passed", 0)),
            "failed_delta": counts["failed"] - int(previous_counts.get("failed", 0)),
            "skipped_delta": counts["skipped"] - int(previous_counts.get("skipped", 0)),
        }
    return {
        "pack_id": pack_id,
        "display_name": display_name,
        "description": description,
        "started_at": started_at,
        "finished_at": finished_at,
        "label": label,
        "metadata": metadata,
        "git": git,
        "counts": counts_payload,
        "rollups": rollups,
        "delta": delta,
    }


def _rollup(results: list[dict[str, Any]], field_name: str) -> list[dict[str, Any]]:
    buckets: dict[str, Counter[str]] = defaultdict(Counter)
    for item in results:
        buckets[item[field_name]][item["status"]] += 1
    rows = []
    for key in sorted(buckets):
        bucket = buckets[key]
        executed = bucket["passed"] + bucket["failed"]
        pass_rate = round((bucket["passed"] / executed) * 100, 2) if executed else 0.0
        rows.append(
            {
                field_name: key,
                "passed": bucket["passed"],
                "failed": bucket["failed"],
                "skipped": bucket["skipped"],
                "pass_rate": pass_rate,
            }
        )
    return rows


def _rollup_tag_prefix(results: list[dict[str, Any]], *, prefix: str, field_name: str) -> list[dict[str, Any]]:
    buckets: dict[str, Counter[str]] = defaultdict(Counter)
    for item in results:
        raw_tags = item.get("tags", [])
        if not isinstance(raw_tags, list):
            continue
        seen_values: set[str] = set()
        for tag in raw_tags:
            if not isinstance(tag, str) or not tag.startswith(prefix):
                continue
            value = tag[len(prefix) :].strip()
            if not value or value in seen_values:
                continue
            seen_values.add(value)
            buckets[value][item["status"]] += 1
    rows = []
    for key in sorted(buckets):
        bucket = buckets[key]
        executed = bucket["passed"] + bucket["failed"]
        pass_rate = round((bucket["passed"] / executed) * 100, 2) if executed else 0.0
        rows.append(
            {
                field_name: key,
                "passed": bucket["passed"],
                "failed": bucket["failed"],
                "skipped": bucket["skipped"],
                "pass_rate": pass_rate,
            }
        )
    return rows


def _render_summary_markdown(payload: dict[str, Any]) -> str:
    summary = payload["summary"]
    delta = payload["delta"]
    lines = [
        f"# {payload['pack']['display_name']}",
        "",
        payload["pack"]["description"],
        "",
        f"- Run ID: `{payload['run']['run_id']}`",
        f"- Pack ID: `{payload['pack']['pack_id']}`",
        f"- Label: `{payload['run']['label'] or 'default'}`",
        f"- Started at: `{payload['run']['started_at']}`",
        f"- Finished at: `{payload['run']['finished_at']}`",
        "",
        "## Totals",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Total cases | {summary['total']} |",
        f"| Executed | {summary['executed']} |",
        f"| Passed | {summary['passed']} |",
        f"| Failed | {summary['failed']} |",
        f"| Skipped | {summary['skipped']} |",
        f"| Pass rate | {summary['pass_rate']}% |",
        "",
    ]
    if payload["metadata"]:
        lines.extend(["## Metadata", "", "| Key | Value |", "| --- | --- |"])
        for key, value in sorted(payload["metadata"].items()):
            lines.append(f"| {key} | {value} |")
        lines.append("")
    if delta:
        lines.extend(
            [
                "## Delta vs Previous Run",
                "",
                "| Metric | Value |",
                "| --- | ---: |",
                f"| Previous run | `{delta['previous_run_id']}` |",
                f"| Pass rate delta | {delta['pass_rate_delta']}pp |",
                f"| Passed delta | {delta['passed_delta']} |",
                f"| Failed delta | {delta['failed_delta']} |",
                f"| Skipped delta | {delta['skipped_delta']} |",
                "",
            ]
        )
    for heading, rows, key in (
        ("By Role", payload["rollups"]["by_role"], "role"),
        ("By Lane", payload["rollups"]["by_lane"], "lane"),
        ("By Capability", payload["rollups"]["by_capability"], "capability"),
    ):
        lines.extend(
            [
                f"## {heading}",
                "",
                f"| {key.title()} | Passed | Failed | Skipped | Pass rate |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for row in rows:
            lines.append(
                f"| {row[key]} | {row['passed']} | {row['failed']} | {row['skipped']} | {row['pass_rate']}% |"
            )
        lines.append("")
    lines.extend(["## Case Results", "", "| Case | Status | Duration (s) | Notes |", "| --- | --- | ---: | --- |"])
    for item in payload["results"]:
        note = item["reason"] or item["summary"]
        lines.append(
            f"| `{item['case_id']}` | {item['status']} | {item['duration_sec']} | {note} |"
        )
    lines.append("")
    return "\n".join(lines)


def _coerce_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", required=True, help="Path to the eval pack JSON file.")
    parser.add_argument("--label", default="", help="Optional run label, such as a model or branch nickname.")
    parser.add_argument(
        "--meta",
        action="append",
        default=[],
        help="Attach run metadata in key=value form. Repeatable.",
    )
    parser.add_argument(
        "--record-root",
        default="",
        help="Override the default `.artifacts/evals` record root.",
    )
    args = parser.parse_args(argv)

    metadata = parse_metadata(args.meta)
    payload = run_pack(
        pack_path=resolve_repo_path(args.pack),
        label=args.label or None,
        metadata=metadata,
        record_root_override=args.record_root or None,
    )
    print(payload["summary"])
    summary_path = (
        f"{payload['run']['record_root']}/"
        f"{payload['pack']['pack_id']}/"
        f"{payload['run']['run_id']}/summary.md"
    )
    print(f"Summary written to {summary_path}")
    return 0 if payload["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
