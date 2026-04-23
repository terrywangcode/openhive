#!/usr/bin/env python3
"""Seed benchmark-required builtin skills into the runtime workspace."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in __import__("sys").path:
    __import__("sys").path.insert(0, str(SCRIPT_DIR))

from common import ensure_directory, repo_root, resolve_repo_path, utc_now_iso  # noqa: E402,I001


_BENCHMARK_BUILTIN_PATHS = (
    "_shared",
    "handlers/document-reader-docx",
    "handlers/document-reader-html",
    "handlers/document-reader-pdf",
    "handlers/document-reader-pptx",
    "handlers/document-reader-xlsx",
    "handlers/workspace-search-basic",
)


def materialize_runtime_builtin_skills(*, source_root: Path, output_root: Path) -> dict[str, object]:
    ensure_directory(output_root)
    copied_paths: list[str] = []
    for relative_path in _BENCHMARK_BUILTIN_PATHS:
        source_path = source_root / relative_path
        if not source_path.exists():
            raise FileNotFoundError(f"Benchmark builtin skill source not found: {source_path}")
        destination_path = output_root / relative_path
        if source_path.is_dir():
            shutil.copytree(
                source_path,
                destination_path,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        else:
            destination_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, destination_path)
        copied_paths.append(str(destination_path))

    manifest = {
        "generated_at": utc_now_iso(),
        "source_root": str(source_root),
        "output_root": str(output_root),
        "copied_paths": copied_paths,
    }
    manifest_path = output_root / "benchmark-builtin-skill-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=True), encoding="utf-8")
    return {
        "source_root": source_root,
        "output_root": output_root,
        "manifest_path": manifest_path,
        "copied_paths": copied_paths,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-root",
        default=str(resolve_repo_path("server/skills", root=repo_root())),
        help="Builtin skill source tree to mirror into the runtime workspace.",
    )
    parser.add_argument(
        "--output-root",
        default=str(resolve_repo_path(".runtime/skills", root=repo_root())),
        help="Runtime builtin skill root used by live benchmark agents.",
    )
    args = parser.parse_args(argv)

    result = materialize_runtime_builtin_skills(
        source_root=Path(args.source_root),
        output_root=Path(args.output_root),
    )
    print(
        json.dumps(
            {
                "source_root": str(result["source_root"]),
                "output_root": str(result["output_root"]),
                "manifest_path": str(result["manifest_path"]),
                "copied_paths": result["copied_paths"],
            },
            indent=2,
            ensure_ascii=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
