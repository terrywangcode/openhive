#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path


def _bootstrap_skills_root() -> None:
    script_path = Path(__file__).resolve()
    for parent in script_path.parents:
        if (parent / "_shared").is_dir():
            sys.path.insert(0, str(parent))
            return
    raise RuntimeError(f"Unable to locate _shared skill helpers for {script_path}")


_bootstrap_skills_root()

from _shared.tabular_skills import analyze_tables, load_tabular_tables, resolve_tabular_path  # noqa: E402


def _max_rows(payload: dict[str, object]) -> int:
    for container_name in ("config", "context"):
        container = payload.get(container_name)
        if isinstance(container, dict):
            raw_value = container.get("max_rows_per_sheet")
            if isinstance(raw_value, int) and raw_value > 0:
                return min(raw_value, 500)
    return 200


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        path = resolve_tabular_path(payload)
        tables = load_tabular_tables(path, max_rows_per_sheet=_max_rows(payload))
        analysis = analyze_tables(tables)
        summary = (
            f"Analyzed {path.name}: {analysis['sheet_count']} sheet(s), "
            f"{analysis['total_data_rows']} data row(s), {analysis['total_columns']} column(s), "
            f"{analysis['formula_count']} formula cell(s)."
        )
        json.dump(
            {
                "result": {
                    "file_path": str(path),
                    "file_name": path.name,
                    "analysis": analysis,
                    "summary": summary,
                },
                "summary": summary,
                "error": None,
            },
            sys.stdout,
        )
        return 0
    except Exception as exc:
        json.dump({"result": None, "error": str(exc)}, sys.stdout)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
