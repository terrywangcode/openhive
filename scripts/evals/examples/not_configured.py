#!/usr/bin/env python3
"""Fail-fast helper for benchmark profile templates that still need customization."""

from __future__ import annotations

import argparse
import json


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", required=True)
    parser.add_argument("--case-file", required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            {
                "status": "not_configured",
                "benchmark": args.benchmark,
                "case_file": args.case_file,
                "message": (
                    "Copy the template profile and replace this command with a real "
                    "OpenHive benchmark runner before executing the generated pack."
                ),
            },
            indent=2,
            ensure_ascii=True,
        )
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

