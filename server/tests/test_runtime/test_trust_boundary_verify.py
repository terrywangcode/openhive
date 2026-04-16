"""Tests for the release-oriented trust-boundary verification script."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = REPO_ROOT / "scripts" / "verify" / "trust_boundary.py"

_SPEC = importlib.util.spec_from_file_location("openhive_trust_boundary_verify", SCRIPT_PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
trust_boundary = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = trust_boundary
_SPEC.loader.exec_module(trust_boundary)


def test_build_pytest_command_uses_expected_targets() -> None:
    command = trust_boundary.build_pytest_command(python_executable="/tmp/python")

    assert command[:3] == ["/tmp/python", "-m", "pytest"]
    assert command[-1] == "-q"
    assert (
        "server/tests/test_agent/test_tools/test_project_command_executor.py::"
        "test_rejects_vendor_api_egress_even_when_allowlisted"
    ) in command
    assert (
        "server/tests/test_agent/test_memory_search.py::"
        "test_text_embedder_uses_fallback_without_reading_settings"
    ) in command
    assert (
        "server/tests/test_container/test_agent_runtime_bootstrap.py::"
        "test_build_agent_runtime_from_env_uses_relay_without_plaintext_api_key"
    ) in command
    assert (
        "server/tests/test_container/test_sandbox_command_api.py::"
        "test_command_api_rejects_vendor_registry_even_when_allowlisted"
    ) in command
    assert (
        "server/tests/test_k8s/test_manifests.py::"
        "TestNetworkPolicies::test_agent_policy_has_no_external_ipblock_egress"
    ) in command


def test_default_scan_paths_point_at_repo_fixture() -> None:
    paths = trust_boundary.default_scan_paths()

    assert len(paths) == 1
    assert paths[0].is_dir()
    assert paths[0].name == "clean"


def test_scan_paths_for_secret_leaks_detects_known_patterns(tmp_path: Path) -> None:
    log_path = tmp_path / "run.log"
    log_path.write_text("token=relay-secret-value\nOPENAI_API_KEY=sk-secret12345\n", encoding="utf-8")

    issues = trust_boundary.scan_paths_for_secret_leaks([tmp_path])

    assert len(issues) == 2
    assert {issue.name for issue in issues} == {"secret-leak:token-assignment", "secret-leak:openai-key"}


def test_scan_paths_for_secret_leaks_ignores_non_text_files(tmp_path: Path) -> None:
    binary_path = tmp_path / "artifact.bin"
    binary_path.write_bytes(b"\xff\x00\x01token=should-not-be-read")

    issues = trust_boundary.scan_paths_for_secret_leaks([tmp_path])

    assert issues == []


def test_scan_paths_for_secret_leaks_passes_clean_directory(tmp_path: Path) -> None:
    clean_path = tmp_path / "summary.txt"
    clean_path.write_text("relay-backed checks passed without leakage\n", encoding="utf-8")

    issues = trust_boundary.scan_paths_for_secret_leaks([tmp_path])

    assert issues == []


def test_repo_fixture_scan_path_is_clean() -> None:
    issues = trust_boundary.scan_paths_for_secret_leaks(trust_boundary.default_scan_paths())

    assert issues == []
