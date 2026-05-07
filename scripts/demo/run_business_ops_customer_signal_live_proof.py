#!/usr/bin/env python3
"""Run a live Feishu-backed Customer Signal Triage closed-loop proof.

The proof sends one real Feishu group message into the configured test group,
normalizes it through the provider-neutral source path, creates a pack-scoped
Customer Signal Triage proposal, approves the proposal, writes a Feishu Base
lifecycle record through a scoped target binding, updates that external record
as resolved, syncs the outcome, and saves only sanitized identifiers.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_ROOT = REPO_ROOT / "server"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(1, str(SERVER_ROOT))

from scripts.demo.run_business_ops_feishu_writeback_proof import _update_proof_env  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from hive.agent.scope import AgentScope  # noqa: E402
from hive.channels import ConversationKind, InboundMessage  # noqa: E402
from hive.config import get_settings  # noqa: E402
from hive.connectors.composition import build_default_connector_registry  # noqa: E402
from hive.connectors.feishu_base import (  # noqa: E402
    FEISHU_BASE_RECORD_CAPABILITY_ID,
    FEISHU_BASE_RECORD_CONNECTOR_ID,
    FEISHU_BASE_RECORD_CREDENTIAL_HANDLE,
    EnvFeishuBaseRecordClient,
)
from hive.connectors.feishu_message import EnvFeishuMessageSender  # noqa: E402
from hive.connectors.feishu_source import (  # noqa: E402
    FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
    FeishuGroupMessageSourceConnector,
)
from hive.connectors.installations import ConnectorInstallationStore, ConnectorTargetBindingCreate  # noqa: E402
from hive.connectors.source import (  # noqa: E402
    NormalizedSignalIngestionService,
    SourceBindingCreate,
    SourceBindingStore,
)
from hive.db.migration_runner import run_pending_migrations  # noqa: E402
from hive.db.scoped import ScopedDB  # noqa: E402
from hive.gateway.project_service import create_project  # noqa: E402
from hive.governance.operational_execution import OperationalActionExecutionService  # noqa: E402
from hive.governance.operational_loop import (  # noqa: E402
    OperationalActionLoopService,
    OperationalLoopProcessingResult,
)
from hive.governance.operational_outcomes import OperationalOutcomeStore, OperationalOutcomeSyncService  # noqa: E402
from hive.governance.operational_store import OperationalActionStore  # noqa: E402
from hive.runtime_workspace import default_projects_root, load_repo_env  # noqa: E402

PACK_ID = "customer_signal_triage"
PROOF_LANE_ID = "customer_signal_triage"
CUSTOMER_ACTION = "notify_owner"
DEFAULT_OUTPUT = (
    REPO_ROOT / ".artifacts" / "business-operations-platform-live-proof" / "customer-signal-triage-live.json"
)
DEFAULT_PROOF_ENV = REPO_ROOT / ".artifacts" / "business-operations-platform-live-proof" / "business-ops-proof.env"


class _CapturingLoopService:
    def __init__(self, delegate: OperationalActionLoopService) -> None:
        self.delegate = delegate
        self.results: dict[int, OperationalLoopProcessingResult] = {}

    async def process_signal(self, signal_id: int) -> OperationalLoopProcessingResult:
        result = await self.delegate.process_signal(signal_id)
        self.results[signal_id] = result
        return result


async def run_customer_signal_live_proof(*, output: Path, proof_env: Path, migrate: bool) -> int:
    load_repo_env(override=False)
    chat_id = _required_env("BUSINESS_OPS_FEISHU_TEST_GROUP_ID")
    app_token = _required_env("BUSINESS_OPS_FEISHU_BASE_APP_TOKEN")
    table_id = _required_env("BUSINESS_OPS_FEISHU_BASE_TABLE_ID")
    target_ref = {
        "base_app_id": app_token,
        "table_id": table_id,
        "title_field": _env_or_default("BUSINESS_OPS_FEISHU_BASE_TITLE_FIELD", "Title"),
        "status_field": _env_or_default("BUSINESS_OPS_FEISHU_BASE_STATUS_FIELD", "Status"),
        "proof_id_field": _env_or_default("BUSINESS_OPS_FEISHU_BASE_PROOF_ID_FIELD", "Proof ID"),
        "summary_field": _env_or_default("BUSINESS_OPS_FEISHU_BASE_SUMMARY_FIELD", "Summary"),
        "open_status": _env_or_default("BUSINESS_OPS_FEISHU_BASE_OPEN_STATUS", "open"),
        "resolved_status": _env_or_default("BUSINESS_OPS_FEISHU_BASE_RESOLVED_STATUS", "resolved"),
    }
    settings = get_settings()
    if migrate:
        await asyncio.to_thread(run_pending_migrations, settings.database_url)
    engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    projects_root = default_projects_root()
    project_name = f"Business Ops Customer Signal Live {uuid4().hex[:8]}"
    actor_id = "customer-signal-live-proof-operator"
    registry = build_default_connector_registry()

    try:
        async with session_factory() as session:
            project_id = await create_project(
                project_name=project_name,
                keywords=["customer signal live proof"],
                pm_user_id=actor_id,
                session=session,
                workspace=projects_root,
            )
        _enable_pack_config(project_id=project_id, projects_root=projects_root)

        @asynccontextmanager
        async def _scoped_session_factory():
            async with session_factory() as scoped_session:
                yield scoped_session

        db = ScopedDB(
            AgentScope(project_id=project_id, agent_id=f"customer-live-proof:{project_id}"),
            _scoped_session_factory,
        )
        source_binding = await SourceBindingStore(db).create_binding(
            SourceBindingCreate(
                binding_id=f"customer-feishu-source-{uuid4().hex[:10]}",
                connector_id=FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
                source_type="group_message",
                external_ref={"chat_id": chat_id, "proof_feed": "customer_signal_triage_live"},
                display_name="Live Feishu customer-risk source",
                pack_ids=[PACK_ID],
                entity_hint_config={
                    "signal_extra_defaults": {
                        "subject_label": "Live Proof Customer",
                        "subject_kind": "customer",
                    }
                },
                enabled=True,
            )
        )
        target_binding = await ConnectorInstallationStore(db, registry).create_target_binding(
            ConnectorTargetBindingCreate(
                binding_id=f"customer-feishu-base-{uuid4().hex[:10]}",
                connector_id=FEISHU_BASE_RECORD_CONNECTOR_ID,
                capability_id=FEISHU_BASE_RECORD_CAPABILITY_ID,
                target_type="feishu_base_table",
                target_ref=target_ref,
                display_name="Customer Signal Feishu Base lifecycle target",
                allowed_actions=[CUSTOMER_ACTION],
                credential_ref=FEISHU_BASE_RECORD_CREDENTIAL_HANDLE,
                enabled=True,
            )
        )

        loop_capture = _CapturingLoopService(
            OperationalActionLoopService(project_id=project_id, db=db, enabled_pack_ids=[PACK_ID])
        )
        signal_id, source_event_id, message_id = await _send_and_ingest_customer_signal(
            db,
            loop_capture=loop_capture,
            project_id=project_id,
            chat_id=chat_id,
            source_binding_id=str(source_binding["id"]),
            actor_id=actor_id,
            text=(
                "OpenHive customer proof: Live Proof Customer says they may churn and not renew unless "
                "the promised renewal follow-up happens before Friday."
            ),
        )

        loop_result = loop_capture.results[signal_id]
        proposal_run = _first_proposal_run(loop_result, "customer signal proposal")
        if proposal_run.change_id is None or proposal_run.proposal_id is None:
            raise RuntimeError("Live customer source did not create a Customer Signal Triage proposal.")

        store = OperationalActionStore(db)
        await db.update_one("agent_changes", proposal_run.change_id, status="approved", approved_by=actor_id)
        await store.update_proposals_for_change(
            change_id=proposal_run.change_id,
            status="approved",
            actor_id=actor_id,
            message="Customer Signal Triage live proposal approved for Feishu Base connector execution.",
            metadata={"proof_lane": PROOF_LANE_ID},
        )
        change = await db.get_by_id("agent_changes", proposal_run.change_id)
        if change is None or not isinstance(change.get("proposal_metadata"), dict):
            raise RuntimeError("Customer Signal Triage proposal metadata was not materialized.")

        execution_result = await OperationalActionExecutionService(
            project_id=project_id,
            workspace=projects_root / project_id,
            store=store,
            connector_registry=registry,
            target_binding=target_binding,
        ).execute_approved_change(
            change_id=proposal_run.change_id,
            description=str(change.get("description") or "Customer Signal Triage live proposal."),
            metadata=change["proposal_metadata"],
            approved_by=actor_id,
        )
        execution_id = _required_int(execution_result.details.get("execution_id"), "execution id")
        execution = await db.get_by_id("operational_action_executions", execution_id)
        if execution is None or not isinstance(execution.get("external_ref"), dict):
            raise RuntimeError("Customer Signal Feishu Base execution did not persist external ref.")
        external_ref = execution["external_ref"]
        record_id = _required_str(external_ref.get("record_id"), "record id")
        EnvFeishuBaseRecordClient().update_record(
            app_token=app_token,
            table_id=table_id,
            record_id=record_id,
            fields={str(target_ref["status_field"]): str(target_ref["resolved_status"])},
        )

        outcome_store = OperationalOutcomeStore(db)
        sync_item = await OperationalOutcomeSyncService(
            project_id=project_id,
            workspace=projects_root / project_id,
            outcome_store=outcome_store,
            installation_store=ConnectorInstallationStore(db, registry),
            connector_registry=registry,
        ).sync_execution(execution_id)
        if sync_item.status != "synced" or sync_item.outcome_id is None:
            raise RuntimeError(
                f"Customer signal live outcome sync failed: status={sync_item.status} "
                f"reason={sync_item.reason} error={sync_item.error_detail}"
            )
        outcome = await db.get_by_id("operational_action_outcomes", sync_item.outcome_id)
        if outcome is None:
            raise RuntimeError("Customer signal live synced outcome row was not found.")
        proposal_audit_events = await store.list_audit_events(proposal_id=proposal_run.proposal_id, execution_id=None)
        execution_audit_events = await store.list_audit_events(execution_id=execution_id)

        artifact = {
            "proof_lane_id": PROOF_LANE_ID,
            "proof_level": "live_proven",
            "status": "succeeded",
            "generated_at": datetime.now(UTC).isoformat(),
            "project_id": project_id,
            "actor_id": actor_id,
            "source_connector_id": FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID,
            "source_binding_id": source_binding["id"],
            "target_binding_id": target_binding.binding_id,
            "signal_id": signal_id,
            "source_event_id": source_event_id,
            "message_id": message_id,
            "proposal_id": proposal_run.proposal_id,
            "change_id": proposal_run.change_id,
            "action_type": _payload_action_type(change["proposal_metadata"]),
            "execution_id": execution_id,
            "execution_status": execution.get("status"),
            "outcome_id": sync_item.outcome_id,
            "outcome_status": outcome.get("status"),
            "outcome_sync_status": outcome.get("sync_status"),
            "external_ref": _safe_external_ref(outcome.get("external_ref")),
            "connector_id": FEISHU_BASE_RECORD_CONNECTOR_ID,
            "loop_pack_runs": [asdict(item) for item in loop_result.pack_runs],
            "outcome_sync": _safe_sync_item(sync_item),
            "audit_event_types": [
                str(item.get("event_type")) for item in [*proposal_audit_events, *execution_audit_events]
            ],
            "claim_boundary": (
                "Live Customer Signal Triage proof using Feishu group messages as the authorized customer-risk "
                "source feed and Feishu Base as the external lifecycle target. This proves source connector "
                "normalization, pack-scoped proposal creation, approval, external writeback, external status "
                "update, and outcome sync. It does not claim production customer workflow resolution, automatic "
                "CSM assignment, CRM writeback, or non-Feishu provider coverage."
            ),
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(artifact, indent=2, sort_keys=True), encoding="utf-8")
        _update_proof_env(
            proof_env,
            {
                "BUSINESS_OPS_CUSTOMER_SOURCE_FIXTURE_OR_FEED": (
                    f"{FEISHU_GROUP_MESSAGE_SOURCE_CONNECTOR_ID}:{source_binding['id']}"
                ),
                "BUSINESS_OPS_CUSTOMER_TEST_PROJECT_ID": project_id,
                "BUSINESS_OPS_CUSTOMER_OUTPUT_TARGET": f"{FEISHU_BASE_RECORD_CONNECTOR_ID}:{target_binding.binding_id}",
            },
        )
    finally:
        await engine.dispose()

    print(f"Customer Signal Triage live proof saved to {output}")
    return 0


async def _send_and_ingest_customer_signal(
    db: ScopedDB,
    *,
    loop_capture: _CapturingLoopService,
    project_id: str,
    chat_id: str,
    source_binding_id: str,
    actor_id: str,
    text: str,
) -> tuple[int, int, str]:
    sent = await asyncio.to_thread(
        EnvFeishuMessageSender().send_text_message,
        chat_id=chat_id,
        text=text,
        idempotency_key=f"customer-signal-live:{uuid4().hex}",
    )
    message = InboundMessage(
        provider="feishu",
        conversation_kind=ConversationKind.GROUP,
        conversation_id=chat_id,
        message_id=sent.message_id,
        sender_id=actor_id,
        sender_display_name="OpenHive Customer Signal Live Proof",
        text=text,
    )
    signal = FeishuGroupMessageSourceConnector().normalize_inbound(
        project_id=project_id,
        message=message,
        source_binding_id=source_binding_id,
        group_display_name="Feishu Customer Signal Proof Feed",
        occurred_at=datetime.now(UTC),
        metadata={"proof_lane": PROOF_LANE_ID, "external_message_id": sent.message_id},
    )
    if signal is None:
        raise RuntimeError("Feishu source connector did not normalize the live customer signal.")
    result = await NormalizedSignalIngestionService(db, loop_service=loop_capture).ingest(signal)
    if result.status != "created" or result.signal_id is None or result.source_event_id is None:
        raise RuntimeError(f"Live customer source ingestion failed: status={result.status} reason={result.reason}")
    return result.signal_id, result.source_event_id, sent.message_id


def _enable_pack_config(*, project_id: str, projects_root: Path) -> None:
    config_path = projects_root / project_id / "config.yaml"
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    config = raw if isinstance(raw, dict) else {}
    operational_actions = config.setdefault("operational_actions", {})
    if not isinstance(operational_actions, dict):
        operational_actions = {}
        config["operational_actions"] = operational_actions
    packs = operational_actions.setdefault("packs", {})
    if not isinstance(packs, dict):
        packs = {}
        operational_actions["packs"] = packs
    packs[PACK_ID] = {"enabled": True}
    operational_actions["connector_mode"] = "target_binding"
    operational_actions["external_writeback_enabled"] = True
    operational_actions.setdefault("approval_policy", {"approval_required": True, "required_role": "pm"})
    config_path.write_text(yaml.dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _first_proposal_run(result: OperationalLoopProcessingResult, label: str):
    run = next((item for item in result.pack_runs if item.proposal_id is not None), None)
    if run is None:
        raise RuntimeError(f"Customer Signal Triage live proof did not create {label}.")
    return run


def _payload_action_type(metadata: object) -> object:
    if not isinstance(metadata, dict):
        return None
    action = metadata.get("proposed_action")
    if not isinstance(action, dict):
        return None
    return action.get("type")


def _safe_external_ref(value: object) -> dict[str, object] | None:
    if not isinstance(value, dict):
        return None
    safe: dict[str, object] = {}
    for key in ("system", "record_id"):
        item = value.get(key)
        if isinstance(item, str) and item:
            safe[key] = item
    return safe


def _safe_sync_item(value: object) -> dict[str, object]:
    data = asdict(value)
    data["external_ref"] = _safe_external_ref(data.get("external_ref"))
    return data


def _required_env(key: str) -> str:
    value = os.getenv(key, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment key {key}.")
    return value


def _env_or_default(key: str, default: str) -> str:
    return os.getenv(key, "").strip() or default


def _required_str(value: object, label: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise RuntimeError(f"{label} must be a non-empty string.")


def _required_int(value: object, label: str) -> int:
    if isinstance(value, bool):
        raise RuntimeError(f"{label} must be an integer.")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    raise RuntimeError(f"{label} must be an integer.")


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
