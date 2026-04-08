from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_module(relative_path: str):
    module_path = REPO_ROOT / relative_path
    spec = importlib.util.spec_from_file_location(module_path.stem, module_path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"Could not load module from {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_main(module, argv: list[str], monkeypatch) -> list[str]:
    recorded: list[str] = []
    monkeypatch.setattr(module, "_resolve_target", lambda: Path("/tmp/fake-target.py"))
    monkeypatch.setattr(module.subprocess, "call", lambda cmd: recorded.extend(cmd) or 0)
    monkeypatch.setattr(sys, "argv", argv)
    exit_code = module.main()
    assert exit_code == 0
    return recorded


def test_kb_status_report_preserves_equals_style_args(monkeypatch) -> None:
    module = _load_module("scripts/kb_status_report.py")
    recorded = _run_main(
        module,
        ["kb_status_report.py", "--kb-root=custom-kb", "--repo-root=/tmp/custom-repo"],
        monkeypatch,
    )
    assert "--kb-root=custom-kb" in recorded
    assert "--repo-root=/tmp/custom-repo" in recorded
    assert "--kb-root" not in recorded
    assert "internal-docs/kb" not in recorded


def test_kb_snapshot_preserves_equals_style_args(monkeypatch) -> None:
    module = _load_module("scripts/kb_snapshot.py")
    recorded = _run_main(
        module,
        ["kb_snapshot.py", "--kb-root=custom-kb", "--repo-root=/tmp/custom-repo"],
        monkeypatch,
    )
    assert "--kb-root=custom-kb" in recorded
    assert "--repo-root=/tmp/custom-repo" in recorded
    assert "--kb-root" not in recorded
    assert "internal-docs/kb" not in recorded


def test_kb_create_output_preserves_equals_style_args(monkeypatch) -> None:
    module = _load_module("scripts/kb_create_output.py")
    recorded = _run_main(
        module,
        [
            "kb_create_output.py",
            "answer",
            "demo-slug",
            "--title=Demo",
            "--kb-root=custom-kb",
            "--repo-root=/tmp/custom-repo",
        ],
        monkeypatch,
    )
    assert recorded[2:5] == ["answer", "demo-slug", "--title=Demo"]
    assert "--kb-root=custom-kb" in recorded
    assert "--repo-root=/tmp/custom-repo" in recorded
    assert "--kb-root" not in recorded
    assert "internal-docs/kb" not in recorded
