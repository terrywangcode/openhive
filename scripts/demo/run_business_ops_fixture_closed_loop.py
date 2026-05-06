#!/usr/bin/env python3
"""Run a deterministic fixture external Business Operations closed-loop proof.

Usage:
  cd server
  .venv/bin/python ../scripts/demo/run_business_ops_fixture_closed_loop.py \
    --output ../.artifacts/business-operations-platform-live-proof/fixture-closed-loop.json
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

PACK_ID = "intelligence_briefing"
PROOF_LANE_ID = "fixture_external_closed_loop"


async def run_fixture_closed_loop_proof(*, output: Path, migrate: bool) -> int:
    load_repo_env(override=False)
    settings = get_settings()
    if migrate:
        await asyncio.to_thread(run_pending_migrations, settings.database_url)
    engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    projects_root = default_projects_root()
    project_name = f"Business Ops Fixture Closed Loop {uuid4().hex[:8]}"
    actor_id = "fixture-proof-operator"
    registry = build_default_connector_registry()

    try:
        async with session_factory() as session:
            project_id = await create_project(
                project_name=project_name,
                keywords=["fixture closed loop"],
                pm_user_id=actor_id,
                session=session,
                workspace=projects_root,
            )
        _enable_fixture_closed_loop_config(project_id=project_id, projects_root=projects_root)

        @asynccontextmanager
        async def _scoped_session_factory():
            async with session_factory() as scoped_session:
                yield scoped_session

        db = ScopedDB(
            AgentScope(project_id=project_id, agent_id=f"fixture-closed-loop-proof:{project_id}"),
            _scoped_session_factory,
        )
        source_binding = await SourceBindingStore(db).create_binding(
            SourceBindingCreate(
                binding_id=f"fixture-source-{uuid4().hex[:10]}",
                connector_id=FIXTURE_SOURCE_CONNECTOR_ID,
                source_type="fixture_review",
                external_ref={"fixture_channel": "closed_loop_proof"},
                display_name="Fixture closed-loop source",
                pack_ids=[PACK_ID],
                enabled=True,
            )
        )
        target_binding = await ConnectorInstallationStore(db, registry).create_target_binding(
            ConnectorTargetBindingCreate(
                binding_id=f"fixture-publish-{uuid4().hex[:10]}",
                connector_id=FIXTURE_PUBLISH_CONNECTOR_ID,
                capability_id=FIXTURE_PUBLISH_CAPABILITY_ID,
                target_type="fixture_publish_target",
                target_ref={"fixture_target": "closed_loop_proof"},
                display_name="Fixture closed-loop publish target",
                allowed_actions=[FIXTURE_PUBLISH_ALLOWED_ACTION],
                credential_ref="credential-handle://fixture/business-ops-proof",
                enabled=True,
            )
        )

        source_event_ref = f"fixture-source-event-{uuid4().hex[:12]}"
        raw_text = "Reviewed briefing is ready for governed publication through a fixture connector."
        signal_row = await db.insert(
            "signal_queue",
            group_id="fixture-closed-loop",
            agent_id=None,
            sender_id=actor_id,
            sender_name="Fixture Proof Operator",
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
                "subject_label": "Fixture Briefing",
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
            source_thread_id="fixture-closed-loop",
            source_url=None,
            source_type="fixture_review",
            occurred_at=datetime.now(UTC).replace(tzinfo=None),
            actor={"actor_id": actor_id, "display_name": "Fixture Proof Operator", "actor_type": "operator"},
            conversation={
                "conversation_id": "fixture-closed-loop",
                "display_name": "Fixture Closed Loop",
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
            raise RuntimeError("Fixture source signal did not create a governed proposal.")

        store = OperationalActionStore(db)
        await db.update_one(
            "agent_changes",
            proposal_run.change_id,
            status="approved",
            approved_by=actor_id,
        )
        await store.update_proposals_for_change(
            change_id=proposal_run.change_id,
            status="approved",
            actor_id=actor_id,
            message="Fixture proof proposal approved for connector-bound execution.",
            metadata={"proof_lane": PROOF_LANE_ID},
        )
        change_row = await db.get_by_id("agent_changes", proposal_run.change_id)
        if change_row is None or not isinstance(change_row.get("proposal_metadata"), dict):
            raise RuntimeError("Fixture proposal metadata was not materialized.")

        execution_result = await OperationalActionExecutionService(
            project_id=project_id,
            workspace=projects_root / project_id,
            store=store,
            connector_registry=registry,
            target_binding=target_binding,
        ).execute_approved_change(
            change_id=proposal_run.change_id,
            description=str(change_row.get("description") or "Fixture closed-loop proposal."),
            metadata=change_row["proposal_metadata"],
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
            raise RuntimeError("Fixture execution did not produce a synced outcome.")
        outcome = await db.get_by_id("operational_action_outcomes", outcome_item.outcome_id)
        if outcome is None:
            raise RuntimeError("Fixture synced outcome row was not found.")
        audit_events = await store.list_audit_events(proposal_id=proposal_run.proposal_id, execution_id=None)
        execution_audit_events = await store.list_audit_events(execution_id=execution_id)

        artifact = {
            "proof_lane_id": PROOF_LANE_ID,
            "proof_level": "live_proven",
            "status": "succeeded",
            "generated_at": datetime.now(UTC).isoformat(),
            "project_id": project_id,
            "source_binding_id": source_binding["id"],
            "target_binding_id": target_binding.binding_id,
            "signal_id": signal_id,
            "source_event_id": _required_int(source_event_row.get("id"), "source event id"),
            "proposal_id": proposal_run.proposal_id,
            "change_id": proposal_run.change_id,
            "execution_id": execution_id,
            "outcome_id": outcome_item.outcome_id,
            "outcome_status": outcome.get("status"),
            "outcome_sync_status": outcome.get("sync_status"),
            "external_ref": outcome.get("external_ref"),
            "connector_id": FIXTURE_PUBLISH_CONNECTOR_ID,
            "loop_pack_runs": [asdict(item) for item in loop_result.pack_runs],
            "outcome_sync": asdict(outcome_sync_result),
            "audit_event_types": [str(item.get("event_type")) for item in [*audit_events, *execution_audit_events]],
            "claim_boundary": (
                "Fixture connector proof only; does not claim sandbox or tenant external writeback."
            ),
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(artifact, indent=2, sort_keys=True), encoding="utf-8")
    finally:
        await engine.dispose()

    print(f"Fixture closed-loop proof saved to {output}")
    return 0


def _enable_fixture_closed_loop_config(*, project_id: str, projects_root: Path) -> None:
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
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / ".artifacts" / "business-operations-platform-live-proof" / "fixture-closed-loop.json",
        help="Path for the sanitized JSON proof artifact.",
    )
    parser.add_argument("--no-migrate", action="store_true", help="Skip pending DB migrations before running proof")
    args = parser.parse_args()
    return asyncio.run(run_fixture_closed_loop_proof(output=args.output, migrate=not args.no_migrate))


if __name__ == "__main__":
    raise SystemExit(main())
