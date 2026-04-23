#!/usr/bin/env python3
"""Seed deterministic project-local benchmark skills for live Keeper and Scout evals."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in __import__("sys").path:
    __import__("sys").path.insert(0, str(SCRIPT_DIR))

from common import ensure_directory, repo_root, resolve_repo_path, utc_now_iso  # noqa: E402,I001


_BRIEF_SKILL_MD = """---
name: benchmark-brief-reader
version: 1.0.0
description: Deterministic benchmark skill that reads a local brief text file and extracts the launch codename.
skill_type: handler
compatible_group_types:
  - internal
  - client
compatible_agent_roles:
  - keeper
network_access: false
capabilities:
  - benchmark
  - local-file
  - extraction
config_schema:
  file_path:
    type: string
    description: Absolute path to the local brief text file.
---

# benchmark-brief-reader

Reads a plain-text benchmark brief and extracts the launch codename from a line
formatted as `Launch codename: VALUE`.

Preferred runtime input is `context.file_path`, but the skill also accepts
`file_path`, `path`, or any prompt/context string that contains the absolute
path to the target file.
"""

_BRIEF_RUN_PY = """#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


_PATH_RE = re.compile(r\"(?:^|[\\s'\\\"`])(/[^\\s'\\\"`]+)\")


def _coerce_path(value: object) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        return None
    candidate = Path(value).expanduser().resolve()
    if candidate.exists() and candidate.is_file():
        return candidate
    return None


def _iter_strings(value: object):
    if isinstance(value, str):
        yield value
        return
    if isinstance(value, dict):
        for nested in value.values():
            yield from _iter_strings(nested)
        return
    if isinstance(value, list):
        for nested in value:
            yield from _iter_strings(nested)


def _resolve_file_path(payload: dict[str, object]) -> Path:
    candidate_keys = (\"file_path\", \"path\", \"file\", \"source_path\")
    for container_name in (None, \"context\", \"config\"):
        container = payload if container_name is None else payload.get(container_name)
        if not isinstance(container, dict):
            continue
        for key in candidate_keys:
            path = _coerce_path(container.get(key))
            if path is not None:
                return path
    for text in _iter_strings(payload):
        for match in _PATH_RE.finditer(text):
            path = _coerce_path(match.group(1))
            if path is not None:
                return path
    raise ValueError(\"Provide file_path/path or include the absolute file path in the input payload\")


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        path = _resolve_file_path(payload)
        text = path.read_text(encoding=\"utf-8\")
        match = re.search(r\"^Launch codename:\\s*(.+)$\", text, re.MULTILINE)
        codename = match.group(1).strip() if match else \"\"
        json.dump(
            {
                \"result\": {
                    \"file_path\": str(path),
                    \"codename\": codename,
                    \"text\": text,
                },
                \"summary\": f\"Extracted launch codename {codename}.\",
                \"text\": codename,
                \"error\": None,
            },
            sys.stdout,
        )
        return 0
    except Exception as exc:
        json.dump({\"result\": None, \"error\": str(exc)}, sys.stdout)
        return 0


if __name__ == \"__main__\":
    raise SystemExit(main())
"""

_SCOUT_BRIEF_SKILL_MD = """---
name: benchmark-brief-reader-scout
version: 1.0.0
description: Deterministic Scout benchmark skill that reads a local brief text
  file and extracts the launch codename.
skill_type: handler
compatible_group_types:
  - internal
  - client
compatible_agent_roles:
  - scout
network_access: false
capabilities:
  - benchmark
  - local-file
  - extraction
config_schema:
  file_path:
    type: string
    description: Absolute path to the local brief text file.
---

# benchmark-brief-reader-scout

Reads a plain-text benchmark brief and extracts the launch codename from a line
formatted as `Launch codename: VALUE`.
"""

_SCOUT_MATRIX_SKILL_MD = """---
name: benchmark-matrix-reader-scout
version: 1.0.0
description: Deterministic Scout benchmark skill that reads a local JSON matrix
  and extracts owner plus launch window.
skill_type: handler
compatible_group_types:
  - internal
  - client
compatible_agent_roles:
  - scout
network_access: false
capabilities:
  - benchmark
  - local-file
  - extraction
config_schema:
  file_path:
    type: string
    description: Absolute path to the local matrix JSON file.
---

# benchmark-matrix-reader-scout

Reads a local JSON fixture with `owner` and `launch_window` fields.
"""

_MATRIX_SKILL_MD = """---
name: benchmark-matrix-reader
version: 1.0.0
description: Deterministic benchmark skill that reads a local JSON matrix and extracts owner plus launch window.
skill_type: handler
compatible_group_types:
  - internal
  - client
compatible_agent_roles:
  - keeper
network_access: false
capabilities:
  - benchmark
  - local-file
  - extraction
config_schema:
  file_path:
    type: string
    description: Absolute path to the local matrix JSON file.
---

# benchmark-matrix-reader

Reads a local JSON fixture with `owner` and `launch_window` fields.

Preferred runtime input is `context.file_path`, but the skill also accepts
`file_path`, `path`, or any prompt/context string that contains the absolute
path to the target file.
"""

_MATRIX_RUN_PY = """#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


_PATH_RE = re.compile(r\"(?:^|[\\s'\\\"`])(/[^\\s'\\\"`]+)\")


def _coerce_path(value: object) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        return None
    candidate = Path(value).expanduser().resolve()
    if candidate.exists() and candidate.is_file():
        return candidate
    return None


def _iter_strings(value: object):
    if isinstance(value, str):
        yield value
        return
    if isinstance(value, dict):
        for nested in value.values():
            yield from _iter_strings(nested)
        return
    if isinstance(value, list):
        for nested in value:
            yield from _iter_strings(nested)


def _resolve_file_path(payload: dict[str, object]) -> Path:
    candidate_keys = (\"file_path\", \"path\", \"file\", \"source_path\")
    for container_name in (None, \"context\", \"config\"):
        container = payload if container_name is None else payload.get(container_name)
        if not isinstance(container, dict):
            continue
        for key in candidate_keys:
            path = _coerce_path(container.get(key))
            if path is not None:
                return path
    for text in _iter_strings(payload):
        for match in _PATH_RE.finditer(text):
            path = _coerce_path(match.group(1))
            if path is not None:
                return path
    raise ValueError(\"Provide file_path/path or include the absolute file path in the input payload\")


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        path = _resolve_file_path(payload)
        data = json.loads(path.read_text(encoding=\"utf-8\"))
        owner = str(data.get(\"owner\") or \"\").strip()
        launch_window = str(data.get(\"launch_window\") or \"\").strip()
        text = f\"{owner} {launch_window}\".strip()
        json.dump(
            {
                \"result\": {
                    \"file_path\": str(path),
                    \"owner\": owner,
                    \"launch_window\": launch_window,
                },
                \"summary\": f\"Extracted owner {owner} and launch window {launch_window}.\",
                \"text\": text,
                \"error\": None,
            },
            sys.stdout,
        )
        return 0
    except Exception as exc:
        json.dump({\"result\": None, \"error\": str(exc)}, sys.stdout)
        return 0


if __name__ == \"__main__\":
    raise SystemExit(main())
"""


def materialize_benchmark_project_skills(*, project_root: Path, fixture_root: Path) -> dict[str, object]:
    promoted_root = ensure_directory(project_root / "skills" / "promoted")
    ensure_directory(fixture_root)

    launch_brief_path = fixture_root / "launch-brief.txt"
    launch_brief_path.write_text(
        "OpenHive launch brief\nLaunch codename: MAPLE-DELTA\nOwner: Nia\nStatus: green\n",
        encoding="utf-8",
    )
    ops_matrix_path = fixture_root / "ops-matrix.json"
    ops_matrix_path.write_text(
        json.dumps(
            {
                "owner": "Tariq",
                "launch_window": "13:45 UTC",
                "codename": "SILVER-KITE",
            },
            indent=2,
            ensure_ascii=True,
        )
        + "\n",
        encoding="utf-8",
    )

    skill_dirs = {
        "benchmark-brief-reader": promoted_root / "benchmark-brief-reader",
        "benchmark-matrix-reader": promoted_root / "benchmark-matrix-reader",
        "benchmark-brief-reader-scout": promoted_root / "benchmark-brief-reader-scout",
        "benchmark-matrix-reader-scout": promoted_root / "benchmark-matrix-reader-scout",
    }
    for skill_name, skill_dir in skill_dirs.items():
        scripts_dir = ensure_directory(skill_dir / "scripts")
        if skill_name == "benchmark-brief-reader":
            (skill_dir / "SKILL.md").write_text(_BRIEF_SKILL_MD, encoding="utf-8")
            run_path = scripts_dir / "run.py"
            run_path.write_text(_BRIEF_RUN_PY, encoding="utf-8")
        elif skill_name == "benchmark-brief-reader-scout":
            (skill_dir / "SKILL.md").write_text(_SCOUT_BRIEF_SKILL_MD, encoding="utf-8")
            run_path = scripts_dir / "run.py"
            run_path.write_text(_BRIEF_RUN_PY, encoding="utf-8")
        elif skill_name == "benchmark-matrix-reader-scout":
            (skill_dir / "SKILL.md").write_text(_SCOUT_MATRIX_SKILL_MD, encoding="utf-8")
            run_path = scripts_dir / "run.py"
            run_path.write_text(_MATRIX_RUN_PY, encoding="utf-8")
        else:
            (skill_dir / "SKILL.md").write_text(_MATRIX_SKILL_MD, encoding="utf-8")
            run_path = scripts_dir / "run.py"
            run_path.write_text(_MATRIX_RUN_PY, encoding="utf-8")

    manifest = {
        "generated_at": utc_now_iso(),
        "project_root": str(project_root),
        "promoted_root": str(promoted_root),
        "fixture_root": str(fixture_root),
        "skills": {name: str(path) for name, path in skill_dirs.items()},
        "keeper_skills": [
            "benchmark-brief-reader",
            "benchmark-matrix-reader",
        ],
        "scout_skills": [
            "benchmark-brief-reader-scout",
            "benchmark-matrix-reader-scout",
        ],
        "fixtures": {
            "launch_brief": str(launch_brief_path),
            "ops_matrix": str(ops_matrix_path),
        },
    }
    manifest_path = project_root / "skills" / "benchmark-skill-manifest.json"
    ensure_directory(manifest_path.parent)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=True), encoding="utf-8")
    return {
        "project_root": project_root,
        "promoted_root": promoted_root,
        "fixture_root": fixture_root,
        "manifest_path": manifest_path,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--runtime-root", default=".runtime/projects")
    parser.add_argument("--fixture-root", default=".artifacts/evals/skill-fixtures")
    args = parser.parse_args(argv)

    runtime_root = resolve_repo_path(args.runtime_root, root=repo_root())
    result = materialize_benchmark_project_skills(
        project_root=runtime_root / args.project_id,
        fixture_root=resolve_repo_path(args.fixture_root, root=repo_root()),
    )
    print(json.dumps({key: str(value) for key, value in result.items()}, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
