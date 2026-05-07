#!/usr/bin/env python3
"""Run a live Feishu-backed Customer Signal Triage closed-loop proof."""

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

PACK_ID = "customer_signal_triage"
PROOF_LANE_ID = "customer_signal_triage"
DEFAULT_OUTPUT = (
    REPO_ROOT / ".artifacts" / "business-operations-platform-live-proof" / "customer-signal-triage-live.json"
)

CONFIG = SingleSignalFeishuBaseProofConfig(
    pack_id=PACK_ID,
    proof_lane_id=PROOF_LANE_ID,
    project_name_prefix="Business Ops Customer Signal Live",
    project_keywords=("customer signal live proof",),
    actor_id="customer-signal-live-proof-operator",
    agent_id_prefix="customer-live-proof",
    source_binding_prefix="customer-feishu-source",
    source_proof_feed="customer_signal_triage_live",
    source_display_name="Live Feishu customer-risk source",
    signal_extra_defaults={"subject_label": "Live Proof Customer", "subject_kind": "customer"},
    target_binding_prefix="customer-feishu-base",
    target_display_name="Customer Signal Feishu Base lifecycle target",
    allowed_action="notify_owner",
    message_text=(
        "OpenHive customer proof: Live Proof Customer says they may churn and not renew unless "
        "the promised renewal follow-up happens before Friday."
    ),
    proposal_label="customer signal proposal",
    missing_proposal_error="Live customer source did not create a Customer Signal Triage proposal.",
    approval_message="Customer Signal Triage live proposal approved for Feishu Base connector execution.",
    default_description="Customer Signal Triage live proposal.",
    materialized_error="Customer Signal Triage proposal metadata was not materialized.",
    execution_external_ref_error="Customer Signal Feishu Base execution did not persist external ref.",
    sync_error_prefix="Customer signal live outcome sync failed",
    missing_outcome_error="Customer signal live synced outcome row was not found.",
    claim_boundary=(
        "Live Customer Signal Triage proof using Feishu group messages as the authorized customer-risk "
        "source feed and Feishu Base as the external lifecycle target. This proves source connector "
        "normalization, pack-scoped proposal creation, approval, external writeback, external status "
        "update, and outcome sync. It does not claim production customer workflow resolution, automatic "
        "CSM assignment, CRM writeback, or non-Feishu provider coverage."
    ),
    proof_env_source_key="BUSINESS_OPS_CUSTOMER_SOURCE_FIXTURE_OR_FEED",
    proof_env_project_key="BUSINESS_OPS_CUSTOMER_TEST_PROJECT_ID",
    proof_env_target_key="BUSINESS_OPS_CUSTOMER_OUTPUT_TARGET",
    print_label="Customer Signal Triage",
    sender_display_name="OpenHive Customer Signal Live Proof",
    group_display_name="Feishu Customer Signal Proof Feed",
    normalization_error="Feishu source connector did not normalize the live customer signal.",
    ingestion_error_prefix="Live customer source ingestion failed",
)


async def run_customer_signal_live_proof(*, output: Path, proof_env: Path, migrate: bool) -> int:
    return await run_single_signal_feishu_base_live_proof(CONFIG, output=output, proof_env=proof_env, migrate=migrate)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Path for sanitized proof JSON.")
    parser.add_argument(
        "--proof-env",
        type=Path,
        default=DEFAULT_PROOF_ENV,
        help="Non-secret proof env file to update with generated customer proof ids.",
    )
    parser.add_argument("--no-migrate", action="store_true", help="Skip pending DB migrations before running proof.")
    args = parser.parse_args()
    return asyncio.run(
        run_customer_signal_live_proof(output=args.output, proof_env=args.proof_env, migrate=not args.no_migrate)
    )


if __name__ == "__main__":
    raise SystemExit(main())
