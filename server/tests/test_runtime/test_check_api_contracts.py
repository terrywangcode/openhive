"""Tests for the API contract sync checker."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_module():
    script_path = Path(__file__).resolve().parents[2] / "scripts" / "check_api_contracts.py"
    spec = importlib.util.spec_from_file_location("check_api_contracts", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


check_api_contracts = _load_module()


def test_current_repo_contract_artifacts_are_in_sync():
    mismatches = check_api_contracts.check_contract_artifacts(
        check_api_contracts.build_expected_contract_artifacts()
    )
    assert mismatches == []


def test_contract_checker_reports_mismatch(tmp_path: Path):
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("actual\n", encoding="utf-8")

    mismatches = check_api_contracts.check_contract_artifacts({artifact: "expected\n"})

    assert len(mismatches) == 1
    assert mismatches[0].path == artifact
