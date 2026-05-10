"""Tests for Business Operations live-proof readiness reporting."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = REPO_ROOT / "scripts" / "verify" / "business_ops_readiness.py"

_SPEC = importlib.util.spec_from_file_location("business_ops_readiness", SCRIPT_PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
business_ops_readiness = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = business_ops_readiness
_SPEC.loader.exec_module(business_ops_readiness)


def test_evaluate_readiness_reports_missing_env_without_values() -> None:
    env = {
        "FEISHU_APP_ID": "cli_a_fake_app",
        "FEISHU_APP_SECRET": "sk_live_should_not_render",
    }

    readiness = business_ops_readiness.evaluate_readiness(
        env=env,
        lane_ids=["feishu_source_ingestion"],
    )

    assert len(readiness) == 1
    result = readiness[0]
    assert result.status == "blocked_by_environment"
    assert result.configured_env == ("FEISHU_APP_ID", "FEISHU_APP_SECRET")
    assert "FEISHU_VERIFICATION_TOKEN" in result.missing_env
    rendered = business_ops_readiness.readiness_to_text(readiness)
    assert "sk_live_should_not_render" not in rendered
    assert "FEISHU_APP_SECRET" in rendered


def test_evaluate_readiness_marks_lane_ready_when_all_required_keys_have_values(tmp_path: Path) -> None:
    env = {
        "SERVER_URL": "http://127.0.0.1:8080",
        "TEST_ADMIN_TOKEN": "admin-token-value",
        "HIVE_SANDBOX_URL": "http://127.0.0.1:8091",
        "BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID": "project_1",
    }

    readiness = business_ops_readiness.evaluate_readiness(
        env=env,
        lane_ids=["work_run_artifact"],
        artifacts_root=tmp_path,
    )

    assert readiness[0].status == "ready"
    assert readiness[0].missing_env == ()
    assert readiness[0].blocker is None
    assert readiness[0].proof_level == "tested"


def test_work_run_artifact_lane_accepts_admin_login_pair_without_token(tmp_path: Path) -> None:
    readiness = business_ops_readiness.evaluate_readiness(
        env={
            "SERVER_URL": "http://127.0.0.1:8080",
            "HIVE_SANDBOX_URL": "http://127.0.0.1:8091",
            "BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID": "project_1",
            "HIVE_ADMIN_USERNAME": "admin",
            "HIVE_ADMIN_PASSWORD": "secret-password",
        },
        lane_ids=["work_run_artifact"],
        artifacts_root=tmp_path,
    )

    rendered = business_ops_readiness.readiness_to_text(readiness)

    assert readiness[0].status == "ready"
    assert readiness[0].missing_env == ()
    assert readiness[0].configured_env == (
        "SERVER_URL",
        "HIVE_SANDBOX_URL",
        "BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID",
        "HIVE_ADMIN_USERNAME",
        "HIVE_ADMIN_PASSWORD",
    )
    assert "secret-password" not in rendered
    assert "HIVE_ADMIN_PASSWORD" in rendered


def test_work_run_artifact_lane_still_reports_token_missing_without_auth_pair(tmp_path: Path) -> None:
    readiness = business_ops_readiness.evaluate_readiness(
        env={
            "SERVER_URL": "http://127.0.0.1:8080",
            "HIVE_SANDBOX_URL": "http://127.0.0.1:8091",
            "BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID": "project_1",
        },
        lane_ids=["work_run_artifact"],
        artifacts_root=tmp_path,
    )

    assert readiness[0].status == "blocked_by_environment"
    assert readiness[0].missing_env == ("TEST_ADMIN_TOKEN",)


def test_env_file_values_are_merged_without_overriding_process_env(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "SERVER_URL=http://from-file\n"
        "TEST_ADMIN_TOKEN=file-token\n"
        "HIVE_SANDBOX_URL=http://sandbox\n"
        "BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID=project-from-file\n",
        encoding="utf-8",
    )

    env = business_ops_readiness.merged_environment(
        base_env={"SERVER_URL": "http://from-process"},
        env_files=[env_file],
    )

    assert env["SERVER_URL"] == "http://from-process"
    assert env["TEST_ADMIN_TOKEN"] == "file-token"
    readiness = business_ops_readiness.evaluate_readiness(
        env=env,
        lane_ids=["work_run_artifact"],
    )
    assert readiness[0].status == "ready"


def test_default_env_files_keep_repo_env_precedence_over_generated_proof_env(tmp_path: Path) -> None:
    repo_env = tmp_path / ".env"
    proof_env = tmp_path / ".artifacts" / "business-operations-platform-live-proof" / "business-ops-proof.env"
    proof_env.parent.mkdir(parents=True)
    repo_env.write_text("SERVER_URL=http://repo\n", encoding="utf-8")
    proof_env.write_text("SERVER_URL=http://proof\n", encoding="utf-8")

    defaults = business_ops_readiness.default_env_files(repo_root=tmp_path)
    env = business_ops_readiness.merged_environment(base_env={}, env_files=defaults)

    assert defaults == [proof_env, repo_env]
    assert env["SERVER_URL"] == "http://repo"


def test_default_env_files_can_supply_work_run_non_secret_values(tmp_path: Path) -> None:
    proof_env = tmp_path / ".artifacts" / "business-operations-platform-live-proof" / "business-ops-proof.env"
    proof_env.parent.mkdir(parents=True)
    proof_env.write_text(
        "SERVER_URL=http://127.0.0.1:8080\n"
        "HIVE_SANDBOX_URL=http://127.0.0.1:8091\n"
        "BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID=project_1\n",
        encoding="utf-8",
    )

    env = business_ops_readiness.merged_environment(
        base_env={"HIVE_ADMIN_USERNAME": "admin", "HIVE_ADMIN_PASSWORD": "secret-password"},
        env_files=business_ops_readiness.default_env_files(repo_root=tmp_path),
    )
    readiness = business_ops_readiness.evaluate_readiness(
        env=env,
        lane_ids=["work_run_artifact"],
        artifacts_root=tmp_path,
    )

    rendered = business_ops_readiness.readiness_to_text(readiness)
    assert readiness[0].status == "ready"
    assert "secret-password" not in rendered


def test_json_report_contains_only_key_names_not_secret_values() -> None:
    readiness = business_ops_readiness.evaluate_readiness(
        env={
            "BUSINESS_OPS_OUTCOME_CONNECTOR_ID": "fixture-secret-connector",
            "BUSINESS_OPS_OUTCOME_EXTERNAL_REF": "external-ref-secret",
            "BUSINESS_OPS_OUTCOME_TEST_PROJECT_ID": "project-secret",
        },
        lane_ids=["outcome_sync"],
    )

    rendered = business_ops_readiness.readiness_to_json(readiness)

    assert "fixture-secret-connector" not in rendered
    assert "external-ref-secret" not in rendered
    assert "project-secret" not in rendered
    assert "BUSINESS_OPS_OUTCOME_CONNECTOR_ID" in rendered


def test_artifact_secret_hygiene_blocks_live_proof_without_rendering_values(tmp_path: Path) -> None:
    artifact = tmp_path / "feishu-outcome-sync.json"
    artifact.write_text(
        '{"proof_lane_id": "outcome_sync", "status": "succeeded", "leak": "super-secret-token"}',
        encoding="utf-8",
    )

    readiness = business_ops_readiness.evaluate_readiness(
        env={
            "BUSINESS_OPS_OUTCOME_CONNECTOR_ID": "feishu.message.publish",
            "BUSINESS_OPS_OUTCOME_EXTERNAL_REF": "om_safe_message",
            "BUSINESS_OPS_OUTCOME_TEST_PROJECT_ID": "project_1",
            "FEISHU_APP_SECRET": "super-secret-token",
        },
        lane_ids=["outcome_sync"],
        artifacts_root=tmp_path,
    )

    rendered = business_ops_readiness.readiness_to_json(readiness)
    text = business_ops_readiness.readiness_to_text(readiness)
    assert readiness[0].status == "blocked_by_environment"
    assert readiness[0].proof_level == "blocked_by_environment"
    assert readiness[0].artifact_path is not None
    assert readiness[0].artifact_secret_key_matches == ("FEISHU_APP_SECRET",)
    assert "FEISHU_APP_SECRET" in rendered
    assert "FEISHU_APP_SECRET" in text
    assert "super-secret-token" not in rendered
    assert "super-secret-token" not in text


def test_fixture_external_closed_loop_lane_is_local_ready_without_env() -> None:
    readiness = business_ops_readiness.evaluate_readiness(
        env={},
        lane_ids=["fixture_external_closed_loop"],
    )

    assert readiness[0].status == "ready"
    assert readiness[0].configured_env == ()
    assert readiness[0].missing_env == ()
    assert readiness[0].blocker is None
    assert readiness[0].proof_level in {"tested", "live_proven"}


def test_tenant_live_lane_reports_exact_missing_env_without_values() -> None:
    readiness = business_ops_readiness.evaluate_readiness(
        env={"BUSINESS_OPS_TENANT_CONNECTOR_ID": "secret-live-connector"},
        lane_ids=["tenant_live_proven"],
    )

    rendered = business_ops_readiness.readiness_to_json(readiness)

    assert readiness[0].status == "blocked_by_environment"
    assert "BUSINESS_OPS_TENANT_TARGET_BINDING_ID" in readiness[0].missing_env
    assert "secret-live-connector" not in rendered


def test_feishu_base_closed_loop_artifact_can_prove_sandbox_and_tenant_lanes(tmp_path: Path) -> None:
    artifact = tmp_path / "feishu-base-closed-loop.json"
    artifact.write_text(
        '{'
        '"proof_lane_id": "feishu_base_closed_loop", '
        '"status": "succeeded", '
        '"closed_loop_lanes": ["sandbox_external_closed_loop", "tenant_live_proven"]'
        '}',
        encoding="utf-8",
    )
    env = {
        "BUSINESS_OPS_SANDBOX_CONNECTOR_ID": "feishu.base.record",
        "BUSINESS_OPS_SANDBOX_TARGET_BINDING_ID": "base-binding",
        "BUSINESS_OPS_SANDBOX_TEST_PROJECT_ID": "project_1",
        "BUSINESS_OPS_SANDBOX_TEST_ACTOR_ID": "proof-operator",
        "BUSINESS_OPS_TENANT_CONNECTOR_ID": "feishu.base.record",
        "BUSINESS_OPS_TENANT_TARGET_BINDING_ID": "base-binding",
        "BUSINESS_OPS_TENANT_TEST_PROJECT_ID": "project_1",
        "BUSINESS_OPS_TENANT_TEST_ACTOR_ID": "proof-operator",
    }

    readiness = business_ops_readiness.evaluate_readiness(
        env=env,
        lane_ids=["sandbox_external_closed_loop", "tenant_live_proven"],
        artifacts_root=tmp_path,
    )

    rendered = business_ops_readiness.readiness_to_json(readiness)
    assert [item.status for item in readiness] == ["ready", "ready"]
    assert [item.proof_level for item in readiness] == ["live_proven", "live_proven"]
    assert all(item.artifact_path is not None for item in readiness)
    assert "base-binding" not in rendered


def test_fixture_external_closed_loop_lane_reports_live_proof_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "fixture-closed-loop.json"
    artifact.write_text(
        '{"proof_lane_id": "fixture_external_closed_loop", "status": "succeeded"}',
        encoding="utf-8",
    )

    readiness = business_ops_readiness.evaluate_readiness(
        env={},
        lane_ids=["fixture_external_closed_loop"],
        artifacts_root=tmp_path,
    )

    assert readiness[0].status == "ready"
    assert readiness[0].proof_level == "live_proven"
    assert readiness[0].artifact_path is not None


def test_work_run_artifact_lane_reports_live_proof_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "work-run-artifact.json"
    artifact.write_text(
        '{"proof_lane_id": "work_run_artifact", "status": "succeeded"}',
        encoding="utf-8",
    )

    readiness = business_ops_readiness.evaluate_readiness(
        env={
            "SERVER_URL": "http://127.0.0.1:8080",
            "TEST_ADMIN_TOKEN": "admin-token-value",
            "HIVE_SANDBOX_URL": "http://127.0.0.1:8091",
            "BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID": "project_1",
        },
        lane_ids=["work_run_artifact"],
        artifacts_root=tmp_path,
    )

    assert readiness[0].status == "ready"
    assert readiness[0].proof_level == "live_proven"
    assert readiness[0].artifact_path is not None


def test_external_writeback_lane_reports_live_proof_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "feishu-writeback.json"
    artifact.write_text(
        '{"proof_lane_id": "external_writeback", "status": "succeeded"}',
        encoding="utf-8",
    )

    readiness = business_ops_readiness.evaluate_readiness(
        env={
            "BUSINESS_OPS_WRITEBACK_CONNECTOR_ID": "feishu.message.publish",
            "BUSINESS_OPS_WRITEBACK_TARGET_BINDING_ID": "feishu-publish-test",
            "BUSINESS_OPS_WRITEBACK_TEST_PROJECT_ID": "project_1",
            "BUSINESS_OPS_WRITEBACK_TEST_ACTOR_ID": "proof-operator",
        },
        lane_ids=["external_writeback"],
        artifacts_root=tmp_path,
    )

    rendered = business_ops_readiness.readiness_to_json(readiness)
    assert readiness[0].status == "ready"
    assert readiness[0].proof_level == "live_proven"
    assert readiness[0].artifact_path is not None
    assert "feishu-publish-test" not in rendered


def test_outcome_sync_lane_reports_live_proof_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "feishu-outcome-sync.json"
    artifact.write_text(
        '{"proof_lane_id": "outcome_sync", "status": "succeeded"}',
        encoding="utf-8",
    )

    readiness = business_ops_readiness.evaluate_readiness(
        env={
            "BUSINESS_OPS_OUTCOME_CONNECTOR_ID": "feishu.message.publish",
            "BUSINESS_OPS_OUTCOME_EXTERNAL_REF": "om_safe_message",
            "BUSINESS_OPS_OUTCOME_TEST_PROJECT_ID": "project_1",
        },
        lane_ids=["outcome_sync"],
        artifacts_root=tmp_path,
    )

    rendered = business_ops_readiness.readiness_to_json(readiness)
    assert readiness[0].status == "ready"
    assert readiness[0].proof_level == "live_proven"
    assert readiness[0].artifact_path is not None
    assert "om_safe_message" not in rendered


def test_market_intelligence_fixture_lane_reports_live_proof_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "market-intelligence-fixture.json"
    artifact.write_text(
        '{"proof_lane_id": "market_intelligence_fixture", "status": "succeeded"}',
        encoding="utf-8",
    )

    readiness = business_ops_readiness.evaluate_readiness(
        env={},
        lane_ids=["market_intelligence_fixture"],
        artifacts_root=tmp_path,
    )

    assert readiness[0].status == "ready"
    assert readiness[0].proof_level == "live_proven"
    assert readiness[0].artifact_path is not None


def test_market_intelligence_live_lane_reports_live_proof_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "market-intelligence-live.json"
    artifact.write_text(
        '{"proof_lane_id": "market_intelligence", "status": "succeeded"}',
        encoding="utf-8",
    )

    readiness = business_ops_readiness.evaluate_readiness(
        env={
            "BUSINESS_OPS_MARKET_SOURCE_FIXTURE_OR_FEED": "feishu.group_message.source:binding",
            "BUSINESS_OPS_MARKET_TEST_PROJECT_ID": "project_1",
            "BUSINESS_OPS_MARKET_OUTPUT_TARGET": "feishu.base.record:target",
        },
        lane_ids=["market_intelligence"],
        artifacts_root=tmp_path,
    )

    rendered = business_ops_readiness.readiness_to_json(readiness)
    assert readiness[0].status == "ready"
    assert readiness[0].proof_level == "live_proven"
    assert readiness[0].artifact_path is not None
    assert "feishu.group_message.source:binding" not in rendered
    assert "feishu.base.record:target" not in rendered


def test_customer_signal_triage_live_lane_reports_live_proof_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "customer-signal-triage-live.json"
    artifact.write_text(
        '{"proof_lane_id": "customer_signal_triage", "status": "succeeded"}',
        encoding="utf-8",
    )

    readiness = business_ops_readiness.evaluate_readiness(
        env={
            "BUSINESS_OPS_CUSTOMER_SOURCE_FIXTURE_OR_FEED": "feishu.group_message.source:binding",
            "BUSINESS_OPS_CUSTOMER_TEST_PROJECT_ID": "project_1",
            "BUSINESS_OPS_CUSTOMER_OUTPUT_TARGET": "feishu.base.record:target",
        },
        lane_ids=["customer_signal_triage"],
        artifacts_root=tmp_path,
    )

    rendered = business_ops_readiness.readiness_to_json(readiness)
    assert readiness[0].status == "ready"
    assert readiness[0].proof_level == "live_proven"
    assert readiness[0].artifact_path is not None
    assert "feishu.group_message.source:binding" not in rendered
    assert "feishu.base.record:target" not in rendered


def test_policy_monitor_live_lane_reports_live_proof_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "policy-monitor-live.json"
    artifact.write_text(
        '{"proof_lane_id": "policy_monitor", "status": "succeeded"}',
        encoding="utf-8",
    )

    readiness = business_ops_readiness.evaluate_readiness(
        env={
            "BUSINESS_OPS_POLICY_SOURCE_FIXTURE_OR_FEED": "feishu.group_message.source:binding",
            "BUSINESS_OPS_POLICY_TEST_PROJECT_ID": "project_1",
            "BUSINESS_OPS_POLICY_OUTPUT_TARGET": "feishu.base.record:target",
        },
        lane_ids=["policy_monitor"],
        artifacts_root=tmp_path,
    )

    rendered = business_ops_readiness.readiness_to_json(readiness)
    assert readiness[0].status == "ready"
    assert readiness[0].proof_level == "live_proven"
    assert readiness[0].artifact_path is not None
    assert "feishu.group_message.source:binding" not in rendered
    assert "feishu.base.record:target" not in rendered


def test_non_feishu_expansion_lanes_are_blocked_until_live_env_exists(tmp_path: Path) -> None:
    readiness = business_ops_readiness.evaluate_readiness(
        env={},
        lane_ids=["dingtalk_source_ingestion", "gmail_source_ingestion", "crm_writeback", "social_source_feed"],
        artifacts_root=tmp_path,
    )

    assert {item.lane_id for item in readiness} == {
        "dingtalk_source_ingestion",
        "gmail_source_ingestion",
        "crm_writeback",
        "social_source_feed",
    }
    assert all(item.status == "blocked_by_environment" for item in readiness)
    assert all(item.proof_level == "blocked_by_environment" for item in readiness)


def test_strict_defaults_report_but_do_not_block_expansion_lanes(tmp_path: Path) -> None:
    readiness = business_ops_readiness.evaluate_readiness(
        env={},
        lane_ids=["dingtalk_source_ingestion", "gmail_source_ingestion", "crm_writeback", "social_source_feed"],
        artifacts_root=tmp_path,
    )

    assert business_ops_readiness.strict_blocking_lanes(readiness) == ()


def test_strict_blocks_explicitly_requested_expansion_lanes(tmp_path: Path) -> None:
    readiness = business_ops_readiness.evaluate_readiness(
        env={},
        lane_ids=["dingtalk_source_ingestion"],
        artifacts_root=tmp_path,
    )

    blocking = business_ops_readiness.strict_blocking_lanes(
        readiness,
        requested_lane_ids=["dingtalk_source_ingestion"],
    )

    assert [item.lane_id for item in blocking] == ["dingtalk_source_ingestion"]


def test_strict_defaults_still_block_core_release_lanes(tmp_path: Path) -> None:
    readiness = business_ops_readiness.evaluate_readiness(
        env={},
        lane_ids=["customer_signal_triage"],
        artifacts_root=tmp_path,
    )

    blocking = business_ops_readiness.strict_blocking_lanes(readiness)

    assert [item.lane_id for item in blocking] == ["customer_signal_triage"]


def test_unknown_lane_fails_loudly() -> None:
    try:
        business_ops_readiness.evaluate_readiness(env={}, lane_ids=["missing_lane"])
    except ValueError as exc:
        assert "missing_lane" in str(exc)
    else:  # pragma: no cover - assertion guard
        raise AssertionError("expected ValueError")
