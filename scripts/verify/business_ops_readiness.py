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
ProofLevel = Literal["source_only", "tested", "live_proven", "blocked_by_environment"]
_SECRET_ENV_KEY_FRAGMENTS = ("SECRET", "TOKEN", "PASSWORD", "API_KEY", "APIKEY", "CREDENTIAL", "ENCRYPT_KEY")
_MIN_SECRET_VALUE_LENGTH = 8

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROOF_ARTIFACTS_ROOT = REPO_ROOT / ".artifacts" / "business-operations-platform-live-proof"
DEFAULT_PROOF_ENV_FILE = DEFAULT_PROOF_ARTIFACTS_ROOT / "business-ops-proof.env"


@dataclass(frozen=True)
class ProofLane:
    lane_id: str
    title: str
    live_goal: str
    required_env: tuple[str, ...]
    blocker_label: str
    strict_by_default: bool = True


@dataclass(frozen=True)
class ProofLaneReadiness:
    lane_id: str
    title: str
    status: ProofStatus
    proof_level: ProofLevel
    configured_env: tuple[str, ...]
    missing_env: tuple[str, ...]
    blocker: str | None
    artifact_path: str | None
    artifact_secret_key_matches: tuple[str, ...] = ()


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
    ProofLane(
        lane_id="customer_signal_triage",
        title="Customer Signal Triage Pack Live Proof",
        live_goal="authorized customer-risk source feed creates an approved governed follow-up and synced outcome",
        required_env=(
            "BUSINESS_OPS_CUSTOMER_SOURCE_FIXTURE_OR_FEED",
            "BUSINESS_OPS_CUSTOMER_TEST_PROJECT_ID",
            "BUSINESS_OPS_CUSTOMER_OUTPUT_TARGET",
        ),
        blocker_label="no authorized customer source feed or lifecycle target",
    ),
    ProofLane(
        lane_id="policy_monitor",
        title="Policy Monitor Pack Live Proof",
        live_goal="authorized policy-update source feed creates an approved governed review and synced outcome",
        required_env=(
            "BUSINESS_OPS_POLICY_SOURCE_FIXTURE_OR_FEED",
            "BUSINESS_OPS_POLICY_TEST_PROJECT_ID",
            "BUSINESS_OPS_POLICY_OUTPUT_TARGET",
        ),
        blocker_label="no authorized policy source feed or lifecycle target",
    ),
    ProofLane(
        lane_id="market_intelligence_fixture",
        title="Market Intelligence Fixture Proof",
        live_goal=(
            "fixture market source creates governed report/publish proposals and a synced fixture publish outcome"
        ),
        required_env=(),
        blocker_label="deterministic fixture market-intelligence proof is runnable without external environment",
    ),
    ProofLane(
        lane_id="dingtalk_source_ingestion",
        title="DingTalk Source Ingestion Proof",
        live_goal="real DingTalk group messages create normalized signals and pack-owned proposals",
        required_env=(
            "DINGTALK_APP_KEY",
            "DINGTALK_APP_SECRET",
            "BUSINESS_OPS_DINGTALK_TEST_PROJECT_ID",
            "BUSINESS_OPS_DINGTALK_TEST_GROUP_ID",
        ),
        blocker_label="no DingTalk source connector live proof environment",
        strict_by_default=False,
    ),
    ProofLane(
        lane_id="gmail_source_ingestion",
        title="Gmail Source Ingestion Proof",
        live_goal="authorized Gmail threads create normalized signals without leaking mailbox credentials",
        required_env=(
            "GMAIL_CONNECTOR_CREDENTIAL_HANDLE",
            "BUSINESS_OPS_GMAIL_TEST_PROJECT_ID",
            "BUSINESS_OPS_GMAIL_TEST_THREAD_ID",
        ),
        blocker_label="no Gmail source connector live proof environment",
        strict_by_default=False,
    ),
    ProofLane(
        lane_id="crm_writeback",
        title="CRM Writeback Proof",
        live_goal="approved action writes to a CRM/task system with idempotency, audit, and outcome sync",
        required_env=(
            "BUSINESS_OPS_CRM_CONNECTOR_ID",
            "BUSINESS_OPS_CRM_TARGET_BINDING_ID",
            "BUSINESS_OPS_CRM_TEST_PROJECT_ID",
        ),
        blocker_label="no CRM target connector live proof environment",
        strict_by_default=False,
    ),
    ProofLane(
        lane_id="social_source_feed",
        title="Social / Review Source Feed Proof",
        live_goal="authorized social or review data feed creates normalized signals for market-intelligence packs",
        required_env=(
            "BUSINESS_OPS_SOCIAL_SOURCE_CONNECTOR_ID",
            "BUSINESS_OPS_SOCIAL_SOURCE_BINDING_ID",
            "BUSINESS_OPS_SOCIAL_TEST_PROJECT_ID",
        ),
        blocker_label="no authorized social/review source feed proof environment",
        strict_by_default=False,
    ),
)
DEFAULT_STRICT_LANE_IDS = frozenset(lane.lane_id for lane in PROOF_LANES if lane.strict_by_default)

