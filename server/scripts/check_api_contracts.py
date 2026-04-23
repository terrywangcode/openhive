#!/usr/bin/env python3
"""Verify that generated shared API contract artifacts are up to date."""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from generate_dashboard_api_types import (  # noqa: E402
    OPENAPI_PATH,
    TS_OUTPUT_PATH,
    build_openapi_schema,
    schema_to_ts,
)


@dataclass(frozen=True)
class ContractMismatch:
    path: Path
    message: str
    fix: str


def build_expected_contract_artifacts() -> dict[Path, str]:
    schema = build_openapi_schema()
    expected_openapi = json.dumps(schema, ensure_ascii=True, indent=2, sort_keys=True)
    expected_types = schema_to_ts(schema)
    return {
        OPENAPI_PATH: expected_openapi,
        TS_OUTPUT_PATH: expected_types,
    }


def check_contract_artifacts(paths: dict[Path, str]) -> list[ContractMismatch]:
    mismatches: list[ContractMismatch] = []
    for path, expected in paths.items():
        actual = path.read_text(encoding="utf-8")
        if actual != expected:
            mismatches.append(
                ContractMismatch(
                    path=path,
                    message=(
                        f"{path.name} is out of date with the current FastAPI contract export."
                    ),
                    fix="Run `make sync-types` and commit the regenerated artifacts.",
                )
            )
    return mismatches


def main(argv: Sequence[str] | None = None) -> int:
    del argv
    mismatches = check_contract_artifacts(build_expected_contract_artifacts())
    if not mismatches:
        print("Shared API contracts are up to date.")
        return 0

    print(f"Found {len(mismatches)} shared API contract mismatch(es):")
    for mismatch in mismatches:
        print()
        print(f"{mismatch.path}: {mismatch.message}")
        print(f"  Fix: {mismatch.fix}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
