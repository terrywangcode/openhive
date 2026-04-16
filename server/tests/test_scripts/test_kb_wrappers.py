from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_module(relative_path: str):
    module_path = REPO_ROOT / relative_path
    module_name = relative_path.replace("/", "_").replace(".", "_")
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"Could not load module from {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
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


def test_default_kb_root_prefers_sibling_private_repo(tmp_path, monkeypatch) -> None:
    module = _load_module("scripts/kb_path_utils.py")
    repo_root = tmp_path / "openhive"
    repo_root.mkdir()
    sibling_kb = tmp_path / "openhive-internal-docs" / "kb"
    sibling_kb.mkdir(parents=True)
    legacy_kb = repo_root / "internal-docs" / "kb"
    legacy_kb.mkdir(parents=True)

    monkeypatch.delenv("OPENHIVE_KB_ROOT", raising=False)
    monkeypatch.delenv("OPENHIVE_INTERNAL_DOCS_ROOT", raising=False)

    assert module.default_kb_root(repo_root) == sibling_kb


def test_kb_wrappers_prefer_repo_vendored_scripts(tmp_path, monkeypatch) -> None:
    shared_target = tmp_path / "shared.py"
    vendored_target = tmp_path / "vendored.py"
    shared_target.write_text("", encoding="utf-8")
    vendored_target.write_text("", encoding="utf-8")

    for relative_path in (
        "scripts/kb_status_report.py",
        "scripts/kb_snapshot.py",
        "scripts/kb_create_output.py",
    ):
        module = _load_module(relative_path)
        monkeypatch.setattr(module, "_shared_target", lambda shared_target=shared_target: shared_target)
        monkeypatch.setattr(module, "_vendored_target", lambda vendored_target=vendored_target: vendored_target)
        assert module._resolve_target() == vendored_target


def test_vendored_kb_snapshot_uses_repo_relative_private_repo_paths(tmp_path) -> None:
    module = _load_module("tools/vendor/llm-knowledge-base/scripts/kb_snapshot.py")
    repo_root = tmp_path / "openhive"
    repo_root.mkdir()
    kb_root = tmp_path / "openhive-internal-docs" / "kb"
    (kb_root / "wiki" / "indexes").mkdir(parents=True)

    snapshot = module.Snapshot(
        total_markdown_files=2,
        source_notes=0,
        systems=0,
        concepts=0,
        flows=0,
        decisions=0,
        answers=0,
        audits=0,
        prompts=0,
        templates=0,
        status_counts={},
    )

    rendered = module._markdown(snapshot, repo_root, kb_root)

    assert "- [[index]] - `../openhive-internal-docs/kb/wiki/indexes/index.md`" in rendered
    assert "- [[index]] - `internal-docs/kb/wiki/indexes/index.md`" not in rendered


def test_vendored_kb_status_report_accepts_sibling_private_repo_paths(tmp_path) -> None:
    module = _load_module("tools/vendor/llm-knowledge-base/scripts/kb_status_report.py")
    repo_root = tmp_path / "openhive"
    repo_root.mkdir()
    private_repo = tmp_path / "openhive-internal-docs"
    target = private_repo / "kb" / "wiki" / "indexes" / "index.md"
    target.parent.mkdir(parents=True)
    target.write_text("# Index\n", encoding="utf-8")

    note = repo_root / "kb-note.md"
    note.write_text("See `../openhive-internal-docs/kb/wiki/indexes/index.md`.\n", encoding="utf-8")

    issues, backlinks = module._check_links([note], repo_root)

    assert issues == []
    assert note.resolve() in backlinks[target.resolve()]
