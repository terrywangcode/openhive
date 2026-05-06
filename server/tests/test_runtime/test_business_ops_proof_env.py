"""Tests for safe Business Operations proof env preparation."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = REPO_ROOT / "scripts" / "verify" / "prepare_business_ops_proof_env.py"

_SPEC = importlib.util.spec_from_file_location("prepare_business_ops_proof_env", SCRIPT_PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
prepare_business_ops_proof_env = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = prepare_business_ops_proof_env
_SPEC.loader.exec_module(prepare_business_ops_proof_env)


def test_prepare_proof_env_writes_blank_sandbox_and_tenant_placeholders(tmp_path: Path) -> None:
    proof_root = tmp_path / "proof"
    output = tmp_path / "business-ops-proof.env"

    result = prepare_business_ops_proof_env.prepare_proof_env(output=output, proof_root=proof_root)

    text = output.read_text(encoding="utf-8")
    assert result.status == "prepared"
    assert "BUSINESS_OPS_SANDBOX_CONNECTOR_ID=" in text
    assert "BUSINESS_OPS_TENANT_TARGET_BINDING_ID=" in text
    assert "super-secret-value" not in text
    assert result.fixture_artifact_path is None
    assert "BUSINESS_OPS_SANDBOX_CONNECTOR_ID" in result.missing_sandbox_keys
    assert "TEST_ADMIN_TOKEN=" in text
    assert "BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID=" in text
    assert "TEST_ADMIN_TOKEN" in result.missing_work_run_keys


def test_prepare_proof_env_links_live_fixture_artifact_without_copying_values(tmp_path: Path) -> None:
    proof_root = tmp_path / "proof"
    proof_root.mkdir()
    artifact = proof_root / "fixture-closed-loop.json"
    artifact.write_text(
        '{"proof_lane_id": "fixture_external_closed_loop", "status": "succeeded", "external_ref": "safe-id"}',
        encoding="utf-8",
    )
    output = tmp_path / "business-ops-proof.env"

    result = prepare_business_ops_proof_env.prepare_proof_env(output=output, proof_root=proof_root)

    text = output.read_text(encoding="utf-8")
    assert result.fixture_artifact_path is not None
    assert "BUSINESS_OPS_FIXTURE_CLOSED_LOOP_ARTIFACT=" in text
    assert "safe-id" not in text


def test_prepare_proof_env_writes_non_secret_work_run_values(tmp_path: Path) -> None:
    output = tmp_path / "business-ops-proof.env"

    result = prepare_business_ops_proof_env.prepare_proof_env(
        output=output,
        proof_root=tmp_path / "proof",
        server_url="http://127.0.0.1:8080",
        sandbox_url="http://127.0.0.1:8091",
        work_run_project_id="project-safe-id",
    )

    text = output.read_text(encoding="utf-8")
    assert "SERVER_URL=http://127.0.0.1:8080" in text
    assert "HIVE_SANDBOX_URL=http://127.0.0.1:8091" in text
    assert "BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID=project-safe-id" in text
    assert "TEST_ADMIN_TOKEN=" in text
    assert "TEST_ADMIN_TOKEN" in result.missing_work_run_keys
    assert "SERVER_URL" not in result.missing_work_run_keys
