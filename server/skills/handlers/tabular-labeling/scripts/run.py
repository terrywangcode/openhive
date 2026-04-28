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

from _shared.tabular_skills import (  # noqa: E402
    infer_column_label,
    load_tabular_tables,
    profile_columns,
    resolve_tabular_path,
    split_header,
)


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
        sheet_labels: list[dict[str, object]] = []
        total_labels = 0
        for table in tables:
            header, data_rows = split_header(table.rows)
            profiles = profile_columns(header, data_rows)
            labels = [
                {
                    "column": profile["name"],
                    "label": infer_column_label(
                        str(profile["name"]),
                        [str(item) for item in profile.get("sample_values", [])],
                        str(profile["inferred_type"]),
                    ),
                    "inferred_type": profile["inferred_type"],
                    "sample_values": profile["sample_values"],
                }
                for profile in profiles
            ]
            total_labels += len(labels)
            sheet_labels.append({"sheet": table.name, "labels": labels})

        summary = f"Labeled {total_labels} column(s) across {len(sheet_labels)} sheet(s) in {path.name}."
        json.dump(
            {
                "result": {
                    "file_path": str(path),
                    "file_name": path.name,
                    "sheets": sheet_labels,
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
