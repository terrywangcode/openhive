#!/usr/bin/env python3
"""Run a live Feishu message outcome-sync proof for Business Operations.

The proof reads the sanitized Feishu writeback artifact, queries Feishu for the
sent message by message id, records an operational outcome through the scoped
outcome sync service, and saves only non-secret identifiers and proof metadata.
Use --fresh-writeback to create a new approved Feishu message before syncing.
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

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_ROOT = REPO_ROOT / "server"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(1, str(SERVER_ROOT))

from scripts.demo import run_business_ops_feishu_writeback_proof as writeback_proof  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from hive.agent.scope import AgentScope  # noqa: E402
from hive.config import get_settings  # noqa: E402
from hive.connectors.composition import build_default_connector_registry  # noqa: E402
from hive.connectors.feishu_message import FEISHU_MESSAGE_CONNECTOR_ID  # noqa: E402
from hive.connectors.installations import ConnectorInstallationStore  # noqa: E402
from hive.db.migration_runner import run_pending_migrations  # noqa: E402
from hive.db.scoped import ScopedDB  # noqa: E402
from hive.governance.operational_outcomes import OperationalOutcomeStore, OperationalOutcomeSyncService  # noqa: E402
from hive.governance.operational_store import OperationalActionStore  # noqa: E402
from hive.runtime_workspace import default_projects_root, load_repo_env  # noqa: E402

PROOF_LANE_ID = "outcome_sync"
DEFAULT_OUTPUT = REPO_ROOT / ".artifacts" / "business-operations-platform-live-proof" / "feishu-outcome-sync.json"


async def run_feishu_outcome_sync_proof(
    *,
    output: Path,
    writeback_artifact: Path,
    proof_env: Path,
    migrate: bool,
    fresh_writeback: bool,
) -> int:
    load_repo_env(override=False)
    if fresh_writeback or not writeback_artifact.exists():
        await writeback_proof.run_feishu_writeback_proof(
            output=writeback_artifact,
            proof_env=proof_env,
            migrate=migrate,
        )
        migrate = False
    payload = _read_writeback_artifact(writeback_artifact)
    project_id = _required_str(payload.get("project_id"), "project id")
    execution_id = _required_int(payload.get("execution_id"), "execution id")
    target_binding_id = _required_str(payload.get("target_binding_id"), "target binding id")
    external_ref = _required_dict(payload.get("external_ref"), "external ref")
    message_id = _required_str(external_ref.get("message_id"), "message id")

    settings = get_settings()
    if migrate:
        await asyncio.to_thread(run_pending_migrations, settings.database_url)
    engine = create_async_engine(settings.database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    projects_root = default_projects_root()
    registry = build_default_connector_registry()

    try:
        @asynccontextmanager
        async def _scoped_session_factory():
            async with session_factory() as scoped_session:
                yield scoped_session

        db = ScopedDB(
            AgentScope(project_id=project_id, agent_id=f"feishu-outcome-sync-proof:{project_id}"),
            _scoped_session_factory,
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
                f"Feishu outcome sync did not complete: status={sync_item.status} "
                f"reason={sync_item.reason} error={sync_item.error_detail}"
            )
        outcome = await db.get_by_id("operational_action_outcomes", sync_item.outcome_id)
        if outcome is None:
            raise RuntimeError("Feishu synced outcome row was not found.")
        store = OperationalActionStore(db)
        execution_audit_events = await store.list_audit_events(execution_id=execution_id)
        artifact = {
            "proof_lane_id": PROOF_LANE_ID,
            "proof_level": "live_proven",
            "status": "succeeded",
            "generated_at": datetime.now(UTC).isoformat(),
            "project_id": project_id,
            "target_binding_id": target_binding_id,
            "execution_id": execution_id,
            "outcome_id": sync_item.outcome_id,
            "outcome_status": outcome.get("status"),
            "outcome_sync_status": outcome.get("sync_status"),
            "connector_id": FEISHU_MESSAGE_CONNECTOR_ID,
            "external_ref": outcome.get("external_ref"),
            "message_id": message_id,
            "outcome_sync": asdict(sync_item),
            "audit_event_types": [str(item.get("event_type")) for item in execution_audit_events],
            "claim_boundary": (
                "Live Feishu message existence sync proof only; Feishu chat messages do not provide a "
                "business resolution state, so this does not claim delivery receipt, read receipt, CRM/ticket "
                "resolution, or tenant closed-loop resolution."
            ),
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(artifact, indent=2, sort_keys=True), encoding="utf-8")
        writeback_proof._update_proof_env(
            proof_env,
            {
                "BUSINESS_OPS_OUTCOME_CONNECTOR_ID": FEISHU_MESSAGE_CONNECTOR_ID,
                "BUSINESS_OPS_OUTCOME_EXTERNAL_REF": message_id,
                "BUSINESS_OPS_OUTCOME_TEST_PROJECT_ID": project_id,
                "BUSINESS_OPS_OUTCOME_TARGET_BINDING_ID": target_binding_id,
            },
        )
    finally:
        await engine.dispose()

    print(f"Feishu outcome sync proof saved to {output}")
    return 0


def _read_writeback_artifact(path: Path) -> dict[str, object]:
    if not path.exists():
        raise RuntimeError(f"Missing Feishu writeback artifact at {path}.")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError("Feishu writeback artifact must be a JSON object.")
    if payload.get("proof_lane_id") != "external_writeback" or payload.get("status") != "succeeded":
        raise RuntimeError("Feishu writeback artifact is not a succeeded external_writeback proof.")
    if payload.get("connector_id") != FEISHU_MESSAGE_CONNECTOR_ID:
        raise RuntimeError("Feishu writeback artifact is not for the Feishu message connector.")
    return payload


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


def _required_dict(value: object, label: str) -> dict[str, object]:
    if isinstance(value, dict):
        return value
    raise RuntimeError(f"{label} must be an object.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Path for sanitized outcome proof JSON.")
    parser.add_argument(
        "--writeback-artifact",
        type=Path,
        default=writeback_proof.DEFAULT_OUTPUT,
        help="Sanitized Feishu writeback artifact to sync from.",
    )
    parser.add_argument(
        "--proof-env",
        type=Path,
        default=writeback_proof.DEFAULT_PROOF_ENV,
        help="Non-secret proof env file to update with generated outcome ids.",
    )
    parser.add_argument("--fresh-writeback", action="store_true", help="Create a new Feishu writeback before syncing.")
    parser.add_argument("--no-migrate", action="store_true", help="Skip pending DB migrations before running proof.")
    args = parser.parse_args()
    return asyncio.run(
        run_feishu_outcome_sync_proof(
            output=args.output,
            writeback_artifact=args.writeback_artifact,
            proof_env=args.proof_env,
            migrate=not args.no_migrate,
            fresh_writeback=args.fresh_writeback,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
