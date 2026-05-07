#!/usr/bin/env python3
"""Run a live Feishu-backed Policy Monitor closed-loop proof."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.demo.business_ops_feishu_base_live_harness import (  # noqa: E402
    DEFAULT_PROOF_ENV,
    SingleSignalFeishuBaseProofConfig,
    run_single_signal_feishu_base_live_proof,
)

PACK_ID = "policy_monitor"
PROOF_LANE_ID = "policy_monitor"
DEFAULT_OUTPUT = REPO_ROOT / ".artifacts" / "business-operations-platform-live-proof" / "policy-monitor-live.json"

CONFIG = SingleSignalFeishuBaseProofConfig(
    pack_id=PACK_ID,
    proof_lane_id=PROOF_LANE_ID,
    project_name_prefix="Business Ops Policy Monitor Live",
    project_keywords=("policy monitor live proof",),
    actor_id="policy-monitor-live-proof-operator",
    agent_id_prefix="policy-live-proof",
    source_binding_prefix="policy-feishu-source",
    source_proof_feed="policy_monitor_live",
    source_display_name="Live Feishu policy update source",
    signal_extra_defaults={"subject_label": "Example Data Protection Bulletin", "subject_kind": "policy"},
    target_binding_prefix="policy-feishu-base",
    target_display_name="Policy Monitor Feishu Base lifecycle target",
    allowed_action="create_task_stub",
    message_text=(
        "OpenHive policy proof: Example Data Protection Bulletin says new reporting controls are required "
        "within 30 days of the effective date, and a penalty may apply for missed audit evidence."
    ),
    proposal_label="policy monitor proposal",
    missing_proposal_error="Live policy source did not create a Policy Monitor proposal.",
    approval_message="Policy Monitor live proposal approved for Feishu Base connector execution.",
    default_description="Policy Monitor live proposal.",
    materialized_error="Policy Monitor proposal metadata was not materialized.",
    execution_external_ref_error="Policy Monitor Feishu Base execution did not persist external ref.",
    sync_error_prefix="Policy Monitor live outcome sync failed",
    missing_outcome_error="Policy Monitor live synced outcome row was not found.",
    claim_boundary=(
        "Live Policy Monitor proof using Feishu group messages as the authorized policy update "
        "source feed and Feishu Base as the external lifecycle target. This proves source connector "
        "normalization, pack-scoped proposal creation, approval, external writeback, external status "
        "update, and outcome sync. It does not claim production compliance workflow resolution, legal "
        "review completion, regulatory advice, or non-Feishu provider coverage."
    ),
    proof_env_source_key="BUSINESS_OPS_POLICY_SOURCE_FIXTURE_OR_FEED",
    proof_env_project_key="BUSINESS_OPS_POLICY_TEST_PROJECT_ID",
    proof_env_target_key="BUSINESS_OPS_POLICY_OUTPUT_TARGET",
    print_label="Policy Monitor",
    sender_display_name="OpenHive Policy Monitor Live Proof",
    group_display_name="Feishu Policy Monitor Proof Feed",
    normalization_error="Feishu source connector did not normalize the live policy signal.",
    ingestion_error_prefix="Live policy source ingestion failed",
)


async def run_policy_monitor_live_proof(*, output: Path, proof_env: Path, migrate: bool) -> int:
    return await run_single_signal_feishu_base_live_proof(CONFIG, output=output, proof_env=proof_env, migrate=migrate)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Path for sanitized proof JSON.")
    parser.add_argument(
        "--proof-env",
        type=Path,
        default=DEFAULT_PROOF_ENV,
        help="Non-secret proof env file to update with generated policy proof ids.",
    )
    parser.add_argument("--no-migrate", action="store_true", help="Skip pending DB migrations before running proof.")
    args = parser.parse_args()
    return asyncio.run(
        run_policy_monitor_live_proof(output=args.output, proof_env=args.proof_env, migrate=not args.no_migrate)
    )


if __name__ == "__main__":
    raise SystemExit(main())
