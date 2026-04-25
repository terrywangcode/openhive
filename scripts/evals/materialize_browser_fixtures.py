#!/usr/bin/env python3
"""Copy versioned browser fixtures into a runtime-safe output root."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

_DEFAULT_SOURCE_ROOT = Path(__file__).resolve().parents[2] / "evals" / "samples" / "browser-fixtures"
_DEFAULT_OUTPUT_ROOT = Path(__file__).resolve().parents[2] / ".artifacts" / "evals" / "browser-fixtures"

def materialize_browser_fixtures(
    *,
    source_root: Path = _DEFAULT_SOURCE_ROOT,
    output_root: Path = _DEFAULT_OUTPUT_ROOT,
) -> dict[str, Path]:
    output_root.mkdir(parents=True, exist_ok=True)
    app_source = source_root / "app"
    app_output = output_root / "app"
    if app_output.exists():
        shutil.rmtree(app_output)
    shutil.copytree(app_source, app_output)
    return {
        "source_root": source_root,
        "output_root": output_root,
        "app_root": app_output,
        "index_html": app_output / "index.html",
        "review_html": app_output / "review.html",
        "app_js": app_output / "app.js",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", default=str(_DEFAULT_OUTPUT_ROOT))
    args = parser.parse_args(argv)
    result = materialize_browser_fixtures(output_root=Path(args.output_root).resolve())
    print({key: str(value) for key, value in result.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