_PROOF_ARTIFACT_FILES: Mapping[str, tuple[str, ...]] = {
    "source_only_live": ("feishu-source-ingestion-live-proven.json",),
    "feishu_source_ingestion": ("feishu-source-ingestion-live-proven.json",),
    "fixture_external_closed_loop": ("fixture-closed-loop.json",),
    "sandbox_external_closed_loop": ("feishu-base-closed-loop.json",),
    "tenant_live_proven": ("feishu-base-closed-loop.json",),
    "external_writeback": ("feishu-writeback.json",),
    "outcome_sync": ("feishu-outcome-sync.json",),
    "work_run_artifact": ("work-run-artifact.json",),
    "market_intelligence": ("market-intelligence-live.json",),
    "customer_signal_triage": ("customer-signal-triage-live.json",),
    "policy_monitor": ("policy-monitor-live.json",),
    "market_intelligence_fixture": ("market-intelligence-fixture.json",),
}
_AUTH_ENV_GROUPS: Mapping[str, tuple[tuple[str, ...], ...]] = {
    "work_run_artifact": (
        ("TEST_ADMIN_TOKEN",),
        ("HIVE_ADMIN_USERNAME", "HIVE_ADMIN_PASSWORD"),
        ("HIVE_LIVE_ACCEPTANCE_ADMIN_USERNAME", "HIVE_LIVE_ACCEPTANCE_ADMIN_PASSWORD"),
    ),
}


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


def default_env_files(*, repo_root: Path = REPO_ROOT) -> list[Path]:
    """Return default non-secret env files, keeping repo .env higher precedence."""
    candidates = [
        repo_root / ".artifacts" / "business-operations-platform-live-proof" / "business-ops-proof.env",
        repo_root / ".env",
    ]
    return [path for path in candidates if path.exists()]


def evaluate_lane(
    lane: ProofLane,
    env: Mapping[str, str],
    *,
    artifacts_root: Path = DEFAULT_PROOF_ARTIFACTS_ROOT,
) -> ProofLaneReadiness:
    configured_list = [key for key in lane.required_env if str(env.get(key, "")).strip()]
    missing_list = [key for key in lane.required_env if key not in configured_list]
    auth_group = _configured_auth_group(lane.lane_id, env)
    if auth_group:
        configured_list.extend(key for key in auth_group if key not in configured_list)
    elif lane.lane_id in _AUTH_ENV_GROUPS:
        missing_list.extend(_AUTH_ENV_GROUPS[lane.lane_id][0])
    configured = tuple(configured_list)
    missing = tuple(missing_list)
    status: ProofStatus = "ready" if not missing else "blocked_by_environment"
    blocker = None if status == "ready" else f"{lane.blocker_label}; missing: {', '.join(missing)}"
    artifact_path, artifact_secret_key_matches = _live_proof_artifact_path(
        lane.lane_id,
        artifacts_root=artifacts_root,
        env=env,
    )
    if artifact_secret_key_matches:
        status = "blocked_by_environment"
        blocker = (
            "proof artifact hygiene failed; artifact contains configured secret-like env values for keys: "
            f"{', '.join(artifact_secret_key_matches)}"
        )
    return ProofLaneReadiness(
        lane_id=lane.lane_id,
        title=lane.title,
        status=status,
        proof_level=_proof_level(lane=lane, status=status, artifact_path=artifact_path),
        configured_env=configured,
        missing_env=missing,
        blocker=blocker,
        artifact_path=_safe_path_label(artifact_path) if artifact_path is not None else None,
        artifact_secret_key_matches=artifact_secret_key_matches,
    )


def _configured_auth_group(lane_id: str, env: Mapping[str, str]) -> tuple[str, ...]:
    for group in _AUTH_ENV_GROUPS.get(lane_id, ()):
        if all(str(env.get(key, "")).strip() for key in group):
            return group
    return ()


def evaluate_readiness(
    *,
    env: Mapping[str, str],
    lane_ids: Sequence[str] | None = None,
    artifacts_root: Path = DEFAULT_PROOF_ARTIFACTS_ROOT,
) -> list[ProofLaneReadiness]:
    requested = set(lane_ids or ())
    lanes = [lane for lane in PROOF_LANES if not requested or lane.lane_id in requested]
    unknown = requested.difference(lane.lane_id for lane in PROOF_LANES)
    if unknown:
        raise ValueError(f"Unknown proof lane(s): {', '.join(sorted(unknown))}")
    return [evaluate_lane(lane, env, artifacts_root=artifacts_root) for lane in lanes]


def readiness_to_json(readiness: Sequence[ProofLaneReadiness]) -> str:
    return json.dumps([asdict(item) for item in readiness], indent=2, sort_keys=True)


