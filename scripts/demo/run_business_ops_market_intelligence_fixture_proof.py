#!/usr/bin/env python3
"""Run a deterministic Market Intelligence fixture closed-loop proof.

This proof uses only local fixture source and fixture publish connectors. It
proves that the market_intelligence pack can create a Work Run report proposal
and a separate connector-bound publish proposal, then sync a fixture outcome.
It does not claim a live market feed, generated report quality, or tenant
publication.
"""

from __future__ import annotations

import argparse
import asyncio
import json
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

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from hive.agent.scope import AgentScope  # noqa: E402
from hive.config import get_settings  # noqa: E402
from hive.connectors.composition import build_default_connector_registry  # noqa: E402
from hive.connectors.fixture_publish import (  # noqa: E402
    FIXTURE_PUBLISH_ALLOWED_ACTION,
    FIXTURE_PUBLISH_CAPABILITY_ID,
    FIXTURE_PUBLISH_CONNECTOR_ID,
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

PACK_ID = "market_intelligence"
PROOF_LANE_ID = "market_intelligence_fixture"
DEFAULT_OUTPUT = (
    REPO_ROOT
    / ".artifacts"
    / "business-operations-platform-live-proof"
    / "market-intelligence-fixture.json"
)


async def run_market_intelligence_fixture_proof(*, output: Path, migrate: bool) -> int:
    load_repo_env(override=False)
    settings = get_settings()
    if migrate:
        await asyncio.to_thread(run_pending_migrations, settings.database_url)
    engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    projects_root = default_projects_root()
    project_name = f"Business Ops Market Intelligence Fixture {uuid4().hex[:8]}"
    actor_id = "market-intel-fixture-proof-operator"
    registry = build_default_connector_registry()

    try:
        async with session_factory() as session:
            project_id = await create_project(
                project_name=project_name,
                keywords=["market intelligence fixture proof"],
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
            AgentScope(project_id=project_id, agent_id=f"market-intel-fixture-proof:{project_id}"),
            _scoped_session_factory,
        )
        source_binding = await SourceBindingStore(db).create_binding(
            SourceBindingCreate(
                binding_id=f"market-fixture-source-{uuid4().hex[:10]}",
                connector_id=FIXTURE_SOURCE_CONNECTOR_ID,
                source_type="market_signal",
                external_ref={"fixture_channel": "market_intelligence_fixture_proof"},
                display_name="Fixture market intelligence source",
                pack_ids=[PACK_ID],
                enabled=True,
            )
        )
        target_binding = await ConnectorInstallationStore(db, registry).create_target_binding(
            ConnectorTargetBindingCreate(
                binding_id=f"market-fixture-publish-{uuid4().hex[:10]}",
                connector_id=FIXTURE_PUBLISH_CONNECTOR_ID,
                capability_id=FIXTURE_PUBLISH_CAPABILITY_ID,
                target_type="fixture_publish_target",
                target_ref={"fixture_target": "market_intelligence_fixture_proof"},
                display_name="Fixture market intelligence publish target",
                allowed_actions=[FIXTURE_PUBLISH_ALLOWED_ACTION],
                credential_ref="credential-handle://fixture/market-intelligence-proof",
                enabled=True,
            )
        )

        competitor_signal_id, competitor_source_event_id = await _insert_fixture_signal(
            db,
            source_binding_id=str(source_binding["id"]),
            actor_id=actor_id,
            group_id="market-intelligence-fixture-feed",
            raw_text="Authorized fixture source indicates a competitor launch with cited product details.",
            signal_label="competitor_launch",
            subject_label="Configurable Competitor",
            subject_kind="competitor",
        )
        publish_signal_id, publish_source_event_id = await _insert_fixture_signal(
            db,
            source_binding_id=str(source_binding["id"]),
            actor_id=actor_id,
            group_id="market-intelligence-fixture-feed",
            raw_text="Reviewed market report artifact is ready for a publish decision with citations.",
            signal_label="reviewed_report_ready",
            subject_label="Reviewed Market Brief",
            subject_kind="report",
        )

        loop_service = OperationalActionLoopService(project_id=project_id, db=db, enabled_pack_ids=[PACK_ID])
        report_loop_result = await loop_service.process_signal(competitor_signal_id)
        publish_loop_result = await loop_service.process_signal(publish_signal_id)
        report_run = _first_proposal_run(report_loop_result, "report proposal")
        publish_run = _first_proposal_run(publish_loop_result, "publish proposal")
        if publish_run.change_id is None or publish_run.proposal_id is None:
            raise RuntimeError("Market intelligence publish signal did not create a proposal.")
        if report_run.change_id is None or report_run.proposal_id is None:
            raise RuntimeError("Market intelligence competitor signal did not create a Work Run proposal.")

        store = OperationalActionStore(db)
        await db.update_one("agent_changes", publish_run.change_id, status="approved", approved_by=actor_id)
        await store.update_proposals_for_change(
            change_id=publish_run.change_id,
            status="approved",
            actor_id=actor_id,
            message="Market intelligence fixture publish proposal approved for connector-bound execution.",
            metadata={"proof_lane": PROOF_LANE_ID},
        )
        publish_change = await db.get_by_id("agent_changes", publish_run.change_id)
        if publish_change is None or not isinstance(publish_change.get("proposal_metadata"), dict):
            raise RuntimeError("Market intelligence publish proposal metadata was not materialized.")
        report_change = await db.get_by_id("agent_changes", report_run.change_id)
        if report_change is None or not isinstance(report_change.get("proposal_metadata"), dict):
            raise RuntimeError("Market intelligence report proposal metadata was not materialized.")

        execution_result = await OperationalActionExecutionService(
            project_id=project_id,
            workspace=projects_root / project_id,
            store=store,
            connector_registry=registry,
            target_binding=target_binding,
        ).execute_approved_change(
            change_id=publish_run.change_id,
            description=str(publish_change.get("description") or "Market intelligence publish proposal."),
            metadata=publish_change["proposal_metadata"],
            approved_by=actor_id,
        )
        execution_id = _required_int(execution_result.details.get("execution_id"), "execution id")

        outcome_sync_result = await OperationalOutcomeSyncService(
            project_id=project_id,
            workspace=projects_root / project_id,
            outcome_store=OperationalOutcomeStore(db),
            installation_store=ConnectorInstallationStore(db, registry),
            connector_registry=registry,
        ).sync_eligible_executions(limit=10)
        outcome_item = next((item for item in outcome_sync_result.items if item.execution_id == execution_id), None)
        if outcome_item is None or outcome_item.outcome_id is None:
            raise RuntimeError("Market intelligence fixture execution did not produce a synced outcome.")
        outcome = await db.get_by_id("operational_action_outcomes", outcome_item.outcome_id)
        if outcome is None:
            raise RuntimeError("Market intelligence synced outcome row was not found.")
        audit_events = await store.list_audit_events(proposal_id=publish_run.proposal_id, execution_id=None)
        execution_audit_events = await store.list_audit_events(execution_id=execution_id)
        report_metadata = report_change["proposal_metadata"]

        artifact = {
            "proof_lane_id": PROOF_LANE_ID,
            "proof_level": "live_proven",
            "status": "succeeded",
            "generated_at": datetime.now(UTC).isoformat(),
            "project_id": project_id,
            "actor_id": actor_id,
            "source_binding_id": source_binding["id"],
            "target_binding_id": target_binding.binding_id,
            "report_signal_id": competitor_signal_id,
            "report_source_event_id": competitor_source_event_id,
            "publish_signal_id": publish_signal_id,
            "publish_source_event_id": publish_source_event_id,
            "report_proposal_id": report_run.proposal_id,
            "report_change_id": report_run.change_id,
            "report_run_kind": _payload_value(report_metadata, "run_kind"),
            "publish_proposal_id": publish_run.proposal_id,
            "publish_change_id": publish_run.change_id,
            "execution_id": execution_id,
            "outcome_id": outcome_item.outcome_id,
            "outcome_status": outcome.get("status"),
            "outcome_sync_status": outcome.get("sync_status"),
            "external_ref": outcome.get("external_ref"),
            "connector_id": FIXTURE_PUBLISH_CONNECTOR_ID,
            "report_loop_pack_runs": [asdict(item) for item in report_loop_result.pack_runs],
            "publish_loop_pack_runs": [asdict(item) for item in publish_loop_result.pack_runs],
            "outcome_sync": asdict(outcome_sync_result),
            "audit_event_types": [str(item.get("event_type")) for item in [*audit_events, *execution_audit_events]],
            "claim_boundary": (
                "Market Intelligence fixture proof only; uses local fixture source and fixture publish connectors. "
                "Does not claim authorized live market feed ingestion, generated report artifact quality, "
                "sandbox/tenant publication, or business-resolution outcome."
            ),
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(artifact, indent=2, sort_keys=True), encoding="utf-8")
    finally:
        await engine.dispose()

    print(f"Market intelligence fixture proof saved to {output}")
    return 0


async def _insert_fixture_signal(
    db: ScopedDB,
    *,
    source_binding_id: str,
    actor_id: str,
    group_id: str,
    raw_text: str,
    signal_label: str,
    subject_label: str,
    subject_kind: str,
) -> tuple[int, int]:
    source_event_ref = f"market-fixture-event-{uuid4().hex[:12]}"
    signal_row = await db.insert(
        "signal_queue",
        group_id=group_id,
        agent_id=None,
        sender_id=actor_id,
        sender_name="Market Intelligence Fixture Source",
        raw_content=raw_text,
        signal_type="market_signal",
        severity=None,
        extra={
            "schema_version": "normalized_signal.v1",
            "source_connector_id": FIXTURE_SOURCE_CONNECTOR_ID,
            "source_binding_id": source_binding_id,
            "provider": "fixture",
            "source_event_id": source_event_ref,
            "normalized_text": raw_text.casefold(),
            "source_type": "market_signal",
            "signal_label": signal_label,
            "subject_label": subject_label,
            "subject_kind": subject_kind,
            "pack_ids": [PACK_ID],
            "metadata": {"proof_lane": PROOF_LANE_ID},
        },
        processed=False,
    )
    signal_id = _required_int(signal_row.get("id"), "signal id")
    source_event_row = await db.insert(
        "normalized_source_events",
        source_binding_id=source_binding_id,
        connector_id=FIXTURE_SOURCE_CONNECTOR_ID,
        provider="fixture",
        source_event_id=source_event_ref,
        source_thread_id=group_id,
        source_url=None,
        source_type="market_signal",
        occurred_at=datetime.now(UTC).replace(tzinfo=None),
        actor={"actor_id": actor_id, "display_name": "Market Intelligence Fixture Source", "actor_type": "feed"},
        conversation={
            "conversation_id": group_id,
            "display_name": "Fixture Market Intelligence Feed",
            "conversation_type": "fixture",
            "provider": "fixture",
        },
        raw_text=raw_text,
        normalized_text=raw_text.casefold(),
        language="en",
        entity_hints=[],
        labels=[signal_label],
        extra={"proof_lane": PROOF_LANE_ID},
        signal_id=signal_id,
    )
    return signal_id, _required_int(source_event_row.get("id"), "source event id")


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


def _first_proposal_run(result, label: str):
    run = next((item for item in result.pack_runs if item.proposal_id is not None), None)
    if run is None:
        raise RuntimeError(f"Market intelligence fixture did not create {label}.")
    return run


def _payload_value(metadata: object, key: str) -> object:
    if not isinstance(metadata, dict):
        return None
    action = metadata.get("proposed_action")
    if not isinstance(action, dict):
        return None
    payload = action.get("payload")
    if not isinstance(payload, dict):
        return None
    return payload.get(key)


def _required_int(value: object, label: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    raise ValueError(f"{label} must be an integer")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Path for sanitized proof JSON.")
    parser.add_argument("--no-migrate", action="store_true", help="Skip pending DB migrations before running proof")
    args = parser.parse_args()
    return asyncio.run(run_market_intelligence_fixture_proof(output=args.output, migrate=not args.no_migrate))


if __name__ == "__main__":
    raise SystemExit(main())
