#!/usr/bin/env python3
"""Run a live Feishu Base record closed-loop proof for Business Operations.

The proof creates a temporary project, turns a fixture source signal into a
pack-scoped governed proposal, approves it, executes through a scoped Feishu
Base target binding, simulates external resolution by updating the Base record
status, syncs the outcome, and saves only sanitized identifiers.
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

from scripts.demo.business_ops_feishu_base_live_harness import (  # noqa: E402
    safe_external_ref_for_artifact,
    safe_sync_item_for_artifact,
)
from scripts.demo.run_business_ops_feishu_writeback_proof import _update_proof_env  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from hive.agent.scope import AgentScope  # noqa: E402
from hive.config import get_settings  # noqa: E402
from hive.connectors.composition import build_default_connector_registry  # noqa: E402
from hive.connectors.feishu_base import (  # noqa: E402
    FEISHU_BASE_RECORD_ALLOWED_ACTION,
    FEISHU_BASE_RECORD_CAPABILITY_ID,
    FEISHU_BASE_RECORD_CONNECTOR_ID,
    FEISHU_BASE_RECORD_CREDENTIAL_HANDLE,
    FEISHU_BASE_RECORD_PUBLISH_ACTION,
    EnvFeishuBaseRecordClient,
)
from hive.connectors.installations import ConnectorInstallationStore, ConnectorTargetBindingCreate  # noqa: E402
from hive.connectors.source import FIXTURE_SOURCE_CONNECTOR_ID, SourceBindingCreate, SourceBindingStore  # noqa: E402
from hive.db.migration_runner import run_pending_migrations  # noqa: E402
from hive.db.scoped import ScopedDB  # noqa: E402
from hive.gateway.project_service import create_project  # noqa: E402
from hive.governance.operational_execution import OperationalActionExecutionService  # noqa: E402
from hive.governance.operational_loop import OperationalActionLoopService  # noqa: E402
from hive.governance.operational_outcomes import OperationalOutcomeStore, OperationalOutcomeSyncService  # noqa: E402
from hive.governance.operational_store import OperationalActionStore  # noqa: E402
from hive.runtime_workspace import default_projects_root, load_repo_env  # noqa: E402

PACK_ID = "intelligence_briefing"
PROOF_LANE_ID = "feishu_base_closed_loop"
CLOSED_LOOP_LANES = ("sandbox_external_closed_loop", "tenant_live_proven")
DEFAULT_OUTPUT = REPO_ROOT / ".artifacts" / "business-operations-platform-live-proof" / "feishu-base-closed-loop.json"
DEFAULT_PROOF_ENV = REPO_ROOT / ".artifacts" / "business-operations-platform-live-proof" / "business-ops-proof.env"


async def run_feishu_base_closed_loop_proof(*, output: Path, proof_env: Path, migrate: bool) -> int:
    load_repo_env(override=False)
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
    project_name = f"Business Ops Feishu Base Closed Loop {uuid4().hex[:8]}"
    actor_id = "feishu-base-closed-loop-proof-operator"
    registry = build_default_connector_registry()

    try:
        async with session_factory() as session:
            project_id = await create_project(
                project_name=project_name,
                keywords=["feishu base closed loop proof"],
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
            AgentScope(project_id=project_id, agent_id=f"feishu-base-proof:{project_id}"),
            _scoped_session_factory,
        )
        source_binding = await SourceBindingStore(db).create_binding(
            SourceBindingCreate(
                binding_id=f"fixture-source-{uuid4().hex[:10]}",
                connector_id=FIXTURE_SOURCE_CONNECTOR_ID,
                source_type="fixture_review",
                external_ref={"fixture_channel": "feishu_base_closed_loop_proof"},
                display_name="Fixture source for Feishu Base closed-loop proof",
                pack_ids=[PACK_ID],
                enabled=True,
            )
        )
        target_binding = await ConnectorInstallationStore(db, registry).create_target_binding(
            ConnectorTargetBindingCreate(
                binding_id=f"feishu-base-{uuid4().hex[:10]}",
                connector_id=FEISHU_BASE_RECORD_CONNECTOR_ID,
                capability_id=FEISHU_BASE_RECORD_CAPABILITY_ID,
                target_type="feishu_base_table",
                target_ref=target_ref,
                display_name="Feishu Base lifecycle proof table",
                allowed_actions=[FEISHU_BASE_RECORD_ALLOWED_ACTION, FEISHU_BASE_RECORD_PUBLISH_ACTION],
                credential_ref=FEISHU_BASE_RECORD_CREDENTIAL_HANDLE,
                enabled=True,
            )
        )

        source_event_ref = f"feishu-base-source-event-{uuid4().hex[:12]}"
        raw_text = "Reviewed briefing is ready for Feishu Base lifecycle record proof."
        signal_row = await db.insert(
            "signal_queue",
            group_id="fixture-feishu-base-proof",
            agent_id=None,
            sender_id=actor_id,
            sender_name="Feishu Base Proof Operator",
            raw_content=raw_text,
            signal_type="fixture_review",
            severity=None,
            extra={
                "schema_version": "normalized_signal.v1",
                "source_connector_id": FIXTURE_SOURCE_CONNECTOR_ID,
                "source_binding_id": source_binding["id"],
                "provider": "fixture",
                "source_event_id": source_event_ref,
                "normalized_text": raw_text.casefold(),
                "source_type": "fixture_review",
                "signal_label": "reviewed_briefing_ready",
                "subject_label": "Feishu Base Lifecycle Proof Briefing",
                "subject_kind": "briefing",
                "pack_ids": [PACK_ID],
                "metadata": {"proof_lane": PROOF_LANE_ID},
            },
            processed=False,
        )
        signal_id = _required_int(signal_row.get("id"), "signal id")
        source_event_row = await db.insert(
            "normalized_source_events",
            source_binding_id=source_binding["id"],
            connector_id=FIXTURE_SOURCE_CONNECTOR_ID,
            provider="fixture",
            source_event_id=source_event_ref,
            source_thread_id="fixture-feishu-base-proof",
            source_url=None,
            source_type="fixture_review",
            occurred_at=datetime.now(UTC).replace(tzinfo=None),
            actor={"actor_id": actor_id, "display_name": "Feishu Base Proof Operator", "actor_type": "operator"},
            conversation={
                "conversation_id": "fixture-feishu-base-proof",
                "display_name": "Fixture Feishu Base Proof",
                "conversation_type": "fixture",
                "provider": "fixture",
            },
            raw_text=raw_text,
            normalized_text=raw_text.casefold(),
            language="en",
            entity_hints=[],
            labels=["reviewed_briefing_ready"],
            extra={"proof_lane": PROOF_LANE_ID},
            signal_id=signal_id,
        )

        loop_result = await OperationalActionLoopService(
            project_id=project_id,
            db=db,
            enabled_pack_ids=[PACK_ID],
        ).process_signal(signal_id)
        proposal_run = next((item for item in loop_result.pack_runs if item.proposal_id is not None), None)
        if proposal_run is None or proposal_run.change_id is None or proposal_run.proposal_id is None:
            raise RuntimeError("Fixture source signal did not create a governed Feishu Base proposal.")

        store = OperationalActionStore(db)
        await db.update_one("agent_changes", proposal_run.change_id, status="approved", approved_by=actor_id)
        await store.update_proposals_for_change(
            change_id=proposal_run.change_id,
            status="approved",
            actor_id=actor_id,
            message="Feishu Base closed-loop proof proposal approved for connector-bound execution.",
            metadata={"proof_lane": PROOF_LANE_ID},
        )
        change_row = await db.get_by_id("agent_changes", proposal_run.change_id)
        if change_row is None or not isinstance(change_row.get("proposal_metadata"), dict):
            raise RuntimeError("Feishu Base proposal metadata was not materialized.")

        execution_result = await OperationalActionExecutionService(
            project_id=project_id,
            workspace=projects_root / project_id,
            store=store,
            connector_registry=registry,
            target_binding=target_binding,
        ).execute_approved_change(
            change_id=proposal_run.change_id,
            description=str(change_row.get("description") or "Feishu Base closed-loop proof proposal."),
            metadata=change_row["proposal_metadata"],
            approved_by=actor_id,
        )
        execution_id = _required_int(execution_result.details.get("execution_id"), "execution id")
        execution = await db.get_by_id("operational_action_executions", execution_id)
        if execution is None or not isinstance(execution.get("external_ref"), dict):
            raise RuntimeError("Feishu Base execution row or external ref was not found.")
        external_ref = execution["external_ref"]
        record_id = _required_str(external_ref.get("record_id"), "record id")

        EnvFeishuBaseRecordClient().update_record(
            app_token=app_token,
            table_id=table_id,
            record_id=record_id,
            fields={target_ref["status_field"]: target_ref["resolved_status"]},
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
                f"Feishu Base outcome sync did not complete: status={sync_item.status} "
                f"reason={sync_item.reason} error={sync_item.error_detail}"
            )
        outcome = await db.get_by_id("operational_action_outcomes", sync_item.outcome_id)
        if outcome is None:
            raise RuntimeError("Feishu Base synced outcome row was not found.")
        proposal_audit_events = await store.list_audit_events(proposal_id=proposal_run.proposal_id, execution_id=None)
        execution_audit_events = await store.list_audit_events(execution_id=execution_id)

        artifact = {
            "proof_lane_id": PROOF_LANE_ID,
            "closed_loop_lanes": list(CLOSED_LOOP_LANES),
            "proof_level": "live_proven",
            "status": "succeeded",
            "generated_at": datetime.now(UTC).isoformat(),
            "project_id": project_id,
            "actor_id": actor_id,
            "source_binding_id": source_binding["id"],
            "target_binding_id": target_binding.binding_id,
            "signal_id": signal_id,
            "source_event_id": _required_int(source_event_row.get("id"), "source event id"),
            "proposal_id": proposal_run.proposal_id,
            "change_id": proposal_run.change_id,
            "execution_id": execution_id,
            "execution_status": execution.get("status"),
            "outcome_id": sync_item.outcome_id,
            "outcome_status": outcome.get("status"),
            "outcome_sync_status": outcome.get("sync_status"),
            "external_ref": safe_external_ref_for_artifact(outcome.get("external_ref")),
            "connector_id": FEISHU_BASE_RECORD_CONNECTOR_ID,
            "loop_pack_runs": [asdict(item) for item in loop_result.pack_runs],
            "outcome_sync": safe_sync_item_for_artifact(sync_item),
            "audit_event_types": [
                str(item.get("event_type")) for item in [*proposal_audit_events, *execution_audit_events]
            ],
            "claim_boundary": (
                "Live Feishu Base record lifecycle proof in an operator-authorized test tenant/table. "
                "This proves source signal -> governed proposal -> approval -> connector-bound external record "
                "writeback -> external status update -> outcome sync. It does not claim CRM/ticketing semantics "
                "or production customer workflow resolution."
            ),
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(artifact, indent=2, sort_keys=True), encoding="utf-8")
        _update_proof_env(
            proof_env,
            {
                "BUSINESS_OPS_SANDBOX_CONNECTOR_ID": FEISHU_BASE_RECORD_CONNECTOR_ID,
                "BUSINESS_OPS_SANDBOX_TARGET_BINDING_ID": target_binding.binding_id,
                "BUSINESS_OPS_SANDBOX_TEST_PROJECT_ID": project_id,
                "BUSINESS_OPS_SANDBOX_TEST_ACTOR_ID": actor_id,
                "BUSINESS_OPS_TENANT_CONNECTOR_ID": FEISHU_BASE_RECORD_CONNECTOR_ID,
                "BUSINESS_OPS_TENANT_TARGET_BINDING_ID": target_binding.binding_id,
                "BUSINESS_OPS_TENANT_TEST_PROJECT_ID": project_id,
                "BUSINESS_OPS_TENANT_TEST_ACTOR_ID": actor_id,
            },
        )
    finally:
        await engine.dispose()

    print(f"Feishu Base closed-loop proof saved to {output}")
    return 0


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
        help="Non-secret proof env file to update with generated closed-loop ids.",
    )
    parser.add_argument("--no-migrate", action="store_true", help="Skip pending DB migrations before running proof.")
    args = parser.parse_args()
    return asyncio.run(
        run_feishu_base_closed_loop_proof(output=args.output, proof_env=args.proof_env, migrate=not args.no_migrate)
    )


if __name__ == "__main__":
    raise SystemExit(main())
