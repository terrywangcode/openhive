#!/usr/bin/env python3
"""Report Business Operations live-proof readiness without exposing secrets."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

ProofStatus = Literal["ready", "blocked_by_environment"]

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ProofLane:
    lane_id: str
    title: str
    live_goal: str
    required_env: tuple[str, ...]
    blocker_label: str


@dataclass(frozen=True)
class ProofLaneReadiness:
    lane_id: str
    title: str
    status: ProofStatus
    configured_env: tuple[str, ...]
    missing_env: tuple[str, ...]
    blocker: str | None


PROOF_LANES: tuple[ProofLane, ...] = (
    ProofLane(
        lane_id="source_only_live",
        title="Source-Only Live Proof",
        live_goal="real source connector creates a normalized signal without claiming closed-loop execution",
        required_env=(
            "FEISHU_APP_ID",
            "FEISHU_APP_SECRET",
            "FEISHU_VERIFICATION_TOKEN",
            "FEISHU_ENCRYPT_KEY",
            "BUSINESS_OPS_FEISHU_TEST_PROJECT_ID",
            "BUSINESS_OPS_FEISHU_TEST_GROUP_ID",
        ),
        blocker_label="no live source connector test app/group binding",
    ),
    ProofLane(
        lane_id="proposal_loop_local",
        title="Proposal Loop Local Proof",
        live_goal="fixture/local source signal creates a pack-scoped governed proposal automatically",
        required_env=(),
        blocker_label="deterministic local fixture proof is runnable without external environment",
    ),
    ProofLane(
        lane_id="local_closed_loop",
        title="Local Closed Loop Proof",
        live_goal="approved action writes a local record, audit event, and dashboard-visible execution state",
        required_env=(),
        blocker_label="deterministic local closed-loop proof is runnable without external environment",
    ),
    ProofLane(
        lane_id="fixture_external_closed_loop",
        title="Fixture External Closed Loop Proof",
        live_goal="approved action writes through a fixture external connector and syncs an outcome",
        required_env=(),
        blocker_label="deterministic fixture external proof is runnable without external environment",
    ),
    ProofLane(
        lane_id="sandbox_external_closed_loop",
        title="Sandbox External Closed Loop Proof",
        live_goal="approved action writes to a sandbox external target and syncs status back",
        required_env=(
            "BUSINESS_OPS_SANDBOX_CONNECTOR_ID",
            "BUSINESS_OPS_SANDBOX_TARGET_BINDING_ID",
            "BUSINESS_OPS_SANDBOX_TEST_PROJECT_ID",
            "BUSINESS_OPS_SANDBOX_TEST_ACTOR_ID",
        ),
        blocker_label="no sandbox external connector target binding",
    ),
    ProofLane(
        lane_id="tenant_live_proven",
        title="Tenant Live Closed Loop Proof",
        live_goal="approved action writes to a tenant-authorized target and syncs tenant outcome evidence",
        required_env=(
            "BUSINESS_OPS_TENANT_CONNECTOR_ID",
            "BUSINESS_OPS_TENANT_TARGET_BINDING_ID",
            "BUSINESS_OPS_TENANT_TEST_PROJECT_ID",
            "BUSINESS_OPS_TENANT_TEST_ACTOR_ID",
        ),
        blocker_label="no tenant-authorized live connector target binding",
    ),
    ProofLane(
        lane_id="feishu_source_ingestion",
        title="Feishu Source Ingestion Live Proof",
        live_goal="real Feishu group message creates a normalized signal and governed action evidence",
        required_env=(
            "FEISHU_APP_ID",
            "FEISHU_APP_SECRET",
            "FEISHU_VERIFICATION_TOKEN",
            "FEISHU_ENCRYPT_KEY",
            "BUSINESS_OPS_FEISHU_TEST_PROJECT_ID",
            "BUSINESS_OPS_FEISHU_TEST_GROUP_ID",
        ),
        blocker_label="no Feishu test app/group binding",
    ),
    ProofLane(
        lane_id="external_writeback",
        title="Approved External Writeback Live Proof",
        live_goal="approved action creates or updates a sandbox/live external record with audit evidence",
        required_env=(
            "BUSINESS_OPS_WRITEBACK_CONNECTOR_ID",
            "BUSINESS_OPS_WRITEBACK_TARGET_BINDING_ID",
            "BUSINESS_OPS_WRITEBACK_TEST_PROJECT_ID",
            "BUSINESS_OPS_WRITEBACK_TEST_ACTOR_ID",
        ),
        blocker_label="no approved sandbox/live external target binding",
    ),
    ProofLane(
        lane_id="outcome_sync",
        title="Outcome Sync Live Proof",
        live_goal="external status change syncs to an operational outcome and audit timeline",
        required_env=(
            "BUSINESS_OPS_OUTCOME_CONNECTOR_ID",
            "BUSINESS_OPS_OUTCOME_EXTERNAL_REF",
            "BUSINESS_OPS_OUTCOME_TEST_PROJECT_ID",
        ),
        blocker_label="no external record/status API for outcome sync",
    ),
    ProofLane(
        lane_id="work_run_artifact",
        title="Work Run Artifact Live Proof",
        live_goal="live sandbox Work Run produces dashboard-visible artifacts and review state",
        required_env=(
            "SERVER_URL",
            "TEST_ADMIN_TOKEN",
            "HIVE_SANDBOX_URL",
            "BUSINESS_OPS_WORK_RUN_TEST_PROJECT_ID",
        ),
        blocker_label="no authenticated backend/dashboard/sandbox Work Run proof environment",
    ),
    ProofLane(
        lane_id="market_intelligence",
        title="Market Intelligence Pack Live Proof",
        live_goal="authorized source feed produces a briefing artifact and delivery audit evidence",
        required_env=(
            "BUSINESS_OPS_MARKET_SOURCE_FIXTURE_OR_FEED",
            "BUSINESS_OPS_MARKET_TEST_PROJECT_ID",
            "BUSINESS_OPS_MARKET_OUTPUT_TARGET",
        ),
        blocker_label="no authorized source feed or publish target",
    ),
)


def _parse_env_line(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    if stripped.startswith("export "):
        stripped = stripped.removeprefix("export ").strip()
    if "=" not in stripped:
        return None
    key, raw_value = stripped.split("=", 1)
    key = key.strip()
    if not key or not (key[0].isalpha() or key[0] == "_"):
        return None
    if not all(char.isalnum() or char == "_" for char in key):
        return None
    value = raw_value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        value = value[1:-1]
    return key, value


def load_env_files(paths: Sequence[Path]) -> dict[str, str]:
    values: dict[str, str] = {}
    for path in paths:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            parsed = _parse_env_line(line)
            if parsed is None:
                continue
            key, value = parsed
            values[key] = value
    return values


def merged_environment(
    *,
    base_env: Mapping[str, str] | None = None,
    env_files: Sequence[Path] = (),
) -> dict[str, str]:
    merged = dict(base_env or {})
    for key, value in load_env_files(env_files).items():
        merged.setdefault(key, value)
    return merged


def evaluate_lane(lane: ProofLane, env: Mapping[str, str]) -> ProofLaneReadiness:
    configured = tuple(key for key in lane.required_env if str(env.get(key, "")).strip())
    missing = tuple(key for key in lane.required_env if key not in configured)
    status: ProofStatus = "ready" if not missing else "blocked_by_environment"
    blocker = None if status == "ready" else f"{lane.blocker_label}; missing: {', '.join(missing)}"
    return ProofLaneReadiness(
        lane_id=lane.lane_id,
        title=lane.title,
        status=status,
        configured_env=configured,
        missing_env=missing,
        blocker=blocker,
    )


def evaluate_readiness(
    *,
    env: Mapping[str, str],
    lane_ids: Sequence[str] | None = None,
) -> list[ProofLaneReadiness]:
    requested = set(lane_ids or ())
    lanes = [lane for lane in PROOF_LANES if not requested or lane.lane_id in requested]
    unknown = requested.difference(lane.lane_id for lane in PROOF_LANES)
    if unknown:
        raise ValueError(f"Unknown proof lane(s): {', '.join(sorted(unknown))}")
    return [evaluate_lane(lane, env) for lane in lanes]


def readiness_to_json(readiness: Sequence[ProofLaneReadiness]) -> str:
    return json.dumps([asdict(item) for item in readiness], indent=2, sort_keys=True)


def readiness_to_text(readiness: Sequence[ProofLaneReadiness]) -> str:
    lines = ["Business Operations live-proof readiness:"]
    for item in readiness:
        lines.append(f"- {item.lane_id}: {item.status}")
        lines.append(f"  configured_env: {', '.join(item.configured_env) or 'none'}")
        lines.append(f"  missing_env: {', '.join(item.missing_env) or 'none'}")
        if item.blocker:
            lines.append(f"  blocker: {item.blocker}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--env-file",
        action="append",
        default=[],
        help="Optional .env-style file to inspect for key presence. Values are never printed.",
    )
    parser.add_argument(
        "--lane",
        action="append",
        choices=tuple(lane.lane_id for lane in PROOF_LANES),
        help="Limit the report to one proof lane. May be passed multiple times.",
    )
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero when any requested proof lane is blocked.",
    )
    args = parser.parse_args(argv)

    env_files = [Path(raw).expanduser().resolve() for raw in args.env_file]
    if not env_files and (REPO_ROOT / ".env").exists():
        env_files = [REPO_ROOT / ".env"]
    env = merged_environment(base_env=os.environ, env_files=env_files)
    readiness = evaluate_readiness(env=env, lane_ids=args.lane)

    if args.format == "json":
        print(readiness_to_json(readiness))
    else:
        print(readiness_to_text(readiness))

    if args.strict and any(item.status != "ready" for item in readiness):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
