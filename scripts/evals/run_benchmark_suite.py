#!/usr/bin/env python3
"""Run the OpenHive benchmark suite and write consolidated benchmark reports."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (  # noqa: E402,I001
    display_path,
    ensure_directory,
    parse_metadata,
    repo_root,
    resolve_repo_path,
    utc_now_iso,
)
from materialize_sample_workspaces import materialize_sample_workspaces  # noqa: E402
from report_benchmark_trends import (  # noqa: E402
    DEFAULT_PACK_IDS as DEFAULT_TREND_PACK_IDS,
    DEFAULT_PROBE_PACK_IDS,
    build_benchmark_trend_report,
)
from report_sample_benchmarks import (  # noqa: E402
    DEFAULT_PACK_IDS as DEFAULT_SAMPLE_PACK_IDS,
    build_sample_benchmark_report,
)
from run import run_pack  # noqa: E402
from run_live_pack import ServiceSpec, ensure_services_ready, stop_managed_services  # noqa: E402
from run_live_benchmark import run_live_benchmark  # noqa: E402

STABLE_OFFLINE_PACK_PATHS = (
    "evals/packs/openhive-agent-scenarios.json",
    "evals/packs/openhive-dogfooding-core.json",
    "evals/packs/openhive-customer-signal-triage.json",
    "evals/packs/openhive-customer-delivery-risk.json",
)
DEFAULT_GENERATED_OUTPUT_ROOT = ".artifacts/evals/generated"
DEFAULT_SAMPLE_WORKSPACE_ROOT = ".artifacts/evals/sample-workspaces"
DEFAULT_SAMPLE_REPORT_PATH = ".artifacts/evals/sample-benchmark-report.md"
DEFAULT_TREND_REPORT_PATH = ".artifacts/evals/benchmark-trend-report.md"
DEFAULT_SANDBOX_BASE_URL = "http://127.0.0.1:8091"

SAMPLE_BENCHMARK_RUNS = (
    {
        "benchmark": "gaia",
        "source": "evals/samples/benchmark-sources/gaia-smoke.jsonl",
        "pack_id": "gaia-smoke-samples",
        "display_name": "GAIA Smoke Samples",
        "category": "agent",
        "needs_workspace_map": False,
    },
    {
        "benchmark": "gaia",
        "source": "evals/samples/benchmark-sources/gaia-tool-use.jsonl",
        "pack_id": "gaia-tool-use-samples",
        "display_name": "GAIA Tool-Use Samples",
        "category": "agent",
        "needs_workspace_map": False,
        "profile": "evals/profiles/gaia.local-chat.tool-contract.template.json",
    },
    {
        "benchmark": "keeper-web",
        "source": "evals/samples/benchmark-sources/keeper-web-smoke.jsonl",
        "pack_id": "keeper-web-smoke-samples",
        "display_name": "Keeper Web Smoke Samples",
        "category": "agent",
        "needs_workspace_map": False,
    },
    {
        "benchmark": "keeper-web",
        "source": "evals/samples/benchmark-sources/keeper-web-tool-use.jsonl",
        "pack_id": "keeper-web-tool-use-samples",
        "display_name": "Keeper Web Tool-Use Samples",
        "category": "agent",
        "needs_workspace_map": False,
        "profile": "evals/profiles/keeper-web.tool-contract.template.json",
    },
    {
        "benchmark": "terminal-bench",
        "source": "evals/samples/benchmark-sources/terminal-bench-artifact-workflows.json",
        "pack_id": "terminal-bench-artifact-workflow-samples",
        "display_name": "Terminal-Bench Artifact Workflow Samples",
        "category": "sandbox",
        "needs_workspace_map": True,
        "profile": "evals/profiles/terminal-bench.artifact-workflow.template.json",
    },
    {
        "benchmark": "terminal-bench",
        "source": "evals/samples/benchmark-sources/terminal-bench-smoke.json",
        "pack_id": "terminal-bench-smoke-samples",
        "display_name": "Terminal-Bench Smoke Samples",
        "category": "sandbox",
        "needs_workspace_map": True,
    },
    {
        "benchmark": "swe-bench-verified",
        "source": "evals/samples/benchmark-sources/swebench-verified-smoke.json",
        "pack_id": "swebench-verified-smoke-samples",
        "display_name": "SWE-Bench Verified Smoke Samples",
        "category": "sandbox",
        "needs_workspace_map": True,
    },
)
PROBE_BENCHMARK_RUNS = (
    {
        "benchmark": "gaia",
        "source": "evals/samples/benchmark-sources/gaia-memory-probes.jsonl",
        "pack_id": "gaia-memory-probes",
        "display_name": "GAIA Memory Probes",
        "needs_workspace_map": False,
        "label": "probes",
    },
)


def run_benchmark_suite(
    *,
    project_id: str,
    api_base_url: str,
    sandbox_base_url: str,
    username: str,
    password: str,
    label: str,
    metadata: dict[str, str],
    include_probes: bool,
    agent_only: bool,
    skip_live: bool,
    skip_offline: bool,
    record_root: Path,
    generated_output_root: Path,
    sample_workspace_root: Path,
    sample_workspace_seed_root: Path,
    sample_report_path: Path,
    trend_report_path: Path,
    report_limit: int,
    live_timeout_sec: float,
    ensure_local_services: bool,
    keep_started_services: bool,
    room_id: str | None,
    room_name: str | None,
    root: Path | None = None,
) -> dict[str, Any]:
    base = repo_root() if root is None else root
    if not skip_live and not project_id:
        raise ValueError("project_id is required unless --skip-live is set.")

    record_root = resolve_repo_path(record_root, root=base)
    generated_output_root = resolve_repo_path(generated_output_root, root=base)
    sample_workspace_root = resolve_repo_path(sample_workspace_root, root=base)
    sample_workspace_seed_root = resolve_repo_path(sample_workspace_seed_root, root=base)
    sample_report_path = resolve_repo_path(sample_report_path, root=base)
    trend_report_path = resolve_repo_path(trend_report_path, root=base)

    offline_runs: list[dict[str, Any]] = []
    live_runs: list[dict[str, Any]] = []
    workspace_result: dict[str, object] | None = None
    managed_services = []

    if not skip_offline:
        for pack_path in STABLE_OFFLINE_PACK_PATHS:
            offline_runs.append(
                run_pack(
                    pack_path=resolve_repo_path(pack_path, root=base),
                    label=label,
                    metadata=metadata,
                    record_root_override=str(record_root),
                    root=base,
                )
            )

    try:
        if not skip_live and ensure_local_services:
            managed_services = ensure_services_ready(
                specs=_suite_service_specs(
                    api_base_url=api_base_url,
                    sandbox_base_url=sandbox_base_url,
                ),
                root=base,
            )

        if not skip_live:
            with _temporary_env({"HIVE_EVAL_TIMEOUT_SEC": str(live_timeout_sec)}):
                selected_sample_runs = [
                    config
                    for config in SAMPLE_BENCHMARK_RUNS
                    if not agent_only or str(config.get("category", "")) == "agent"
                ]
                workspace_map_arg: str | None = None
                if any(bool(config["needs_workspace_map"]) for config in selected_sample_runs):
                    workspace_result = materialize_sample_workspaces(
                        seed_root=sample_workspace_seed_root,
                        output_root=sample_workspace_root,
                    )
                    workspace_map_arg = str(Path(str(workspace_result["workspace_map_path"])))
                for config in selected_sample_runs:
                    per_run_workspace_map_arg = workspace_map_arg if config["needs_workspace_map"] else None
                    live_runs.append(
                        run_live_benchmark(
                            benchmark=str(config["benchmark"]),
                            source_path=resolve_repo_path(str(config["source"]), root=base),
                            profile_path=_profile_path_for_config(config=config, root=base),
                            output_root=generated_output_root,
                            pack_id=str(config["pack_id"]),
                            display_name=str(config["display_name"]),
                            label=label,
                            metadata=metadata,
                            record_root=str(record_root),
                            project_id=project_id,
                            api_base_url=api_base_url,
                            username=username,
                            password=password,
                            workspace_root=None,
                            workspace_map_path=per_run_workspace_map_arg,
                            room_id=room_id,
                            room_name=room_name,
                            report_limit=report_limit,
                            root=base,
                        )
                    )
                if include_probes:
                    for config in PROBE_BENCHMARK_RUNS:
                        live_runs.append(
                            run_live_benchmark(
                                benchmark=str(config["benchmark"]),
                                source_path=resolve_repo_path(str(config["source"]), root=base),
                                profile_path=_profile_path_for_config(config=config, root=base),
                                output_root=generated_output_root,
                                pack_id=str(config["pack_id"]),
                                display_name=str(config["display_name"]),
                                label=str(config.get("label") or label),
                                metadata=metadata,
                                record_root=str(record_root),
                                project_id=project_id,
                                api_base_url=api_base_url,
                                username=username,
                                password=password,
                                workspace_root=None,
                                workspace_map_path=None,
                                room_id=room_id,
                                room_name=room_name,
                                report_limit=report_limit,
                                root=base,
                            )
                        )
    finally:
        if managed_services and not keep_started_services:
            stop_managed_services(managed_services)

    sample_report = build_sample_benchmark_report(
        pack_ids=list(DEFAULT_SAMPLE_PACK_IDS),
        probe_pack_ids=list(DEFAULT_PROBE_PACK_IDS),
        record_root=record_root,
    )
    ensure_directory(sample_report_path.parent)
    sample_report_path.write_text(sample_report, encoding="utf-8")

    trend_report = build_benchmark_trend_report(
        pack_ids=list(DEFAULT_TREND_PACK_IDS),
        probe_pack_ids=list(DEFAULT_PROBE_PACK_IDS),
        record_root=record_root,
        limit=report_limit,
    )
    ensure_directory(trend_report_path.parent)
    trend_report_path.write_text(trend_report, encoding="utf-8")

    suite_id = utc_now_iso().replace(":", "").replace("-", "").replace("+00:00", "z") + "-benchmark-suite"
    suite_dir = ensure_directory(record_root / "suites")
    suite_summary_path = suite_dir / f"{suite_id}.json"
    suite_payload = {
        "suite_id": suite_id,
        "generated_at": utc_now_iso(),
        "project_id": project_id,
        "api_base_url": api_base_url,
        "sandbox_base_url": sandbox_base_url,
        "label": label,
        "metadata": metadata,
        "include_probes": include_probes,
        "agent_only": agent_only,
        "skip_live": skip_live,
        "skip_offline": skip_offline,
        "live_timeout_sec": live_timeout_sec,
        "ensure_local_services": ensure_local_services,
        "keep_started_services": keep_started_services,
        "record_root": display_path(record_root, root=base),
        "generated_output_root": display_path(generated_output_root, root=base),
        "sample_workspace_root": display_path(sample_workspace_root, root=base),
        "sample_report_path": display_path(sample_report_path, root=base),
        "trend_report_path": display_path(trend_report_path, root=base),
        "workspace_result": _stringify_paths(workspace_result),
        "offline_runs": _summarize_runs(offline_runs),
        "live_runs": _summarize_runs(live_runs),
    }
    suite_summary_path.write_text(json.dumps(suite_payload, indent=2, ensure_ascii=True), encoding="utf-8")
    suite_payload["suite_summary_path"] = display_path(suite_summary_path, root=base)
    return suite_payload


def _suite_service_specs(*, api_base_url: str, sandbox_base_url: str) -> list[ServiceSpec]:
    return [
        ServiceSpec(
            name="backend",
            health_url=f"{api_base_url.rstrip('/')}/healthz",
            command=["uv", "run", "uvicorn", "hive.main:app", "--port", "8080"],
            cwd="server",
            startup_timeout_sec=90.0,
        ),
        ServiceSpec(
            name="sandbox",
            health_url=f"{sandbox_base_url.rstrip('/')}/healthz",
            command=["uv", "run", "uvicorn", "hive.container.sandbox_entrypoint:app", "--port", "8091"],
            cwd="server",
            startup_timeout_sec=60.0,
        ),
    ]


def _default_profile_path(benchmark: str, *, root: Path) -> Path:
    profile_map = {
        "gaia": "evals/profiles/gaia.local-chat.template.json",
        "keeper-web": "evals/profiles/keeper-web.template.json",
        "terminal-bench": "evals/profiles/terminal-bench.sandbox.template.json",
        "swe-bench-verified": "evals/profiles/swebench-verified.sandbox.template.json",
    }
    return resolve_repo_path(profile_map[benchmark], root=root)


def _profile_path_for_config(*, config: dict[str, object], root: Path) -> Path:
    profile = config.get("profile")
    if isinstance(profile, str) and profile:
        return resolve_repo_path(profile, root=root)
    return _default_profile_path(str(config["benchmark"]), root=root)


def _summarize_runs(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    summarized: list[dict[str, Any]] = []
    for payload in runs:
        summarized.append(
            {
                "pack_id": payload.get("pack_id") or payload.get("pack", {}).get("pack_id"),
                "run_id": payload.get("run_id") or payload.get("run", {}).get("run_id"),
                "summary": payload.get("summary"),
                "history_report_path": payload.get("history_report_path"),
            }
        )
    return summarized


def _stringify_paths(payload: dict[str, object] | None) -> dict[str, object] | None:
    if payload is None:
        return None
    return {key: str(value) for key, value in payload.items()}


@contextmanager
def _temporary_env(updates: dict[str, str]) -> Iterator[None]:
    previous = {key: os.environ.get(key) for key in updates}
    try:
        for key, value in updates.items():
            os.environ[key] = value
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", default=os.environ.get("HIVE_EVAL_PROJECT_ID", ""))
    parser.add_argument("--api-base-url", default=os.environ.get("HIVE_API_BASE_URL", "http://127.0.0.1:8080"))
    parser.add_argument("--sandbox-base-url", default=os.environ.get("HIVE_SANDBOX_URL", DEFAULT_SANDBOX_BASE_URL))
    parser.add_argument(
        "--username",
        default=(
            os.environ.get("HIVE_EVAL_USERNAME")
            or os.environ.get("HIVE_LIVE_ACCEPTANCE_ADMIN_USERNAME")
            or os.environ.get("HIVE_ADMIN_USERNAME")
            or "admin"
        ),
    )
    parser.add_argument(
        "--password",
        default=(
            os.environ.get("HIVE_EVAL_PASSWORD")
            or os.environ.get("HIVE_LIVE_ACCEPTANCE_ADMIN_PASSWORD")
            or os.environ.get("HIVE_ADMIN_PASSWORD")
            or "admin123"
        ),
    )
    parser.add_argument("--label", default="suite")
    parser.add_argument("--meta", action="append", default=[], help="Attach suite metadata in key=value form.")
    parser.add_argument("--include-probes", action="store_true")
    parser.add_argument(
        "--agent-only",
        action="store_true",
        help="Run only Keeper/Scout-facing benchmark packs and skip sandbox Codex packs.",
    )
    parser.add_argument("--skip-live", action="store_true")
    parser.add_argument("--skip-offline", action="store_true")
    parser.add_argument("--record-root", default=".artifacts/evals")
    parser.add_argument("--generated-output-root", default=DEFAULT_GENERATED_OUTPUT_ROOT)
    parser.add_argument("--sample-workspace-root", default=DEFAULT_SAMPLE_WORKSPACE_ROOT)
    parser.add_argument("--sample-workspace-seed-root", default="evals/samples/workspace-seeds")
    parser.add_argument("--sample-report", default=DEFAULT_SAMPLE_REPORT_PATH)
    parser.add_argument("--trend-report", default=DEFAULT_TREND_REPORT_PATH)
    parser.add_argument("--report-limit", type=int, default=5)
    parser.add_argument("--live-timeout-sec", type=float, default=float(os.environ.get("HIVE_EVAL_TIMEOUT_SEC", "30")))
    parser.add_argument("--no-ensure-local-services", action="store_true")
    parser.add_argument("--keep-started-services", action="store_true")
    parser.add_argument("--room-id", default=os.environ.get("HIVE_EVAL_LOCAL_CHAT_ROOM_ID", ""))
    parser.add_argument("--room-name", default=os.environ.get("HIVE_EVAL_LOCAL_CHAT_ROOM_NAME", ""))
    args = parser.parse_args(argv)

    result = run_benchmark_suite(
        project_id=args.project_id,
        api_base_url=args.api_base_url,
        sandbox_base_url=args.sandbox_base_url,
        username=args.username,
        password=args.password,
        label=args.label,
        metadata=parse_metadata(args.meta),
        include_probes=args.include_probes,
        agent_only=args.agent_only,
        skip_live=args.skip_live,
        skip_offline=args.skip_offline,
        record_root=Path(args.record_root),
        generated_output_root=Path(args.generated_output_root),
        sample_workspace_root=Path(args.sample_workspace_root),
        sample_workspace_seed_root=Path(args.sample_workspace_seed_root),
        sample_report_path=Path(args.sample_report),
        trend_report_path=Path(args.trend_report),
        report_limit=args.report_limit,
        live_timeout_sec=args.live_timeout_sec,
        ensure_local_services=not args.no_ensure_local_services,
        keep_started_services=args.keep_started_services,
        room_id=args.room_id or None,
        room_name=args.room_name or None,
    )
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
