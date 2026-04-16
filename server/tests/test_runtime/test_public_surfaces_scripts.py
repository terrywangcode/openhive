"""Tests for the public-surface update helpers."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
COMMON_PATH = REPO_ROOT / "scripts" / "public_surfaces_common.py"
UPDATE_PATH = REPO_ROOT / "scripts" / "update_public_surfaces.py"

_COMMON_SPEC = importlib.util.spec_from_file_location("openhive_public_surfaces_common", COMMON_PATH)
assert _COMMON_SPEC is not None
assert _COMMON_SPEC.loader is not None
common = importlib.util.module_from_spec(_COMMON_SPEC)
sys.modules[_COMMON_SPEC.name] = common
sys.modules["public_surfaces_common"] = common
_COMMON_SPEC.loader.exec_module(common)

_UPDATE_SPEC = importlib.util.spec_from_file_location("openhive_update_public_surfaces", UPDATE_PATH)
assert _UPDATE_SPEC is not None
assert _UPDATE_SPEC.loader is not None
update_public_surfaces = importlib.util.module_from_spec(_UPDATE_SPEC)
sys.modules[_UPDATE_SPEC.name] = update_public_surfaces
_UPDATE_SPEC.loader.exec_module(update_public_surfaces)


def test_parse_status_lines_handles_basic_and_renamed_paths() -> None:
    paths = common.parse_status_lines([
        " M docs/ARCHITECTURE.md",
        "A  docs/public-context/index.md",
        "R  docs/old.md -> docs/new.md",
        "?? scripts/update_public_surfaces.py",
    ])

    assert paths == [
        "docs/ARCHITECTURE.md",
        "docs/new.md",
        "docs/public-context/index.md",
        "scripts/update_public_surfaces.py",
    ]


def test_scan_changed_paths_collects_context_updates_and_sync_targets() -> None:
    report = common.scan_changed_paths(
        ["server/hive/agent/runtime.py", "docs/positioning.md"],
        common.load_rules(),
    )

    assert "docs/public-context/product-overview.md" in report.must_update
    assert "docs/public-context/public-architecture.md" in report.must_update
    assert "docs/public-context/changelog-for-web-properties.md" in report.must_update
    assert "docs/positioning.md" in report.should_review
    assert report.sync_targets == ("marketplace", "site")
    assert any("HiveAgent runtime model" in note for note in report.notes)


def test_determine_changed_paths_prefers_explicit_paths() -> None:
    paths = update_public_surfaces.determine_changed_paths(["docs/ARCHITECTURE.md", "docs/ARCHITECTURE.md"])

    assert paths == ["docs/ARCHITECTURE.md"]


def test_validate_public_context_passes_for_repo_scaffold() -> None:
    issues = common.validate_public_context()

    assert common.issues_exit_code(issues) == 0


def test_render_scan_report_has_expected_sections() -> None:
    report = common.scan_changed_paths(["docs/public-context/index.md"], common.load_rules())
    rendered = common.render_scan_report(report)

    assert "# Public Surface Update Report" in rendered
    assert "## Must Update" in rendered
    assert "`site`" in rendered
