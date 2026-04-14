"""L3 — Bootstrap script behavior validation.

Runs scripts/k8s/bootstrap-config.sh in a temp directory and asserts:
- Non-destructive: existing files are preserved
- Idempotent: running twice produces same result
- Version marker: .version file written
- Env vars: BOOTSTRAP_SOURCE, BOOTSTRAP_TARGET, BOOTSTRAP_VERSION honored

Skipped when POSIX sh is not available.
"""

from __future__ import annotations

import subprocess

import pytest

from .conftest import BOOTSTRAP_SCRIPT, skip_if_no_sh


def _run_bootstrap(
    source: str,
    target: str,
    version: str = "v-test",
    *,
    timeout: int = 10,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["sh", str(BOOTSTRAP_SCRIPT)],
        env={
            "BOOTSTRAP_SOURCE": source,
            "BOOTSTRAP_TARGET": target,
            "BOOTSTRAP_VERSION": version,
            "PATH": "/usr/bin:/bin:/usr/local/bin",
        },
        capture_output=True,
        text=True,
        timeout=timeout,
    )


@skip_if_no_sh
class TestBootstrapScript:
    """Bootstrap config init script behavior."""

    def test_creates_target_directory(self, tmp_path):
        source = tmp_path / "source"
        source.mkdir()
        (source / "defaults.yaml").write_text("key: value\n")

        target = tmp_path / "target"
        result = _run_bootstrap(str(source), str(target))

        assert result.returncode == 0
        assert target.exists()
        assert (target / "defaults.yaml").exists()
        assert (target / "defaults.yaml").read_text() == "key: value\n"

    def test_preserves_existing_files(self, tmp_path):
        """Existing files in target must NOT be overwritten."""
        source = tmp_path / "source"
        source.mkdir()
        (source / "config.yaml").write_text("default: value\n")

        target = tmp_path / "target"
        target.mkdir()
        (target / "config.yaml").write_text("custom: override\n")

        result = _run_bootstrap(str(source), str(target))

        assert result.returncode == 0
        # Custom content must be preserved
        assert (target / "config.yaml").read_text() == "custom: override\n"

    def test_writes_version_marker(self, tmp_path):
        source = tmp_path / "source"
        source.mkdir()
        target = tmp_path / "target"

        result = _run_bootstrap(str(source), str(target), "v2.0-w24")

        assert result.returncode == 0
        version_file = target / ".version"
        assert version_file.exists()
        assert version_file.read_text().strip() == "v2.0-w24"

    def test_idempotent_on_second_run(self, tmp_path):
        """Running twice produces the same result."""
        source = tmp_path / "source"
        source.mkdir()
        (source / "file.txt").write_text("hello\n")
        target = tmp_path / "target"

        _run_bootstrap(str(source), str(target), "v1")
        content_after_first = (target / "file.txt").read_text()
        version_after_first = (target / ".version").read_text()

        _run_bootstrap(str(source), str(target), "v2")
        # File should still have v1 content (not overwritten)
        assert (target / "file.txt").read_text() == content_after_first
        # Version marker should be updated to v2
        assert (target / ".version").read_text().strip() == "v2"

    def test_handles_nested_directories(self, tmp_path):
        """Bootstrap should create nested directory structure."""
        source = tmp_path / "source"
        (source / "sub" / "dir").mkdir(parents=True)
        (source / "sub" / "dir" / "nested.txt").write_text("deep\n")
        target = tmp_path / "target"

        result = _run_bootstrap(str(source), str(target))

        assert result.returncode == 0
        assert (target / "sub" / "dir" / "nested.txt").exists()
        assert (target / "sub" / "dir" / "nested.txt").read_text() == "deep\n"
