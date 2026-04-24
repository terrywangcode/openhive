#!/usr/bin/env python3
"""Generate OpenHive eval datasets and pack manifests from external benchmarks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import ensure_directory, repo_root, resolve_repo_path, slugify  # noqa: E402,I001


ADAPTER_DEFAULTS = {
    "gaia": {
        "role": "scout",
        "lane": "research",
        "timeout_sec": 1800,
        "summary": "External GAIA benchmark case replayed through an OpenHive research profile.",
    },
    "keeper-web": {
        "role": "keeper",
        "lane": "pm_assist",
        "timeout_sec": 1800,
        "summary": "Synthetic Keeper web-session case replayed through an OpenHive PM-facing reasoning profile.",
    },
    "terminal-bench": {
        "role": "keeper",
        "lane": "sandbox",
        "timeout_sec": 3600,
        "summary": "External Terminal-Bench case replayed through an OpenHive sandbox/dev-task profile.",
    },
    "swe-bench-verified": {
        "role": "keeper",
        "lane": "code_fix",
        "timeout_sec": 5400,
        "summary": "External SWE-bench Verified case replayed through an OpenHive governed code-fix profile.",
    },
}


def generate_pack(
    *,
    benchmark: str,
    source_path: Path,
    output_root: Path,
    profile_path: Path,
    pack_id: str | None = None,
    display_name: str | None = None,
    record_root: str = ".artifacts/evals",
    limit: int | None = None,
    root: Path | None = None,
) -> dict[str, Path]:
    base = repo_root() if root is None else root
    if benchmark not in ADAPTER_DEFAULTS:
        raise ValueError(f"Unsupported benchmark adapter: {benchmark}")

    records = _load_source_records(source_path)
    if limit is not None:
        records = records[:limit]
    if not records:
        raise ValueError(f"Benchmark source {source_path} did not yield any records")

    effective_pack_id = pack_id or f"{benchmark}-{source_path.stem}"
    effective_display_name = display_name or f"{benchmark} benchmark pack"
    dataset_dir = ensure_directory(output_root / "datasets")
    pack_dir = ensure_directory(output_root / "packs")
    case_dir = ensure_directory(output_root / "cases" / effective_pack_id)
    dataset_path = dataset_dir / f"{effective_pack_id}.jsonl"
    pack_path = pack_dir / f"{effective_pack_id}.json"

    rows: list[str] = []
    seen_ids: set[str] = set()
    for raw in records:
        case = _normalize_case(benchmark=benchmark, raw=raw)
        if case["benchmark_case_id"] in seen_ids:
            raise ValueError(f"Duplicate benchmark case id '{case['benchmark_case_id']}' in {source_path}")
        seen_ids.add(case["benchmark_case_id"])

        case_file = case_dir / f"{slugify(case['benchmark_case_id'])}.json"
        case_file.write_text(json.dumps(case, indent=2, ensure_ascii=True), encoding="utf-8")
        row = {
            "id": f"{benchmark}-{slugify(case['benchmark_case_id'])}",
            "title": case["title"],
            "role": case["role"],
            "lane": case["lane"],
            "summary": case["summary"],
            "cwd": ".",
            "command": [
                "python3",
                "scripts/evals/run_external_case.py",
                "--case-file",
                _display(case_file, base),
                "--profile",
                _display(profile_path, base),
            ],
            "tags": [
                "external",
                benchmark,
                case["role"],
                case["lane"],
                *[f"capability:{capability}" for capability in case["capabilities"]],
            ],
            "timeout_sec": case["timeout_sec"],
        }
        rows.append(json.dumps(row, ensure_ascii=True))

    dataset_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    pack_path.write_text(
        json.dumps(
            {
                "pack_id": effective_pack_id,
                "display_name": effective_display_name,
                "description": f"Generated external benchmark pack for {benchmark}.",
                "dataset_path": _display(dataset_path, base),
                "default_timeout_sec": ADAPTER_DEFAULTS[benchmark]["timeout_sec"],
                "record_root": record_root,
            },
            indent=2,
            ensure_ascii=True,
        ),
        encoding="utf-8",
    )
    return {"pack_path": pack_path, "dataset_path": dataset_path, "case_dir": case_dir}


def _normalize_case(*, benchmark: str, raw: dict[str, Any]) -> dict[str, Any]:
    defaults = ADAPTER_DEFAULTS[benchmark]
    benchmark_case_id = _first_string(raw, ("benchmark_case_id", "task_id", "id", "instance_id", "name"))
    title = _first_string(raw, ("title", "name", "question", "Question", "problem_statement", "task"))
    prompt = _first_string(
        raw,
        ("prompt", "question", "Question", "problem_statement", "task", "instruction"),
    )
    metadata = {
        "source_id": benchmark_case_id,
    }
    for key in (
        "level",
        "Level",
        "difficulty",
        "repo",
        "repository",
        "base_commit",
        "split",
        "expected_status",
        "approval_decision",
        "auto_approve",
    ):
        if key in raw and isinstance(raw[key], (str, int, float, bool)):
            metadata[key.lower()] = raw[key]
    metadata.setdefault("expected_status", "applied" if benchmark in {"terminal-bench", "swe-bench-verified"} else "")
    capabilities = _extract_capabilities(raw)
    tool_contract = _extract_tool_contract(raw)
    dev_task_contract = _extract_dev_task_contract(raw)
    return {
        "benchmark": benchmark,
        "benchmark_case_id": benchmark_case_id,
        "title": title,
        "prompt": prompt,
        "role": defaults["role"],
        "lane": defaults["lane"],
        "summary": defaults["summary"],
        "timeout_sec": int(raw.get("timeout_sec", defaults["timeout_sec"])),
        "metadata": metadata,
        "capabilities": capabilities,
        "tool_contract": tool_contract,
        "dev_task_contract": dev_task_contract,
        "reference_answer": _first_optional_string(
            raw,
            ("reference_answer", "answer", "Final answer", "gold", "expected_output", "patch"),
        ),
        "source_record": raw,
    }


def _load_source_records(source_path: Path) -> list[dict[str, Any]]:
    text = source_path.read_text(encoding="utf-8")
    if source_path.suffix == ".jsonl":
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        return _validate_rows(rows)
    payload = json.loads(text)
    if isinstance(payload, list):
        return _validate_rows(payload)
    if isinstance(payload, dict):
        for key in ("items", "tasks", "instances", "rows", "data"):
            value = payload.get(key)
            if isinstance(value, list):
                return _validate_rows(value)
    raise ValueError(f"Unsupported benchmark source format for {source_path}")


def _validate_rows(rows: list[Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Expected object rows in benchmark source; row {index} is {type(row).__name__}")
        result.append(row)
    return result


def _first_string(raw: dict[str, Any], candidates: tuple[str, ...]) -> str:
    for key in candidates:
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    raise ValueError(f"Could not find any of the required fields: {', '.join(candidates)}")


def _first_optional_string(raw: dict[str, Any], candidates: tuple[str, ...]) -> str | None:
    for key in candidates:
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _extract_capabilities(raw: dict[str, Any]) -> list[str]:
    raw_value = raw.get("capabilities", raw.get("capability"))
    if raw_value is None:
        return []
    if isinstance(raw_value, str) and raw_value.strip():
        return [slugify(raw_value)]
    if isinstance(raw_value, list):
        capabilities: list[str] = []
        for item in raw_value:
            if not isinstance(item, str) or not item.strip():
                raise ValueError("Expected non-empty string items for capabilities")
            capabilities.append(slugify(item))
        return capabilities
    raise ValueError("Expected string or list for capabilities")


def _extract_tool_contract(raw: dict[str, Any]) -> dict[str, Any] | None:
    raw_value = raw.get("tool_contract")
    if raw_value is None:
        return None
    if not isinstance(raw_value, dict):
        raise ValueError("Expected object for tool_contract")
    return raw_value


def _extract_dev_task_contract(raw: dict[str, Any]) -> dict[str, Any] | None:
    raw_value = raw.get("dev_task_contract")
    if raw_value is None:
        return None
    if not isinstance(raw_value, dict):
        raise ValueError("Expected object for dev_task_contract")
    return raw_value


def _display(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", required=True, choices=tuple(sorted(ADAPTER_DEFAULTS)))
    parser.add_argument("--source", required=True, help="Path to a local JSON or JSONL benchmark export.")
    parser.add_argument(
        "--profile",
        required=True,
        help="Execution profile JSON consumed by `scripts/evals/run_external_case.py`.",
    )
    parser.add_argument(
        "--output-root",
        default=".artifacts/evals/generated",
        help="Directory for generated datasets, packs, and case artifacts.",
    )
    parser.add_argument("--pack-id", default="", help="Optional generated pack id override.")
    parser.add_argument("--display-name", default="", help="Optional generated display name override.")
    parser.add_argument("--record-root", default=".artifacts/evals")
    parser.add_argument("--limit", type=int, default=0, help="Optional case limit for generated packs.")
    args = parser.parse_args(argv)

    result = generate_pack(
        benchmark=args.benchmark,
        source_path=resolve_repo_path(args.source),
        output_root=resolve_repo_path(args.output_root),
        profile_path=resolve_repo_path(args.profile),
        pack_id=args.pack_id or None,
        display_name=args.display_name or None,
        record_root=args.record_root,
        limit=args.limit or None,
    )
    print(json.dumps({key: str(value) for key, value in result.items()}, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
