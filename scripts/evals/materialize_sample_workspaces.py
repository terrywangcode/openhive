#!/usr/bin/env python3
"""Materialize versioned benchmark workspace seeds into local git repos under .artifacts/."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in __import__("sys").path:
    __import__("sys").path.insert(0, str(SCRIPT_DIR))

from common import ensure_directory, repo_root, resolve_repo_path, utc_now_iso  # noqa: E402,I001


def materialize_sample_workspaces(
    *,
    seed_root: Path,
    output_root: Path,
) -> dict[str, object]:
    ensure_directory(output_root)
    workspaces: list[dict[str, str]] = []
    repo_map: dict[str, dict[str, object]] = {}
    for seed_dir in sorted(path for path in seed_root.iterdir() if path.is_dir()):
        workspace_dir = output_root / seed_dir.name
        if workspace_dir.exists():
            shutil.rmtree(workspace_dir)
        shutil.copytree(seed_dir, workspace_dir)
        _initialize_git_repo(workspace_dir)
        repo_name = f"openhive/{seed_dir.name}"
        workspaces.append(
            {
                "name": seed_dir.name,
                "repo": repo_name,
                "seed_path": str(seed_dir),
                "workspace_path": str(workspace_dir),
            }
        )
        repo_map[repo_name] = {
            "workspace_path": str(workspace_dir),
            "upload_workspace_archive": True,
        }

    manifest = {
        "generated_at": utc_now_iso(),
        "seed_root": str(seed_root),
        "workspace_root": str(output_root),
        "workspace_count": len(workspaces),
        "workspaces": workspaces,
    }
    manifest_path = output_root / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=True), encoding="utf-8")
    workspace_map = {
        "defaults": {
            "workspace_root": str(output_root),
        },
        "repos": repo_map,
    }
    workspace_map_path = output_root / "workspace-map.json"
    workspace_map_path.write_text(json.dumps(workspace_map, indent=2, ensure_ascii=True), encoding="utf-8")
    return {
        "workspace_root": output_root,
        "manifest_path": manifest_path,
        "workspace_map_path": workspace_map_path,
        "workspace_count": len(workspaces),
    }


def _initialize_git_repo(workspace_dir: Path) -> None:
    commands = [
        ["git", "init"],
        ["git", "config", "user.name", "OpenHive Benchmark Fixtures"],
        ["git", "config", "user.email", "openhive-bench@example.com"],
        ["git", "add", "."],
        ["git", "commit", "-m", "Initial sample workspace"],
    ]
    for command in commands:
        subprocess.run(command, cwd=workspace_dir, check=True, capture_output=True, text=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-root", default="evals/samples/workspace-seeds")
    parser.add_argument("--output-root", default=".artifacts/evals/sample-workspaces")
    args = parser.parse_args(argv)

    result = materialize_sample_workspaces(
        seed_root=resolve_repo_path(args.seed_root, root=repo_root()),
        output_root=resolve_repo_path(args.output_root, root=repo_root()),
    )
    print(json.dumps({key: str(value) for key, value in result.items()}, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