def readiness_to_text(readiness: Sequence[ProofLaneReadiness]) -> str:
    lines = ["Business Operations live-proof readiness:"]
    for item in readiness:
        lines.append(f"- {item.lane_id}: {item.status}")
        lines.append(f"  proof_level: {item.proof_level}")
        if item.artifact_path:
            lines.append(f"  artifact_path: {item.artifact_path}")
        lines.append(f"  configured_env: {', '.join(item.configured_env) or 'none'}")
        lines.append(f"  missing_env: {', '.join(item.missing_env) or 'none'}")
        if item.artifact_secret_key_matches:
            lines.append(f"  artifact_secret_key_matches: {', '.join(item.artifact_secret_key_matches)}")
        if item.blocker:
            lines.append(f"  blocker: {item.blocker}")
    return "\n".join(lines)


def strict_blocking_lanes(
    readiness: Sequence[ProofLaneReadiness],
    *,
    requested_lane_ids: Sequence[str] | None = None,
) -> tuple[ProofLaneReadiness, ...]:
    """Return lanes that should make `--strict` fail.

    Without explicit `--lane` filters, strict mode enforces the default release
    proof set and reports expansion ecosystem lanes as non-blocking blockers.
    Passing one or more `--lane` values makes those requested lanes blocking.
    """

    requested = set(requested_lane_ids or ())
    blocking_ids = requested if requested else DEFAULT_STRICT_LANE_IDS
    return tuple(item for item in readiness if item.lane_id in blocking_ids and item.status != "ready")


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
        "--artifacts-root",
        default=str(DEFAULT_PROOF_ARTIFACTS_ROOT),
        help="Directory containing sanitized proof artifacts. Values inside artifacts are never printed.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help=(
            "Exit non-zero when any explicitly requested proof lane is blocked. "
            "Without --lane, enforce the default release proof set while still "
            "reporting non-blocking expansion lanes."
        ),
    )
    args = parser.parse_args(argv)

    env_files = [Path(raw).expanduser().resolve() for raw in args.env_file]
    if not env_files:
        env_files = default_env_files()
    env = merged_environment(base_env=os.environ, env_files=env_files)
    readiness = evaluate_readiness(env=env, lane_ids=args.lane, artifacts_root=Path(args.artifacts_root))

    if args.format == "json":
        print(readiness_to_json(readiness))
    else:
        print(readiness_to_text(readiness))

    if any(item.artifact_secret_key_matches for item in readiness):
        return 1
    if args.strict and strict_blocking_lanes(readiness, requested_lane_ids=args.lane):
        return 1
    return 0


def _live_proof_artifact_path(
    lane_id: str,
    *,
    artifacts_root: Path,
    env: Mapping[str, str],
) -> tuple[Path | None, tuple[str, ...]]:
    for filename in _PROOF_ARTIFACT_FILES.get(lane_id, ()):
        path = artifacts_root / filename
        secret_key_matches = artifact_secret_key_matches(path, env=env)
        if secret_key_matches:
            return path, secret_key_matches
        if _artifact_is_live_proven(path, lane_id=lane_id):
            return path, ()
    return None, ()


def artifact_secret_key_matches(path: Path, *, env: Mapping[str, str]) -> tuple[str, ...]:
    """Return secret-like env key names whose values appear in an artifact."""

    if not path.exists() or not path.is_file():
        return ()
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ()
    matches: list[str] = []
    for key, raw_value in sorted(env.items()):
        value = str(raw_value)
        if not _is_secret_like_env_key(key) or len(value) < _MIN_SECRET_VALUE_LENGTH:
            continue
        if value and value in content:
            matches.append(key)
    return tuple(matches)


def _is_secret_like_env_key(key: str) -> bool:
    normalized = key.upper()
    return any(fragment in normalized for fragment in _SECRET_ENV_KEY_FRAGMENTS)


def _artifact_is_live_proven(path: Path, *, lane_id: str) -> bool:
    if not path.exists() or path.suffix != ".json":
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(payload, dict):
        return False
    status = payload.get("status")
    if status not in {"succeeded", "live_proven"}:
        return False
    artifact_lane = payload.get("proof_lane_id") or payload.get("proof_lane")
    if lane_id == "source_only_live":
        return artifact_lane == "feishu_source_ingestion"
    if lane_id in {"sandbox_external_closed_loop", "tenant_live_proven"}:
        compatible_lanes = payload.get("closed_loop_lanes")
        return artifact_lane == "feishu_base_closed_loop" and (
            isinstance(compatible_lanes, list) and lane_id in compatible_lanes
        )
    return artifact_lane == lane_id


def _proof_level(*, lane: ProofLane, status: ProofStatus, artifact_path: Path | None) -> ProofLevel:
    if status == "blocked_by_environment":
        return "blocked_by_environment"
    if artifact_path is not None:
        return "live_proven"
    if lane.lane_id in {"source_only_live", "feishu_source_ingestion"}:
        return "source_only"
    return "tested"


def _safe_path_label(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


if __name__ == "__main__":
    raise SystemExit(main())
