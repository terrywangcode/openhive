#!/usr/bin/env python3
"""Generate, run, and report one live external benchmark pack against OpenHive."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (  # noqa: E402,I001
    ensure_directory,
    parse_metadata,
    repo_root,
    resolve_live_runtime_projects_root,
    resolve_repo_path,
)
from materialize_benchmark_project_skills import materialize_benchmark_project_skills  # noqa: E402
from materialize_sample_workspaces import materialize_sample_workspaces  # noqa: E402
from materialize_runtime_builtin_skills import materialize_runtime_builtin_skills  # noqa: E402
from generate_benchmark_pack import ADAPTER_DEFAULTS, generate_pack  # noqa: E402
from live_api import LiveApiClient, expect_success, request_json_with_retry  # noqa: E402
from materialize_document_skill_fixtures import materialize_document_skill_fixtures  # noqa: E402
from serve_browser_fixtures import browser_fixture_server  # noqa: E402
from report import build_history_report  # noqa: E402
from run import run_pack  # noqa: E402


DEFAULT_PROFILES = {
    "gaia": "evals/profiles/gaia.local-chat.template.json",
    "keeper-web": "evals/profiles/keeper-web.template.json",
    "terminal-bench": "evals/profiles/terminal-bench.sandbox.template.json",
    "swe-bench-verified": "evals/profiles/swebench-verified.sandbox.template.json",
}
SANDBOX_BENCHMARKS = {"terminal-bench", "swe-bench-verified"}
_SAMPLE_WORKSPACE_BENCHMARKS = SANDBOX_BENCHMARKS | {"keeper-web"}
IDLE_RECOVERY_TIMEOUT_SEC = 30.0
IDLE_RECOVERY_POLL_SEC = 1.0
_DEFAULT_LIVE_SEARCH_FIXTURE_PATH = "evals/samples/search-fixtures/live-search-fixture.json"


def run_live_benchmark(
    *,
    benchmark: str,
    source_path: Path,
    profile_path: Path,
    output_root: Path,
    pack_id: str | None,
    display_name: str | None,
    label: str | None,
    metadata: dict[str, str],
    record_root: str,
    project_id: str,
    api_base_url: str,
    username: str,
    password: str,
    workspace_root: str | None,
    workspace_map_path: str | None,
    room_id: str | None,
    room_name: str | None,
    report_limit: int,
    root: Path | None = None,
) -> dict[str, Any]:
    base = repo_root() if root is None else root
    if benchmark not in ADAPTER_DEFAULTS:
        raise ValueError(f"Unsupported benchmark: {benchmark}")
    if not project_id:
        raise ValueError("project_id is required for live benchmark runs.")

    materialize_document_skill_fixtures(
        output_root=resolve_repo_path(".artifacts/evals/skill-fixtures", root=base),
    )
    materialize_runtime_builtin_skills(
        source_root=resolve_repo_path("server/skills", root=base),
        output_root=resolve_repo_path(".runtime/skills", root=base),
    )
    workspace_root, workspace_map_path = _normalize_sample_workspace_state(
        benchmark=benchmark,
        workspace_root=workspace_root,
        workspace_map_path=workspace_map_path,
        root=base,
    )
    benchmark_skill_result = materialize_benchmark_project_skills(
        project_root=resolve_live_runtime_projects_root(root=base) / project_id,
        fixture_root=resolve_repo_path(".artifacts/evals/skill-fixtures", root=base),
    )
    _preflight_login(
        api_base_url=api_base_url,
        username=username,
        password=password,
    )
    pre_run_health = _fetch_platform_health(
        api_base_url=api_base_url,
        username=username,
        password=password,
    )
    manifest_path = benchmark_skill_result.get("manifest_path")
    if isinstance(manifest_path, Path):
        resolved_manifest_path = manifest_path
    elif isinstance(manifest_path, str) and manifest_path:
        resolved_manifest_path = Path(manifest_path)
    else:
        resolved_manifest_path = None
    if resolved_manifest_path is not None:
        _reset_keeper_benchmark_skill_state(
            benchmark=benchmark,
            project_id=project_id,
            api_base_url=api_base_url,
            username=username,
            password=password,
            manifest_path=resolved_manifest_path,
        )

    generated = generate_pack(
        benchmark=benchmark,
        source_path=source_path,
        output_root=output_root,
        profile_path=profile_path,
        pack_id=pack_id,
        display_name=display_name,
        record_root=record_root,
        root=base,
    )
    if benchmark in SANDBOX_BENCHMARKS:
        _ensure_workspace_mapping_available(
            case_dir=generated["case_dir"],
            workspace_root=workspace_root,
            workspace_map_path=workspace_map_path,
        )
    requires_browser_fixture = _generated_cases_require_browser_fixture(generated["case_dir"])
    if requires_browser_fixture:
        _ensure_builtin_extension_active_for_project(
            project_id=project_id,
            extension_id="plugin.governed.browser",
            api_base_url=api_base_url,
            username=username,
            password=password,
        )

    env_updates = {
        "HIVE_API_BASE_URL": api_base_url,
        "HIVE_EVAL_PROJECT_ID": project_id,
        "HIVE_EVAL_USERNAME": username,
        "HIVE_EVAL_PASSWORD": password,
    }
    if workspace_root:
        env_updates["HIVE_BENCH_WORKSPACE_ROOT"] = workspace_root
    if workspace_map_path:
        env_updates["HIVE_BENCH_WORKSPACE_MAP"] = workspace_map_path
    if room_id:
        env_updates["HIVE_EVAL_LOCAL_CHAT_ROOM_ID"] = room_id
    if room_name:
        env_updates["HIVE_EVAL_LOCAL_CHAT_ROOM_NAME"] = room_name
    if _generated_cases_require_search_live(generated["case_dir"]):
        env_updates.update(_live_search_env_updates(root=base))

    with ExitStack() as stack:
        if requires_browser_fixture:
            stack.enter_context(
                browser_fixture_server(
                    output_root=resolve_repo_path(".artifacts/evals/browser-fixtures", root=base),
                )
            )
        stack.enter_context(_temporary_env(env_updates))
        payload = run_pack(
            pack_path=generated["pack_path"],
            label=label or "live",
            metadata=metadata,
            record_root_override=record_root,
            root=base,
        )
    _release_project_active_agents(
        api_base_url=api_base_url,
        username=username,
        password=password,
        project_id=project_id,
    )

    history_report = build_history_report(
        pack_id=payload["pack"]["pack_id"],
        record_root=resolve_repo_path(record_root, root=base),
        limit=report_limit,
    )
    run_dir = resolve_repo_path(
        f"{payload['run']['record_root']}/{payload['pack']['pack_id']}/{payload['run']['run_id']}",
        root=base,
    )
    ensure_directory(run_dir)
    history_report_path = run_dir / "history-report.md"
    history_report_path.write_text(history_report, encoding="utf-8")
    idle_recovery = _await_platform_idle_state(
        api_base_url=api_base_url,
        username=username,
        password=password,
        baseline_active_agents=_active_agent_count(pre_run_health),
        timeout_sec=IDLE_RECOVERY_TIMEOUT_SEC,
        poll_interval_sec=IDLE_RECOVERY_POLL_SEC,
        project_id=project_id,
    )
    health_report_path = run_dir / "platform-health.json"
    health_report_path.write_text(
        json.dumps(
            {
                "pre_run_health": pre_run_health,
                "idle_recovery": idle_recovery,
            },
            indent=2,
            ensure_ascii=True,
        )
        + "\n",
        encoding="utf-8",
    )
    if not bool(idle_recovery.get("idle_recovered")):
        raise RuntimeError(
            "Live benchmark run completed but the runtime did not return to its baseline "
            f"idle agent count within {IDLE_RECOVERY_TIMEOUT_SEC:.0f}s. "
            f"See {health_report_path}."
        )
    return {
        "generated": {key: str(value) for key, value in generated.items()},
        "run_id": payload["run"]["run_id"],
        "pack_id": payload["pack"]["pack_id"],
        "pack_path": str(generated["pack_path"]),
        "history_report_path": str(history_report_path),
        "health_report_path": str(health_report_path),
        "summary": payload["summary"],
    }


def _preflight_login(*, api_base_url: str, username: str, password: str) -> None:
    client = LiveApiClient(
        base_url=api_base_url,
        username=username,
        password=password,
    )
    client.login()


def _release_project_active_agents(
    *,
    api_base_url: str,
    username: str,
    password: str,
    project_id: str,
) -> dict[str, Any]:
    client = LiveApiClient(
        base_url=api_base_url,
        username=username,
        password=password,
    )
    client.login()
    return expect_success(
        request_json_with_retry(
            client,
            "POST",
            f"/api/projects/{project_id}/runtime/release-active-agents",
            context="release project runtime agents",
        ),
        context="release project runtime agents",
    )


def _reset_keeper_benchmark_skill_state(
    *,
    benchmark: str,
    project_id: str,
    api_base_url: str,
    username: str,
    password: str,
    manifest_path: Path,
) -> None:
    if benchmark != "keeper-web":
        return
    if not manifest_path.exists():
        raise FileNotFoundError(f"Benchmark skill manifest not found: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    keeper_skill_names = _string_list(manifest.get("keeper_skills"))
    if not keeper_skill_names:
        return

    client = LiveApiClient(
        base_url=api_base_url,
        username=username,
        password=password,
    )
    client.login()

    for skill_name in keeper_skill_names:
        response = expect_success(
            request_json_with_retry(
                client,
                "POST",
                f"/api/projects/{project_id}/skills/remove",
                payload={
                    "target_agent_role": "keeper",
                    "skill_name": skill_name,
                    "install_mode": "override",
                    "override_reason": "Reset benchmark project state before live Keeper eval run.",
                },
                context=f"reset Keeper benchmark skill {skill_name}",
            ),
            context=f"reset Keeper benchmark skill {skill_name}",
        )
        status = response.get("status")
        if status not in {"removed", "not_installed"}:
            raise RuntimeError(
                f"Unexpected Keeper benchmark skill reset status for {skill_name}: {status!r}"
            )


def _ensure_builtin_extension_active_for_project(
    *,
    project_id: str,
    extension_id: str,
    api_base_url: str,
    username: str,
    password: str,
) -> None:
    client = LiveApiClient(
        base_url=api_base_url,
        username=username,
        password=password,
    )
    client.login()

    catalog_response = expect_success(
        request_json_with_retry(
            client,
            "GET",
            f"/api/extensions/catalog?q={extension_id}",
            context=f"resolve builtin extension {extension_id}",
        ),
        context=f"resolve builtin extension {extension_id}",
    )
    items = catalog_response.get("items")
    if not isinstance(items, list):
        raise RuntimeError(f"Extension catalog response for {extension_id!r} did not include an items list.")
    catalog_entry = next(
        (
            item
            for item in items
            if isinstance(item, dict)
            and item.get("extension_id") == extension_id
            and item.get("source_id") == "builtin"
        ),
        None,
    )
    if catalog_entry is None:
        raise RuntimeError(f"Built-in extension {extension_id!r} was not found in the local catalog.")

    version = catalog_entry.get("version")
    if not isinstance(version, str) or not version:
        raise RuntimeError(f"Built-in extension {extension_id!r} did not expose a catalog version.")

    expect_success(
        request_json_with_retry(
            client,
            "POST",
            "/api/extensions/install",
            payload={
                "source_id": "builtin",
                "extension_id": extension_id,
                "version": version,
            },
            context=f"install builtin extension {extension_id}",
        ),
        context=f"install builtin extension {extension_id}",
    )
    expect_success(
        request_json_with_retry(
            client,
            "POST",
            f"/api/extensions/{extension_id}/enable",
            payload={"enabled": True},
            context=f"enable builtin extension {extension_id}",
        ),
        context=f"enable builtin extension {extension_id}",
    )
    expect_success(
        request_json_with_retry(
            client,
            "POST",
            "/api/extensions/assign",
            payload={
                "project_id": project_id,
                "extension_id": extension_id,
                "version": version,
                "assignment_type": "project",
            },
            context=f"assign builtin extension {extension_id}",
        ),
        context=f"assign builtin extension {extension_id}",
    )


def _ensure_workspace_mapping_available(
    *,
    case_dir: Path,
    workspace_root: str | None,
    workspace_map_path: str | None,
) -> None:
    if workspace_root or workspace_map_path:
        return
    for case_path in case_dir.glob("*.json"):
        text = case_path.read_text(encoding="utf-8")
        if "\"workspace_path\"" in text or "\"repo_path\"" in text:
            return
    raise ValueError(
        "Sandbox benchmarks require either HIVE_BENCH_WORKSPACE_ROOT, "
        "HIVE_BENCH_WORKSPACE_MAP, or inline workspace paths in the source export."
    )


def _generated_cases_require_browser_fixture(case_dir: Path) -> bool:
    for case_path in case_dir.glob("*.json"):
        payload = json.loads(case_path.read_text(encoding="utf-8"))
        tool_contract = payload.get("tool_contract")
        if not isinstance(tool_contract, dict):
            continue
        expected_tools = _string_list(tool_contract.get("expected_tools"))
        if "browser_open_session" in expected_tools:
            return True
        required_invocations = tool_contract.get("required_tool_invocations")
        if isinstance(required_invocations, dict) and "browser_open_session" in required_invocations:
            return True
    return False


def _generated_cases_require_search_live(case_dir: Path) -> bool:
    for case_path in case_dir.glob("*.json"):
        payload = json.loads(case_path.read_text(encoding="utf-8"))
        tool_contract = payload.get("tool_contract")
        if not isinstance(tool_contract, dict):
            continue
        expected_tools = _string_list(tool_contract.get("expected_tools"))
        if "search_live" in expected_tools:
            return True
        required_invocations = tool_contract.get("required_tool_invocations")
        if isinstance(required_invocations, dict) and "search_live" in required_invocations:
            return True
    return False


def _live_search_env_updates(*, root: Path) -> dict[str, str]:
    if os.getenv("HIVE_LIVE_SEARCH_PROVIDER", "").strip():
        return {}
    if os.getenv("TAVILY_API_KEY", "").strip():
        return {}
    return {
        "HIVE_LIVE_SEARCH_PROVIDER": "fixture",
        "HIVE_LIVE_SEARCH_FIXTURE_PATH": str(resolve_repo_path(_DEFAULT_LIVE_SEARCH_FIXTURE_PATH, root=root)),
    }


def _normalize_sample_workspace_state(
    *,
    benchmark: str,
    workspace_root: str | None,
    workspace_map_path: str | None,
    root: Path,
) -> tuple[str | None, str | None]:
    if benchmark not in _SAMPLE_WORKSPACE_BENCHMARKS:
        return workspace_root, workspace_map_path

    sample_workspace_root = resolve_repo_path(".artifacts/evals/sample-workspaces", root=root)
    sample_workspace_map_path = sample_workspace_root / "workspace-map.json"
    requested_workspace_root = Path(workspace_root).resolve() if workspace_root else None
    requested_workspace_map_path = Path(workspace_map_path).resolve() if workspace_map_path else None

    should_reset = requested_workspace_root is None and requested_workspace_map_path is None
    if requested_workspace_root == sample_workspace_root.resolve():
        should_reset = True
    if requested_workspace_map_path == sample_workspace_map_path.resolve():
        should_reset = True
    if not should_reset:
        return workspace_root, workspace_map_path

    materialized = materialize_sample_workspaces(
        seed_root=resolve_repo_path("evals/samples/workspace-seeds", root=root),
        output_root=sample_workspace_root,
    )
    resolved_workspace_root = materialized.get("workspace_root")
    resolved_workspace_map_path = materialized.get("workspace_map_path")
    return (
        str(resolved_workspace_root) if isinstance(resolved_workspace_root, Path) else workspace_root,
        str(resolved_workspace_map_path) if isinstance(resolved_workspace_map_path, Path) else workspace_map_path,
    )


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


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item]


def _fetch_platform_health(
    *,
    api_base_url: str,
    username: str,
    password: str,
) -> dict[str, Any]:
    client = LiveApiClient(
        base_url=api_base_url,
        username=username,
        password=password,
    )
    return expect_success(
        client.request_json("GET", "/healthz", include_cookie=False),
        context="fetch platform health",
    )


def _active_agent_count(health: dict[str, Any]) -> int:
    agents = health.get("agents")
    if not isinstance(agents, dict):
        raise RuntimeError(f"Platform health response is missing an agents object: {health!r}")
    active = agents.get("active")
    if not isinstance(active, int):
        raise RuntimeError(f"Platform health response is missing agents.active: {health!r}")
    return active


def _remaining_project_active_count(release_result: dict[str, Any]) -> int:
    remaining = release_result.get("remaining_active_count")
    if not isinstance(remaining, int):
        raise RuntimeError(f"Project runtime release response is missing remaining_active_count: {release_result!r}")
    return remaining


def _await_platform_idle_state(
    *,
    api_base_url: str,
    username: str,
    password: str,
    baseline_active_agents: int,
    timeout_sec: float,
    poll_interval_sec: float,
    project_id: str | None = None,
) -> dict[str, Any]:
    started = time.monotonic()
    deadline = started + max(timeout_sec, 0.0)
    observations: list[dict[str, Any]] = []

    while True:
        health = _fetch_platform_health(
            api_base_url=api_base_url,
            username=username,
            password=password,
        )
        active_agents = _active_agent_count(health)
        project_release_result = None
        remaining_project_active_agents = None
        if project_id:
            project_release_result = _release_project_active_agents(
                api_base_url=api_base_url,
                username=username,
                password=password,
                project_id=project_id,
            )
            remaining_project_active_agents = _remaining_project_active_count(project_release_result)
        elapsed_sec = max(time.monotonic() - started, 0.0)
        observation: dict[str, Any] = {
            "elapsed_sec": round(elapsed_sec, 3),
            "active_agents": active_agents,
            "status": health.get("status"),
            "db": health.get("db"),
        }
        if project_release_result is not None:
            observation["released_project_agent_count"] = project_release_result.get("released_count")
            observation["remaining_project_active_count"] = remaining_project_active_agents
            observation["remaining_project_active_agent_ids"] = project_release_result.get(
                "remaining_active_agent_ids",
                [],
            )
        observations.append(observation)
        if active_agents <= baseline_active_agents:
            return {
                "baseline_active_agents": baseline_active_agents,
                "idle_recovered": True,
                "recovery_scope": "platform",
                "duration_sec": round(elapsed_sec, 3),
                "observations": observations,
            }
        if remaining_project_active_agents == 0:
            return {
                "baseline_active_agents": baseline_active_agents,
                "idle_recovered": True,
                "recovery_scope": "project",
                "duration_sec": round(elapsed_sec, 3),
                "observations": observations,
            }
        if time.monotonic() >= deadline:
            return {
                "baseline_active_agents": baseline_active_agents,
                "idle_recovered": False,
                "recovery_scope": "platform",
                "duration_sec": round(elapsed_sec, 3),
                "observations": observations,
            }
        time.sleep(max(poll_interval_sec, 0.0))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", required=True, choices=tuple(sorted(ADAPTER_DEFAULTS)))
    parser.add_argument("--source", required=True, help="Path to a local benchmark JSON/JSONL export.")
    parser.add_argument("--profile", default="", help="Optional profile override.")
    parser.add_argument("--output-root", default=".artifacts/evals/generated")
    parser.add_argument("--pack-id", default="")
    parser.add_argument("--display-name", default="")
    parser.add_argument("--label", default="live")
    parser.add_argument("--record-root", default=".artifacts/evals")
    parser.add_argument("--meta", action="append", default=[], help="Attach run metadata in key=value form.")
    parser.add_argument("--report-limit", type=int, default=10)
    parser.add_argument("--api-base-url", default=os.environ.get("HIVE_API_BASE_URL", "http://127.0.0.1:8080"))
    parser.add_argument("--project-id", default=os.environ.get("HIVE_EVAL_PROJECT_ID", ""))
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
    parser.add_argument("--workspace-root", default=os.environ.get("HIVE_BENCH_WORKSPACE_ROOT", ""))
    parser.add_argument("--workspace-map", default=os.environ.get("HIVE_BENCH_WORKSPACE_MAP", ""))
    parser.add_argument("--room-id", default=os.environ.get("HIVE_EVAL_LOCAL_CHAT_ROOM_ID", ""))
    parser.add_argument("--room-name", default=os.environ.get("HIVE_EVAL_LOCAL_CHAT_ROOM_NAME", ""))
    args = parser.parse_args(argv)

    metadata = parse_metadata(args.meta)
    profile = args.profile or DEFAULT_PROFILES[args.benchmark]
    result = run_live_benchmark(
        benchmark=args.benchmark,
        source_path=resolve_repo_path(args.source),
        profile_path=resolve_repo_path(profile),
        output_root=resolve_repo_path(args.output_root),
        pack_id=args.pack_id or None,
        display_name=args.display_name or None,
        label=args.label or None,
        metadata=metadata,
        record_root=args.record_root,
        project_id=args.project_id,
        api_base_url=args.api_base_url,
        username=args.username,
        password=args.password,
        workspace_root=args.workspace_root or None,
        workspace_map_path=args.workspace_map or None,
        room_id=args.room_id or None,
        room_name=args.room_name or None,
        report_limit=args.report_limit,
    )
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
