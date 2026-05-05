"""Tests for the repo-native OpenHive eval harness scripts."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml


def _load_module(*relative_parts: str):
    script_path = Path(__file__).resolve().parents[3].joinpath(*relative_parts)
    module_name = "_eval_harness_" + "_".join(relative_parts).replace(".", "_")
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


eval_common = _load_module("scripts", "evals", "common.py")
eval_run = _load_module("scripts", "evals", "run.py")
eval_report = _load_module("scripts", "evals", "report.py")
eval_external_case = _load_module("scripts", "evals", "run_external_case.py")
eval_benchmark_pack = _load_module("scripts", "evals", "generate_benchmark_pack.py")
eval_live_api = _load_module("scripts", "evals", "live_api.py")
eval_live_keeper_session = _load_module("scripts", "evals", "runners", "live_keeper_session.py")
eval_live_local_chat = _load_module("scripts", "evals", "runners", "live_local_chat.py")
eval_live_sandbox_task = _load_module("scripts", "evals", "runners", "live_sandbox_task.py")
eval_reference_text = _load_module("scripts", "evals", "judges", "reference_text.py")
eval_tool_contract = _load_module("scripts", "evals", "judges", "tool_contract.py")
eval_task_status = _load_module("scripts", "evals", "judges", "task_status.py")
eval_workspace_artifact = _load_module("scripts", "evals", "judges", "workspace_artifact.py")
eval_browser_fixtures = _load_module("scripts", "evals", "materialize_browser_fixtures.py")
eval_document_fixtures = _load_module("scripts", "evals", "materialize_document_skill_fixtures.py")
eval_benchmark_skills = _load_module("scripts", "evals", "materialize_benchmark_project_skills.py")
eval_runtime_builtin_skills = _load_module("scripts", "evals", "materialize_runtime_builtin_skills.py")
eval_serve_browser_fixtures = _load_module("scripts", "evals", "serve_browser_fixtures.py")
eval_workspace_map = _load_module("scripts", "evals", "workspace_map.py")
eval_run_live_benchmark = _load_module("scripts", "evals", "run_live_benchmark.py")
eval_run_live_pack = _load_module("scripts", "evals", "run_live_pack.py")
eval_sample_workspaces = _load_module("scripts", "evals", "materialize_sample_workspaces.py")
eval_sample_report = _load_module("scripts", "evals", "report_sample_benchmarks.py")
eval_trend_report = _load_module("scripts", "evals", "report_benchmark_trends.py")
eval_benchmark_suite = _load_module("scripts", "evals", "run_benchmark_suite.py")


def test_run_pack_writes_results_and_history(tmp_path: Path) -> None:
    repo_root = tmp_path
    script_dir = repo_root / "tools"
    script_dir.mkdir(parents=True, exist_ok=True)

    pass_script = script_dir / "pass_case.py"
    pass_script.write_text("print('ok')\n", encoding="utf-8")

    dataset_dir = repo_root / "evals" / "datasets"
    dataset_dir.mkdir(parents=True, exist_ok=True)
    dataset_path = dataset_dir / "demo.jsonl"
    dataset_path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "id": "case-pass",
                        "title": "Passes",
                        "role": "keeper",
                        "lane": "governance",
                        "summary": "pass case",
                        "cwd": ".",
                        "command": [sys.executable, str(pass_script)],
                    }
                ),
                json.dumps(
                    {
                        "id": "case-skip",
                        "title": "Skips",
                        "role": "platform",
                        "lane": "operator",
                        "summary": "skip case",
                        "cwd": ".",
                        "command": [sys.executable, str(pass_script)],
                        "required_env": ["MISSING_DEMO_ENV"],
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    pack_dir = repo_root / "evals" / "packs"
    pack_dir.mkdir(parents=True, exist_ok=True)
    pack_path = pack_dir / "demo.json"
    pack_path.write_text(
        json.dumps(
            {
                "pack_id": "demo-pack",
                "display_name": "Demo Pack",
                "description": "Demo pack",
                "dataset_path": "evals/datasets/demo.jsonl",
                "record_root": ".artifacts/evals",
            }
        ),
        encoding="utf-8",
    )

    payload = eval_run.run_pack(
        pack_path=pack_path,
        label="baseline",
        metadata={"keeper_model": "demo"},
        root=repo_root,
    )

    assert payload["summary"]["passed"] == 1
    assert payload["summary"]["skipped"] == 1
    assert payload["summary"]["failed"] == 0
    run_dir = repo_root / payload["run"]["record_root"] / payload["pack"]["pack_id"] / payload["run"]["run_id"]
    assert (run_dir / "summary.md").exists()
    history_path = repo_root / ".artifacts" / "evals" / "history" / "demo-pack.jsonl"
    history_rows = eval_common.read_history(history_path)
    assert len(history_rows) == 1
    assert history_rows[0]["counts"]["passed"] == 1


def test_run_pack_allows_case_env_to_satisfy_required_env(tmp_path: Path) -> None:
    repo_root = tmp_path
    script_dir = repo_root / "tools"
    script_dir.mkdir(parents=True, exist_ok=True)

    echo_script = script_dir / "echo_env.py"
    echo_script.write_text(
        "import os\nprint(os.environ['SERVER_URL'])\n",
        encoding="utf-8",
    )

    dataset_dir = repo_root / "evals" / "datasets"
    dataset_dir.mkdir(parents=True, exist_ok=True)
    dataset_path = dataset_dir / "env-demo.jsonl"
    dataset_path.write_text(
        json.dumps(
            {
                "id": "case-env-default",
                "title": "Uses env default",
                "role": "platform",
                "lane": "operator",
                "summary": "env default satisfies required env",
                "cwd": ".",
                "command": [sys.executable, str(echo_script)],
                "required_env": ["SERVER_URL"],
                "env": {"SERVER_URL": "http://127.0.0.1:8080"},
            }
        )
        + "\n",
        encoding="utf-8",
    )

    pack_dir = repo_root / "evals" / "packs"
    pack_dir.mkdir(parents=True, exist_ok=True)
    pack_path = pack_dir / "env-demo.json"
    pack_path.write_text(
        json.dumps(
            {
                "pack_id": "env-demo-pack",
                "display_name": "Env Demo Pack",
                "description": "Env demo pack",
                "dataset_path": "evals/datasets/env-demo.jsonl",
                "record_root": ".artifacts/evals",
            }
        ),
        encoding="utf-8",
    )

    payload = eval_run.run_pack(
        pack_path=pack_path,
        root=repo_root,
    )

    assert payload["summary"]["passed"] == 1
    assert payload["summary"]["skipped"] == 0


def test_ensure_services_ready_starts_only_missing_services(tmp_path: Path) -> None:
    backend = eval_run_live_pack.ServiceSpec(
        name="backend",
        health_url="http://127.0.0.1:8080/healthz",
        command=["backend"],
        cwd=".",
        startup_timeout_sec=5.0,
    )
    dashboard = eval_run_live_pack.ServiceSpec(
        name="dashboard",
        health_url="http://localhost:3000/dashboard-healthz",
        command=["dashboard"],
        cwd=".",
        startup_timeout_sec=5.0,
    )
    states = {
        backend.health_url: [False, True],
        dashboard.health_url: [True],
    }
    started: list[str] = []

    class FakeProcess:
        def __init__(self) -> None:
            self.pid = 12345

        def poll(self) -> None:
            return None

        def wait(self, timeout: float | None = None) -> int:
            del timeout
            return 0

    def fake_check(url: str) -> bool:
        queue = states[url]
        value = queue[0]
        if len(queue) > 1:
            queue.pop(0)
        return value

    def fake_start(spec, root: Path):
        del root
        started.append(spec.name)
        return eval_run_live_pack.ManagedService(
            spec=spec,
            process=FakeProcess(),
            log_path=tmp_path / f"{spec.name}.log",
        )

    managed = eval_run_live_pack.ensure_services_ready(
        specs=[backend, dashboard],
        root=tmp_path,
        health_check=fake_check,
        start_service=fake_start,
    )

    assert started == ["backend"]
    assert [item.spec.name for item in managed] == ["backend"]


def test_ensure_services_ready_raises_when_service_never_becomes_healthy(tmp_path: Path) -> None:
    sandbox = eval_run_live_pack.ServiceSpec(
        name="sandbox",
        health_url="http://127.0.0.1:8091/healthz",
        command=["sandbox"],
        cwd=".",
        startup_timeout_sec=0.01,
    )

    class FakeProcess:
        def __init__(self) -> None:
            self.pid = 23456

        def poll(self) -> None:
            return None

        def wait(self, timeout: float | None = None) -> int:
            del timeout
            return 0

    def fake_start(spec, root: Path):
        del root
        return eval_run_live_pack.ManagedService(
            spec=spec,
            process=FakeProcess(),
            log_path=tmp_path / f"{spec.name}.log",
        )

    with pytest.raises(RuntimeError, match="Timed out waiting for service 'sandbox'"):
        eval_run_live_pack.ensure_services_ready(
            specs=[sandbox],
            root=tmp_path,
            health_check=lambda _: False,
            start_service=fake_start,
        )


def test_ensure_services_ready_reports_readiness_and_log_hints(tmp_path: Path) -> None:
    backend = eval_run_live_pack.ServiceSpec(
        name="backend",
        health_url="http://127.0.0.1:8080/healthz",
        command=["uv", "run", "uvicorn", "hive.main:app", "--port", "8080"],
        cwd="server",
        startup_timeout_sec=5.0,
    )
    dashboard = eval_run_live_pack.ServiceSpec(
        name="dashboard",
        health_url="http://localhost:3000/dashboard-healthz",
        command=["npm", "run", "dev"],
        cwd="web",
        startup_timeout_sec=5.0,
    )
    states = {
        backend.health_url: [True],
        dashboard.health_url: [False, True],
    }
    emitted: list[str] = []

    class FakeProcess:
        def __init__(self) -> None:
            self.pid = 11111

        def poll(self) -> None:
            return None

        def wait(self, timeout: float | None = None) -> int:
            del timeout
            return 0

    def fake_check(url: str) -> bool:
        queue = states[url]
        value = queue[0]
        if len(queue) > 1:
            queue.pop(0)
        return value

    def fake_start(spec, root: Path):
        return eval_run_live_pack.ManagedService(
            spec=spec,
            process=FakeProcess(),
            log_path=root / ".artifacts" / "logs" / "eval-services" / f"{spec.name}.log",
        )

    eval_run_live_pack.ensure_services_ready(
        specs=[backend, dashboard],
        root=tmp_path,
        health_check=fake_check,
        start_service=fake_start,
        reporter=emitted.append,
    )

    assert emitted[0] == "[ready] backend: already running at http://127.0.0.1:8080/healthz"
    assert emitted[1] == "[start] dashboard: not reachable at http://localhost:3000/dashboard-healthz"
    assert "logs -> `.artifacts/logs/eval-services/dashboard.log`" in emitted[2]
    assert emitted[3] == "[ready] dashboard: healthy at http://localhost:3000/dashboard-healthz"


def test_emit_run_report_lists_started_services_and_summary(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    payload = {
        "pack": {"pack_id": "openhive-live-operator"},
        "run": {"run_id": "run-1", "record_root": ".artifacts/evals"},
        "summary": {
            "total": 3,
            "executed": 3,
            "passed": 3,
            "failed": 0,
            "skipped": 0,
            "pass_rate": 100.0,
        },
        "started_services": [
            {"name": "sandbox", "log_path": ".artifacts/logs/eval-services/sandbox.log"},
        ],
    }

    eval_run_live_pack._emit_run_report(payload=payload, root=tmp_path)

    captured = capsys.readouterr()
    assert "Started local services for this run:" in captured.out
    assert "- sandbox: .artifacts/logs/eval-services/sandbox.log" in captured.out
    assert '"passed": 3' in captured.out
    assert "Summary written to" in captured.out


def test_emit_run_report_lists_failed_case_artifacts(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    payload = {
        "pack": {"pack_id": "openhive-live-operator"},
        "run": {"run_id": "run-2", "record_root": ".artifacts/evals"},
        "summary": {
            "total": 3,
            "executed": 3,
            "passed": 2,
            "failed": 1,
            "skipped": 0,
            "pass_rate": 66.67,
        },
        "started_services": [],
        "results": [
            {
                "case_id": "live-user-flow",
                "status": "failed",
                "reason": "Expected exit code 0, got 1.",
                "stdout_path": ".artifacts/evals/live-user-flow/stdout.log",
                "stderr_path": ".artifacts/evals/live-user-flow/stderr.log",
            }
        ],
    }

    eval_run_live_pack._emit_run_report(payload=payload, root=tmp_path)

    captured = capsys.readouterr()
    assert "Failed case artifacts:" in captured.out
    assert "- live-user-flow: Expected exit code 0, got 1." in captured.out
    assert "stdout: .artifacts/evals/live-user-flow/stdout.log" in captured.out
    assert "stderr: .artifacts/evals/live-user-flow/stderr.log" in captured.out


def test_service_healthy_returns_false_on_socket_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    def _raise_timeout(request, timeout: float):
        del request, timeout
        raise TimeoutError("timed out")

    monkeypatch.setattr(eval_run_live_pack.urllib.request, "urlopen", _raise_timeout)

    assert eval_run_live_pack._service_healthy("http://127.0.0.1:8080/healthz") is False


def test_main_prints_clean_error_for_failed_preflight(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    pack_path = tmp_path / "pack.json"
    pack_path.write_text("{}", encoding="utf-8")

    def fake_run_live_pack(**kwargs):
        del kwargs
        raise RuntimeError("Timed out waiting for service 'sandbox'. See sandbox.log.")

    monkeypatch.setattr(eval_run_live_pack, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(eval_run_live_pack, "run_live_pack", fake_run_live_pack)

    exit_code = eval_run_live_pack.main(["--pack", str(pack_path)])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "[error] eval-live failed: Timed out waiting for service 'sandbox'. See sandbox.log." in captured.err


def test_run_pack_rejects_duplicate_case_ids(tmp_path: Path) -> None:
    dataset_dir = tmp_path / "evals" / "datasets"
    dataset_dir.mkdir(parents=True, exist_ok=True)
    (tmp_path / "evals" / "packs").mkdir(parents=True, exist_ok=True)

    dataset_path = dataset_dir / "duplicate.jsonl"
    row = {
        "id": "dup",
        "title": "Duplicate",
        "role": "keeper",
        "lane": "governance",
        "summary": "duplicate",
        "cwd": ".",
        "command": [sys.executable, "--version"],
    }
    dataset_path.write_text(
        json.dumps(row) + "\n" + json.dumps(row) + "\n",
        encoding="utf-8",
    )
    pack_path = tmp_path / "evals" / "packs" / "duplicate.json"
    pack_path.write_text(
        json.dumps(
            {
                "pack_id": "duplicate-pack",
                "display_name": "Duplicate Pack",
                "description": "Duplicate pack",
                "dataset_path": "evals/datasets/duplicate.jsonl",
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Duplicate case id"):
        eval_run.run_pack(pack_path=pack_path, root=tmp_path)


def test_build_history_report_renders_latest_delta(tmp_path: Path) -> None:
    record_root = tmp_path / ".artifacts" / "evals"
    history_path = record_root / "history" / "demo-pack.jsonl"
    eval_common.append_history(
        history_path,
        {
            "run_id": "run-1",
            "pack_id": "demo-pack",
            "display_name": "Demo Pack",
            "label": "baseline",
            "started_at": "2026-04-20T00:00:00+00:00",
            "finished_at": "2026-04-20T00:10:00+00:00",
            "counts": {"total": 2, "executed": 2, "passed": 1, "failed": 1, "skipped": 0, "pass_rate": 50.0},
            "rollups": {
                "by_role": [{"role": "keeper", "passed": 1, "failed": 1, "skipped": 0, "pass_rate": 50.0}],
                "by_lane": [{"lane": "governance", "passed": 1, "failed": 1, "skipped": 0, "pass_rate": 50.0}],
                "by_capability": [
                    {"capability": "decision", "passed": 1, "failed": 1, "skipped": 0, "pass_rate": 50.0}
                ],
            },
            "delta": None,
            "metadata": {"keeper_model": "demo-a"},
            "git": {"commit": "a" * 40, "branch": "main", "dirty": False},
            "run_dir": ".artifacts/evals/demo-pack/run-1",
        },
    )
    eval_common.append_history(
        history_path,
        {
            "run_id": "run-2",
            "pack_id": "demo-pack",
            "display_name": "Demo Pack",
            "label": "candidate",
            "started_at": "2026-04-21T00:00:00+00:00",
            "finished_at": "2026-04-21T00:10:00+00:00",
            "counts": {"total": 2, "executed": 2, "passed": 2, "failed": 0, "skipped": 0, "pass_rate": 100.0},
            "rollups": {
                "by_role": [{"role": "keeper", "passed": 2, "failed": 0, "skipped": 0, "pass_rate": 100.0}],
                "by_lane": [{"lane": "governance", "passed": 2, "failed": 0, "skipped": 0, "pass_rate": 100.0}],
                "by_capability": [
                    {"capability": "decision", "passed": 2, "failed": 0, "skipped": 0, "pass_rate": 100.0}
                ],
            },
            "delta": {
                "previous_run_id": "run-1",
                "pass_rate_delta": 50.0,
                "passed_delta": 1,
                "failed_delta": -1,
                "skipped_delta": 0,
            },
            "metadata": {"keeper_model": "demo-b"},
            "git": {"commit": "b" * 40, "branch": "main", "dirty": True},
            "run_dir": ".artifacts/evals/demo-pack/run-2",
        },
    )

    report = eval_report.build_history_report(
        pack_id="demo-pack",
        record_root=record_root,
        limit=5,
    )

    assert "Latest pass rate: 100.0%" in report
    assert "Pass rate delta: 50.0pp" in report
    assert "Capability Rollup" in report
    assert "| decision | 2 | 0 | 0 | 100.0% |" in report
    assert "`run-2`" in report


def test_run_external_case_executes_profile_and_judge(tmp_path: Path) -> None:
    repo_root = tmp_path
    tools_dir = repo_root / "tools"
    tools_dir.mkdir(parents=True, exist_ok=True)

    executor_script = tools_dir / "executor.py"
    executor_script.write_text(
        (
            "import argparse, json\n"
            "parser = argparse.ArgumentParser()\n"
            "parser.add_argument('--case-file', required=True)\n"
            "parser.add_argument('--output-file', required=True)\n"
            "args = parser.parse_args()\n"
            "with open(args.case_file, 'r', encoding='utf-8') as handle:\n"
            "    case = json.load(handle)\n"
            "with open(args.output_file, 'w', encoding='utf-8') as handle:\n"
            "    json.dump({'prompt': case['prompt'], 'case_id': case['benchmark_case_id']}, handle)\n"
            "print('executed')\n"
        ),
        encoding="utf-8",
    )
    judge_script = tools_dir / "judge.py"
    judge_script.write_text(
        (
            "import argparse, json\n"
            "parser = argparse.ArgumentParser()\n"
            "parser.add_argument('--output-file', required=True)\n"
            "args = parser.parse_args()\n"
            "with open(args.output_file, 'r', encoding='utf-8') as handle:\n"
            "    payload = json.load(handle)\n"
            "assert payload['case_id'] == 'gaia-1'\n"
            "print('judged')\n"
        ),
        encoding="utf-8",
    )

    case_dir = repo_root / "cases"
    case_dir.mkdir()
    case_path = case_dir / "gaia-1.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "gaia",
                "benchmark_case_id": "gaia-1",
                "title": "Question",
                "prompt": "What is 2+2?",
                "metadata": {"level": 1},
            }
        ),
        encoding="utf-8",
    )
    profile_path = repo_root / "profile.json"
    profile_path.write_text(
        json.dumps(
            {
                "mode": "subprocess",
                "cwd": ".",
                "command": [
                    sys.executable,
                    str(executor_script),
                    "--case-file",
                    "{case_file}",
                    "--output-file",
                    "{output_file}",
                ],
                "judge": {
                    "mode": "subprocess",
                    "cwd": ".",
                    "command": [
                        sys.executable,
                        str(judge_script),
                        "--output-file",
                        "{output_file}",
                    ],
                },
            }
        ),
        encoding="utf-8",
    )

    payload = eval_external_case.run_external_case(
        case_file=case_path,
        profile_path=profile_path,
        root=repo_root,
    )

    assert payload["executor"]["returncode"] == 0
    assert payload["judge"]["returncode"] == 0
    assert (repo_root / ".artifacts" / "evals" / "external_cases" / "gaia" / "gaia-1" / "output.json").exists()


def test_generate_benchmark_pack_from_gaia_source(tmp_path: Path) -> None:
    repo_root = tmp_path
    source_path = repo_root / "gaia.jsonl"
    source_path.write_text(
        json.dumps(
            {
                "task_id": "gaia-1",
                "Question": "Summarize the evidence.",
                "Final answer": "Answer",
                "Level": "1",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    profile_path = repo_root / "profile.json"
    profile_path.write_text(json.dumps({"mode": "noop"}), encoding="utf-8")

    result = eval_benchmark_pack.generate_pack(
        benchmark="gaia",
        source_path=source_path,
        output_root=repo_root / "evals" / "generated",
        profile_path=profile_path,
        pack_id="gaia-sample",
        root=repo_root,
    )

    dataset_path = result["dataset_path"]
    pack_path = result["pack_path"]
    case_dir = result["case_dir"]
    assert dataset_path.exists()
    assert pack_path.exists()
    generated_case = json.loads(next(case_dir.glob("*.json")).read_text(encoding="utf-8"))
    assert generated_case["benchmark"] == "gaia"
    assert generated_case["benchmark_case_id"] == "gaia-1"
    assert generated_case["reference_answer"] == "Answer"
    dataset_row = json.loads(dataset_path.read_text(encoding="utf-8").splitlines()[0])
    assert dataset_row["command"][:2] == ["python3", "scripts/evals/run_external_case.py"]
    assert dataset_row["role"] == "scout"


@pytest.mark.parametrize(
        ("benchmark", "source_rel", "profile_rel", "expected_count"),
    [
        (
            "gaia",
            "evals/samples/benchmark-sources/gaia-smoke.jsonl",
            "evals/profiles/gaia.local-chat.template.json",
            14,
        ),
        (
            "keeper-web",
            "evals/samples/benchmark-sources/keeper-web-smoke.jsonl",
            "evals/profiles/keeper-web.template.json",
            11,
        ),
        (
            "terminal-bench",
            "evals/samples/benchmark-sources/terminal-bench-artifact-workflows.json",
            "evals/profiles/terminal-bench.artifact-workflow.template.json",
            5,
        ),
        (
            "terminal-bench",
            "evals/samples/benchmark-sources/terminal-bench-smoke.json",
            "evals/profiles/terminal-bench.sandbox.template.json",
            6,
        ),
        (
            "swe-bench-verified",
            "evals/samples/benchmark-sources/swebench-verified-smoke.json",
            "evals/profiles/swebench-verified.sandbox.template.json",
            3,
        ),
    ],
)
def test_committed_sample_benchmark_sources_generate_packs(
    tmp_path: Path,
    benchmark: str,
    source_rel: str,
    profile_rel: str,
    expected_count: int,
) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    result = eval_benchmark_pack.generate_pack(
        benchmark=benchmark,
        source_path=repo_root / source_rel,
        output_root=tmp_path / "generated",
        profile_path=repo_root / profile_rel,
        pack_id=f"{benchmark}-sample",
        root=repo_root,
    )

    dataset_rows = [json.loads(line) for line in result["dataset_path"].read_text(encoding="utf-8").splitlines()]
    assert len(dataset_rows) == expected_count
    assert len(list(result["case_dir"].glob("*.json"))) == expected_count


def test_keeper_web_priority_sample_matches_prompt_ordering(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    result = eval_benchmark_pack.generate_pack(
        benchmark="keeper-web",
        source_path=repo_root / "evals/samples/benchmark-sources/keeper-web-smoke.jsonl",
        output_root=tmp_path / "generated",
        profile_path=repo_root / "evals/profiles/keeper-web.template.json",
        pack_id="keeper-web-sample",
        root=repo_root,
    )

    case_path = result["case_dir"] / "keeper-smoke-priority-order.json"
    case = json.loads(case_path.read_text(encoding="utf-8"))
    assert case["prompt"].endswith("SEV-1, SEV-2, SEV-3.")
    assert case["reference_answer"] == "SEV-1, SEV-2, SEV-3"
    dataset_rows = [json.loads(line) for line in result["dataset_path"].read_text(encoding="utf-8").splitlines()]
    priority_row = next(row for row in dataset_rows if row["id"] == "keeper-web-keeper-smoke-priority-order")
    assert "capability:decision" in priority_row["tags"]


def test_keeper_web_harder_samples_include_memory_and_decision_tags(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    result = eval_benchmark_pack.generate_pack(
        benchmark="keeper-web",
        source_path=repo_root / "evals/samples/benchmark-sources/keeper-web-smoke.jsonl",
        output_root=tmp_path / "generated",
        profile_path=repo_root / "evals/profiles/keeper-web.template.json",
        pack_id="keeper-web-sample",
        root=repo_root,
    )

    mixed_case = json.loads((result["case_dir"] / "keeper-smoke-memory-decision-hold.json").read_text(encoding="utf-8"))
    dataset_rows = [json.loads(line) for line in result["dataset_path"].read_text(encoding="utf-8").splitlines()]
    mixed_row = next(row for row in dataset_rows if row["id"] == "keeper-web-keeper-smoke-memory-decision-hold")
    assert mixed_case["capabilities"] == ["memory", "decision"]
    assert "capability:memory" in mixed_row["tags"]
    assert "capability:decision" in mixed_row["tags"]
    latest_owner_case = json.loads(
        (result["case_dir"] / "keeper-smoke-memory-latest-owner.json").read_text(encoding="utf-8")
    )
    assert latest_owner_case["reference_answer"] == "Priya"
    assert len(latest_owner_case["source_record"]["conversation"]) == 5


def test_gaia_smoke_samples_cover_multi_sender_room_state(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    result = eval_benchmark_pack.generate_pack(
        benchmark="gaia",
        source_path=repo_root / "evals/samples/benchmark-sources/gaia-smoke.jsonl",
        output_root=tmp_path / "generated",
        profile_path=repo_root / "evals/profiles/gaia.local-chat.template.json",
        pack_id="gaia-sample",
        root=repo_root,
    )

    owner_case = json.loads((result["case_dir"] / "gaia-smoke-room-owner.json").read_text(encoding="utf-8"))
    status_case = json.loads((result["case_dir"] / "gaia-smoke-status-override.json").read_text(encoding="utf-8"))
    decision_case = json.loads(
        (result["case_dir"] / "gaia-smoke-team-rollout-decision.json").read_text(encoding="utf-8")
    )
    combined_case = json.loads((result["case_dir"] / "gaia-smoke-room-window-owner.json").read_text(encoding="utf-8"))
    insufficient_case = json.loads(
        (result["case_dir"] / "gaia-smoke-team-rollout-insufficient.json").read_text(encoding="utf-8")
    )
    assert owner_case["reference_answer"] == "Elena"
    assert owner_case["capabilities"] == ["coordination"]
    assert owner_case["source_record"]["conversation"][0]["sender_name"] == "Alice"
    assert owner_case["source_record"]["conversation"][1]["sender_name"] == "Bob"
    assert status_case["reference_answer"] == "green"
    assert status_case["capabilities"] == ["coordination"]
    assert len(status_case["source_record"]["conversation"]) == 3
    assert decision_case["capabilities"] == ["coordination", "decision"]
    assert len(decision_case["source_record"]["conversation"]) == 4
    assert combined_case["reference_answer"] == "Jules, 18:45"
    assert combined_case["capabilities"] == ["coordination", "memory"]
    assert insufficient_case["reference_answer"] == "insufficient"
    assert insufficient_case["capabilities"] == ["coordination", "decision"]


def test_gaia_memory_probe_samples_cover_overrides(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    result = eval_benchmark_pack.generate_pack(
        benchmark="gaia",
        source_path=repo_root / "evals/samples/benchmark-sources/gaia-memory-probes.jsonl",
        output_root=tmp_path / "generated",
        profile_path=repo_root / "evals/profiles/gaia.local-chat.template.json",
        pack_id="gaia-probe-sample",
        root=repo_root,
    )

    override_case = json.loads((result["case_dir"] / "gaia-probe-memory-override.json").read_text(encoding="utf-8"))
    cross_speaker_case = json.loads(
        (result["case_dir"] / "gaia-probe-memory-cross-speaker-override.json").read_text(encoding="utf-8")
    )
    unknown_case = json.loads(
        (result["case_dir"] / "gaia-probe-memory-unassigned-owner.json").read_text(encoding="utf-8")
    )
    assert override_case["reference_answer"] == "Theo ready"
    assert override_case["capabilities"] == ["memory"]
    assert len(override_case["source_record"]["conversation"]) == 3
    assert cross_speaker_case["capabilities"] == ["memory", "coordination"]
    assert len(cross_speaker_case["source_record"]["conversation"]) == 3
    assert unknown_case["reference_answer"] == "unassigned"
    assert unknown_case["capabilities"] == ["memory", "coordination"]
    window_override_case = json.loads(
        (result["case_dir"] / "gaia-probe-memory-window-override.json").read_text(encoding="utf-8")
    )
    assert window_override_case["reference_answer"] == "19:15 UTC confirmed"


def test_tool_use_samples_preserve_tool_contracts(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    gaia_result = eval_benchmark_pack.generate_pack(
        benchmark="gaia",
        source_path=repo_root / "evals/samples/benchmark-sources/gaia-tool-use.jsonl",
        output_root=tmp_path / "generated",
        profile_path=repo_root / "evals/profiles/gaia.local-chat.tool-contract.template.json",
        pack_id="gaia-tool-use-sample",
        root=repo_root,
    )
    keeper_result = eval_benchmark_pack.generate_pack(
        benchmark="keeper-web",
        source_path=repo_root / "evals/samples/benchmark-sources/keeper-web-tool-use.jsonl",
        output_root=tmp_path / "generated",
        profile_path=repo_root / "evals/profiles/keeper-web.tool-contract.template.json",
        pack_id="keeper-tool-use-sample",
        root=repo_root,
    )

    scout_case = json.loads(
        (gaia_result["case_dir"] / "gaia-tooluse-inventory-scan.json").read_text(encoding="utf-8")
    )
    scout_chain_case = json.loads(
        (gaia_result["case_dir"] / "gaia-tooluse-skill-compare-chain.json").read_text(encoding="utf-8")
    )
    scout_signal_chain_case = json.loads(
        (gaia_result["case_dir"] / "gaia-tooluse-inventory-skill-signal-chain.json").read_text(encoding="utf-8")
    )
    scout_html_pptx_case = json.loads(
        (gaia_result["case_dir"] / "gaia-tooluse-builtin-html-pptx-chain.json").read_text(encoding="utf-8")
    )
    scout_search_signal_case = json.loads(
        (gaia_result["case_dir"] / "gaia-tooluse-builtin-search-signal-chain.json").read_text(encoding="utf-8")
    )
    keeper_case = json.loads(
        (keeper_result["case_dir"] / "keeper-tooluse-query-double-audit.json").read_text(encoding="utf-8")
    )
    keeper_command_skill_case = json.loads(
        (keeper_result["case_dir"] / "keeper-tooluse-command-skill-chain.json").read_text(encoding="utf-8")
    )
    keeper_query_command_skill_case = json.loads(
        (keeper_result["case_dir"] / "keeper-tooluse-query-command-skill-chain.json").read_text(encoding="utf-8")
    )
    keeper_builtin_html_case = json.loads(
        (keeper_result["case_dir"] / "keeper-tooluse-builtin-html-reader-chain.json").read_text(encoding="utf-8")
    )
    keeper_builtin_search_pptx_case = json.loads(
        (keeper_result["case_dir"] / "keeper-tooluse-builtin-search-pptx-chain.json").read_text(encoding="utf-8")
    )
    keeper_sandbox_pptx_case = json.loads(
        (keeper_result["case_dir"] / "keeper-tooluse-sandbox-pptx-review.json").read_text(encoding="utf-8")
    )
    keeper_chain_case = json.loads(
        (keeper_result["case_dir"] / "keeper-tooluse-inventory-memory-chain.json").read_text(encoding="utf-8")
    )

    assert scout_case["tool_contract"]["expected_tools"] == ["list_assigned_skills"]
    assert scout_chain_case["tool_contract"]["required_tool_invocations"]["run_skill"] == 2
    assert scout_chain_case["source_record"]["scout_installed_skills"][1]["name"] == "benchmark-matrix-reader-scout"
    assert scout_signal_chain_case["tool_contract"]["required_tool_invocations"]["record_signal"] == 1
    assert scout_signal_chain_case["tool_contract"]["required_tool_invocations"]["run_skill"] == 2
    assert scout_html_pptx_case["tool_contract"]["required_tool_invocations"]["run_skill"] == 3
    assert scout_html_pptx_case["source_record"]["scout_installed_skills"][0]["source"] == "builtin"
    assert scout_search_signal_case["tool_contract"]["required_tool_invocations"]["record_signal"] == 1
    assert scout_search_signal_case["source_record"]["scout_installed_skills"][0]["name"] == "workspace-search-basic"
    assert keeper_case["tool_contract"]["required_tool_invocations"]["query_data"] == 2
    assert keeper_command_skill_case["tool_contract"]["required_tool_invocations"]["run_project_command"] == 2
    assert keeper_query_command_skill_case["tool_contract"]["required_tool_invocations"]["query_data"] == 1
    assert keeper_query_command_skill_case["tool_contract"]["required_tool_invocations"]["run_keeper_skill"] == 1
    assert keeper_builtin_html_case["tool_contract"]["required_tool_invocations"]["install_keeper_skill"] == 1
    assert keeper_builtin_html_case["tool_contract"]["required_tool_invocations"]["run_keeper_skill"] == 1
    assert keeper_builtin_search_pptx_case["tool_contract"]["required_tool_invocations"]["install_keeper_skill"] == 2
    assert keeper_builtin_search_pptx_case["tool_contract"]["required_tool_invocations"]["run_keeper_skill"] == 2
    assert keeper_sandbox_pptx_case["tool_contract"]["required_tool_invocations"]["start_dev_task"] == 1
    assert keeper_sandbox_pptx_case["tool_contract"]["max_tool_invocations"] == {
        "start_dev_task": 3,
        "get_dev_task_status": 3,
        "discover_capabilities": 1,
    }
    assert keeper_sandbox_pptx_case["dev_task_contract"]["expected_status"] == "awaiting_approval"
    assert keeper_sandbox_pptx_case["dev_task_contract"]["required_target_paths"] == [
        "scripts/build_launch_deck.py",
        "deliverables/launch-review.pptx"
    ]
    assert keeper_sandbox_pptx_case["dev_task_contract"]["required_acceptance_criteria"] == [
        "python3 scripts/validate_launch_deck.py exits 0.",
        "deliverables/launch-review.pptx exists and contains the expected slide text.",
    ]
    assert (
        keeper_sandbox_pptx_case["dev_task_contract"]["json_files"]["sources/deck-input.json"]["decision"]
        == "Ship the beta"
    )
    sandbox_start_prompt = keeper_sandbox_pptx_case["source_record"]["conversation"][0]["content_text"]
    sandbox_wait_prompt = keeper_sandbox_pptx_case["source_record"]["conversation"][1]["content_text"]
    assert "Fix scripts/build_launch_deck.py and generate deliverables/launch-review.pptx" in sandbox_start_prompt
    assert "Call start_dev_task exactly once" in sandbox_start_prompt
    assert "Use the task_id from the successful start_dev_task call" in sandbox_wait_prompt
    assert "wait_for_status=awaiting_approval" in sandbox_wait_prompt
    assert (
        keeper_chain_case["tool_contract"]["expected_tools"]
        == ["list_assigned_skills", "recall_memory"]
    )


def test_materialize_document_skill_fixtures_writes_document_html_pptx_and_search_files(tmp_path: Path) -> None:
    result = eval_document_fixtures.materialize_document_skill_fixtures(
        output_root=tmp_path / "skill-fixtures",
    )

    files = result["files"]
    assert isinstance(files, dict)
    docx_path = Path(str(files["docx"]))
    xlsx_path = Path(str(files["xlsx"]))
    pdf_path = Path(str(files["pdf"]))
    html_path = Path(str(files["html"]))
    pptx_path = Path(str(files["pptx"]))
    search_corpus_root = Path(str(files["search_corpus"]))
    assert docx_path.exists()
    assert xlsx_path.exists()
    assert pdf_path.exists()
    assert html_path.exists()
    assert pptx_path.exists()
    assert search_corpus_root.is_dir()
    assert docx_path.suffix == ".docx"
    assert xlsx_path.suffix == ".xlsx"
    assert pdf_path.read_bytes().startswith(b"%PDF-1.4")
    assert "Launch Console" in html_path.read_text(encoding="utf-8")
    assert pptx_path.suffix == ".pptx"
    assert (search_corpus_root / "alerts" / "primary.txt").exists()


def test_materialize_browser_fixtures_writes_fixture_app_files(tmp_path: Path) -> None:
    result = eval_browser_fixtures.materialize_browser_fixtures(
        output_root=tmp_path / "browser-fixtures",
    )

    index_path = Path(str(result["index_html"]))
    review_path = Path(str(result["review_html"]))
    app_js_path = Path(str(result["app_js"]))

    assert index_path.exists()
    assert review_path.exists()
    assert app_js_path.exists()
    assert "Begin review" in index_path.read_text(encoding="utf-8")
    assert "Reveal approval phrase" in review_path.read_text(encoding="utf-8")
    assert "GOVERNED" in app_js_path.read_text(encoding="utf-8")


def test_start_browser_fixture_server_builds_http_server_with_fixture_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    materialized = eval_browser_fixtures.materialize_browser_fixtures(
        output_root=tmp_path / "browser-fixtures",
    )
    app_root = Path(str(materialized["app_root"]))

    class _FakeServer:
        def __init__(self, server_address, handler) -> None:
            self.server_address = server_address
            self.handler = handler
            self.serve_forever = lambda: None

    monkeypatch.setattr(eval_serve_browser_fixtures, "ThreadingHTTPServer", _FakeServer)

    server, thread = eval_serve_browser_fixtures.start_browser_fixture_server(root=app_root, port=8765)

    assert server.server_address == ("127.0.0.1", 8765)
    assert thread.daemon is True
    assert thread.is_alive() is False


def test_materialize_runtime_builtin_skills_copies_benchmark_handlers(tmp_path: Path) -> None:
    source_root = tmp_path / "server-skills"
    (source_root / "_shared").mkdir(parents=True, exist_ok=True)
    (source_root / "_shared" / "document_readers.py").write_text("# shared\n", encoding="utf-8")
    for skill_name in (
        "document-reader-docx",
        "document-reader-html",
        "document-reader-pdf",
        "document-reader-pptx",
        "document-reader-xlsx",
        "workspace-search-basic",
    ):
        skill_root = source_root / "handlers" / skill_name
        (skill_root / "scripts").mkdir(parents=True, exist_ok=True)
        (skill_root / "SKILL.md").write_text(f"---\nname: {skill_name}\nversion: 1.0.0\n---\n", encoding="utf-8")
        (skill_root / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")

    result = eval_runtime_builtin_skills.materialize_runtime_builtin_skills(
        source_root=source_root,
        output_root=tmp_path / ".runtime" / "skills",
    )

    copied_root = Path(str(result["output_root"]))
    assert (copied_root / "_shared" / "document_readers.py").exists()
    assert (copied_root / "handlers" / "document-reader-html" / "SKILL.md").exists()
    assert (copied_root / "handlers" / "document-reader-pptx" / "scripts" / "run.py").exists()
    assert (copied_root / "handlers" / "workspace-search-basic" / "SKILL.md").exists()
    assert Path(str(result["manifest_path"])).exists()


def test_materialize_sample_workspaces_recreates_clean_git_repos(tmp_path: Path) -> None:
    seed_root = tmp_path / "seeds"
    (seed_root / "sample-one").mkdir(parents=True, exist_ok=True)
    (seed_root / "sample-one" / "tracked.txt").write_text("before\n", encoding="utf-8")
    output_root = tmp_path / "out"

    first = eval_sample_workspaces.materialize_sample_workspaces(
        seed_root=seed_root,
        output_root=output_root,
    )

    workspace_dir = Path(first["workspace_root"]) / "sample-one"
    assert (workspace_dir / ".git").exists()
    assert (workspace_dir / "tracked.txt").read_text(encoding="utf-8") == "before\n"

    (workspace_dir / "tracked.txt").write_text("mutated\n", encoding="utf-8")
    second = eval_sample_workspaces.materialize_sample_workspaces(
        seed_root=seed_root,
        output_root=output_root,
    )

    assert second["workspace_count"] == 1
    assert (workspace_dir / "tracked.txt").read_text(encoding="utf-8") == "before\n"
    manifest = json.loads((output_root / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["workspace_count"] == 1
    workspace_map = json.loads((output_root / "workspace-map.json").read_text(encoding="utf-8"))
    assert workspace_map["repos"]["openhive/sample-one"]["upload_workspace_archive"] is True


def test_terminal_bench_artifact_source_includes_pptx_generation_case() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    source_path = repo_root / "evals" / "samples" / "benchmark-sources" / "terminal-bench-artifact-workflows.json"
    rows = json.loads(source_path.read_text(encoding="utf-8"))

    pptx_case = next(row for row in rows if row["instance_id"] == "sample-terminal-artifact-pptx")
    assert pptx_case["repo"] == "openhive/sample-terminal-artifact-pptx"
    assert "pptx_generation" in pptx_case["capabilities"]
    assert pptx_case["artifact_expectations"]["required_files"] == ["deliverables/launch-review.pptx"]
    assert pptx_case["artifact_expectations"]["command_checks"] == [
        {
            "command": ["python3", "scripts/validate_launch_deck.py"],
            "expected_returncode": 0,
            "stdout_contains": "VALID",
        }
    ]
    assert (
        repo_root
        / "evals"
        / "samples"
        / "workspace-seeds"
        / "sample-terminal-artifact-pptx"
        / "scripts"
        / "validate_launch_deck.py"
    ).exists()


def test_keeper_web_exact_tool_contract_profile_uses_exact_mode() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    profile = json.loads(
        (repo_root / "evals" / "profiles" / "keeper-web.tool-contract.exact.template.json").read_text(
            encoding="utf-8"
        )
    )

    judge = profile["judge"]
    assert judge["command"][-1] == "exact"


def test_gaia_exact_tool_contract_profile_uses_exact_mode() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    profile = json.loads(
        (
            repo_root / "evals" / "profiles" / "gaia.local-chat.tool-contract.exact.template.json"
        ).read_text(encoding="utf-8")
    )

    judge = profile["judge"]
    assert judge["command"][-1] == "exact"


def test_keeper_browser_benchmark_source_requires_real_browser_tool_sequence() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    rows = [
        json.loads(line)
        for line in (
            repo_root / "evals" / "samples" / "benchmark-sources" / "keeper-web-browser-tool-use.jsonl"
        ).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    assert len(rows) == 1
    browser_case = rows[0]

    assert browser_case["task_id"] == "keeper-browser-tooluse-governed-review"
    assert browser_case["Final answer"] == "GOVERNED-BROWSER-DELTA"
    assert browser_case["tool_contract"]["expected_tools"] == [
        "browser_open_session",
        "browser_snapshot",
        "browser_interact",
        "browser_wait_for",
        "browser_close_session",
    ]
    assert browser_case["tool_contract"]["required_tool_invocations"] == {
        "browser_open_session": 1,
        "browser_snapshot": 3,
        "browser_interact": 2,
        "browser_wait_for": 2,
        "browser_close_session": 1,
    }
    assert browser_case["tool_contract"]["required_run_events"] == [
        {
            "event_type": "browser_tool_action",
            "payload": {
                "action": "browser_open_session",
                "origin": "http://127.0.0.1:8765",
                "success": True,
            },
        },
        {
            "event_type": "browser_tool_action",
            "payload": {
                "action": "browser_close_session",
                "success": True,
            },
        },
    ]
    assert "fixture_id=benchmark-browser-review" in browser_case["Question"]
    assert "Do not answer from memory" in browser_case["Question"]
    assert "The browser tools are already available to this Keeper session" in browser_case["Question"]


def test_gaia_live_search_benchmark_source_requires_search_live_tool() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    rows = [
        json.loads(line)
        for line in (
            repo_root / "evals" / "samples" / "benchmark-sources" / "gaia-live-search-tool-use.jsonl"
        ).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    assert len(rows) == 1
    search_case = rows[0]

    assert search_case["task_id"] == "gaia-live-search-tooluse-fixture-token"
    assert search_case["Final answer"] == "SEARCH-LIVE-FIXTURE-OMEGA"
    assert search_case["tool_contract"]["expected_tools"] == ["search_live"]
    assert search_case["tool_contract"]["required_tool_invocations"] == {"search_live": 1}
    assert search_case["tool_contract"]["required_run_events"] == [
        {
            "event_type": "search_tool_action",
            "payload": {
                "provider": "fixture",
                "query": "openhive fixture search proof token",
                "result_count": 1,
                "success": True,
            },
        }
    ]
    assert "search_live tool is already available" in search_case["Question"]
    assert "workspace search" in search_case["Question"]


def test_gaia_live_search_provider_benchmark_source_requires_tavily_audit_event() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    rows = [
        json.loads(line)
        for line in (
            repo_root / "evals" / "samples" / "benchmark-sources" / "gaia-live-search-provider-proof.jsonl"
        ).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    assert len(rows) == 1
    search_case = rows[0]

    assert search_case["task_id"] == "gaia-live-search-provider-proof-domain"
    assert search_case["Final answer"] == "docs.tavily.com"
    assert search_case["tool_contract"]["expected_tools"] == ["search_live"]
    assert search_case["tool_contract"]["required_tool_invocations"] == {"search_live": 1}
    assert search_case["tool_contract"]["required_run_events"] == [
        {
            "event_type": "search_tool_action",
            "payload": {
                "provider": "tavily",
                "query": "site:docs.tavily.com Tavily Docs usage",
                "result_count": 1,
                "success": True,
            },
        }
    ]
    assert "search_live tool is already available" in search_case["Question"]
    assert "workspace search" in search_case["Question"]


def test_keeper_sandbox_pptx_benchmark_source_matches_workspace_seed() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    benchmark_rows = [
        json.loads(line)
        for line in (repo_root / "evals" / "samples" / "benchmark-sources" / "keeper-web-tool-use.jsonl").read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]
    benchmark_case = next(row for row in benchmark_rows if row["task_id"] == "keeper-tooluse-sandbox-pptx-review")
    seed_payload = json.loads(
        (
            repo_root
            / "evals"
            / "samples"
            / "workspace-seeds"
            / "sample-terminal-artifact-pptx"
            / "sources"
            / "deck-input.json"
        ).read_text(encoding="utf-8")
    )

    expected_lines = benchmark_case["dev_task_contract"]["pptx_expectations"]["deliverables/launch-review.pptx"]
    assert f"Next step: {seed_payload['decision']}" in expected_lines


def test_sample_benchmark_report_summarizes_latest_pack_runs(tmp_path: Path) -> None:
    history_dir = tmp_path / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    rows = {
        "gaia-smoke-samples": {
            "pack_id": "gaia-smoke-samples",
            "display_name": "gaia benchmark pack",
            "run_id": "run-gaia",
            "label": "samples",
            "finished_at": "2026-04-22T00:00:01+00:00",
            "counts": {"total": 3, "passed": 3, "failed": 0, "skipped": 0, "pass_rate": 100.0},
            "git": {"commit": "abcdef1234567890"},
            "rollups": {
                "by_capability": [
                    {"capability": "extraction", "passed": 2, "failed": 0, "skipped": 0, "pass_rate": 100.0}
                ],
                "slowest_cases": [{"case_id": "gaia-case", "duration_sec": 1.5, "status": "passed"}],
            },
        },
        "terminal-bench-smoke-samples": {
            "pack_id": "terminal-bench-smoke-samples",
            "display_name": "terminal-bench benchmark pack",
            "run_id": "run-terminal",
            "label": "samples",
            "finished_at": "2026-04-22T00:00:02+00:00",
            "counts": {"total": 3, "passed": 2, "failed": 1, "skipped": 0, "pass_rate": 66.67},
            "git": {"commit": "1234567890abcdef"},
            "delta": {
                "previous_run_id": "prev-terminal",
                "pass_rate_delta": 66.67,
                "passed_delta": 2,
                "failed_delta": -1,
                "skipped_delta": 0,
            },
            "rollups": {
                "by_capability": [
                    {"capability": "decision", "passed": 2, "failed": 1, "skipped": 0, "pass_rate": 66.67}
                ],
                "slowest_cases": [{"case_id": "terminal-case", "duration_sec": 4.0, "status": "passed"}],
            },
        },
        "keeper-web-smoke-samples": {
            "pack_id": "keeper-web-smoke-samples",
            "display_name": "keeper-web benchmark pack",
            "run_id": "run-keeper",
            "label": "samples",
            "finished_at": "2026-04-22T00:00:02.500000+00:00",
            "counts": {"total": 2, "passed": 2, "failed": 0, "skipped": 0, "pass_rate": 100.0},
            "git": {"commit": "cafebabedeadbeef"},
            "rollups": {
                "by_capability": [{"capability": "memory", "passed": 2, "failed": 0, "skipped": 0, "pass_rate": 100.0}],
                "slowest_cases": [{"case_id": "keeper-case", "duration_sec": 2.0, "status": "passed"}],
            },
        },
        "gaia-memory-probes": {
            "pack_id": "gaia-memory-probes",
            "display_name": "gaia memory probes",
            "run_id": "run-probes",
            "label": "probes",
            "finished_at": "2026-04-22T00:00:03+00:00",
            "counts": {"total": 2, "passed": 0, "failed": 2, "skipped": 0, "pass_rate": 0.0},
            "git": {"commit": "feedface12345678"},
        },
    }
    for pack_id, payload in rows.items():
        (history_dir / f"{pack_id}.jsonl").write_text(json.dumps(payload) + "\n", encoding="utf-8")

    report = eval_sample_report.build_sample_benchmark_report(
        pack_ids=["gaia-smoke-samples", "keeper-web-smoke-samples", "terminal-bench-smoke-samples", "missing-pack"],
        probe_pack_ids=["gaia-memory-probes"],
        record_root=tmp_path,
    )

    assert "Aggregate pass rate: 87.5%" in report
    assert "`gaia-smoke-samples`" in report
    assert "`keeper-web-smoke-samples`" in report
    assert "`terminal-bench-smoke-samples`" in report
    assert "terminal-case" in report
    assert "Capability Snapshot" in report
    assert "decision" in report
    assert "Probe packs are tracked separately" in report


def test_sample_benchmark_report_defaults_include_artifact_workflow_slice() -> None:
    assert "terminal-bench-artifact-workflow-samples" in eval_sample_report.DEFAULT_PACK_IDS


def test_benchmark_trend_report_defaults_include_dogfooding_core() -> None:
    assert "openhive-dogfooding-core" in eval_trend_report.DEFAULT_PACK_IDS
    assert "openhive-customer-delivery-risk" in eval_trend_report.DEFAULT_PACK_IDS


def test_benchmark_trend_report_summarizes_recent_history(tmp_path: Path) -> None:
    history_dir = tmp_path / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    openhive_rows = [
        {
            "run_id": "scenario-1",
            "pack_id": "openhive-agent-scenarios",
            "display_name": "OpenHive Agent Scenario Eval",
            "label": "baseline",
            "finished_at": "2026-04-20T00:00:00+00:00",
            "counts": {"total": 6, "passed": 5, "failed": 1, "skipped": 0, "pass_rate": 83.33},
            "git": {"commit": "a" * 40},
            "rollups": {
                "by_capability": [
                    {"capability": "decision", "passed": 5, "failed": 1, "skipped": 0, "pass_rate": 83.33}
                ]
            },
        },
        {
            "run_id": "scenario-2",
            "pack_id": "openhive-agent-scenarios",
            "display_name": "OpenHive Agent Scenario Eval",
            "label": "candidate",
            "finished_at": "2026-04-21T00:00:00+00:00",
            "counts": {"total": 6, "passed": 6, "failed": 0, "skipped": 0, "pass_rate": 100.0},
            "delta": {
                "previous_run_id": "scenario-1",
                "pass_rate_delta": 16.67,
                "passed_delta": 1,
                "failed_delta": -1,
                "skipped_delta": 0,
            },
            "git": {"commit": "b" * 40},
            "rollups": {
                "by_capability": [
                    {"capability": "decision", "passed": 6, "failed": 0, "skipped": 0, "pass_rate": 100.0}
                ]
            },
        },
    ]
    dogfooding_rows = [
        {
            "run_id": "dogfood-1",
            "pack_id": "openhive-dogfooding-core",
            "display_name": "OpenHive Dogfooding Core",
            "label": "baseline",
            "finished_at": "2026-04-21T00:02:00+00:00",
            "counts": {"total": 4, "passed": 4, "failed": 0, "skipped": 0, "pass_rate": 100.0},
            "git": {"commit": "d" * 40},
            "rollups": {
                "by_capability": [
                    {"capability": "coordination", "passed": 4, "failed": 0, "skipped": 0, "pass_rate": 100.0}
                ]
            },
        }
    ]
    gaia_probe_rows = [
        {
            "run_id": "probe-1",
            "pack_id": "gaia-memory-probes",
            "display_name": "GAIA Memory Probes",
            "label": "probes",
            "finished_at": "2026-04-21T00:05:00+00:00",
            "counts": {"total": 2, "passed": 0, "failed": 2, "skipped": 0, "pass_rate": 0.0},
            "git": {"commit": "c" * 40},
            "rollups": {
                "by_capability": [
                    {"capability": "memory", "passed": 0, "failed": 2, "skipped": 0, "pass_rate": 0.0}
                ]
            },
        }
    ]
    (history_dir / "openhive-agent-scenarios.jsonl").write_text(
        "\n".join(json.dumps(row) for row in openhive_rows) + "\n",
        encoding="utf-8",
    )
    (history_dir / "openhive-dogfooding-core.jsonl").write_text(
        "\n".join(json.dumps(row) for row in dogfooding_rows) + "\n",
        encoding="utf-8",
    )
    (history_dir / "gaia-memory-probes.jsonl").write_text(
        "\n".join(json.dumps(row) for row in gaia_probe_rows) + "\n",
        encoding="utf-8",
    )

    report = eval_trend_report.build_benchmark_trend_report(
        pack_ids=["openhive-agent-scenarios", "openhive-dogfooding-core"],
        probe_pack_ids=["gaia-memory-probes"],
        record_root=tmp_path,
        limit=5,
    )

    assert "Stable packs requested: 2" in report
    assert "Stable aggregate pass rate: 100.0%" in report
    assert "`openhive-agent-scenarios`" in report
    assert "`openhive-dogfooding-core`" in report
    assert "16.67pp" in report
    assert "Stable Capability Snapshot" in report
    assert "Capability snapshot: decision 100.0%" in report
    assert "coordination 100.0%" in report
    assert "Probe packs stay separate from the stable aggregate" in report
    assert "`scenario-2`" in report


def test_generate_benchmark_pack_main_defaults_output_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    source_path = tmp_path / "gaia.jsonl"
    profile_path = tmp_path / "profile.json"
    source_path.write_text("", encoding="utf-8")
    profile_path.write_text("{}", encoding="utf-8")
    captured: dict[str, object] = {}

    def _fake_generate_pack(**kwargs: object) -> dict[str, Path]:
        captured.update(kwargs)
        return {
            "dataset_path": Path(".artifacts/evals/generated/datasets/demo.jsonl"),
            "pack_path": Path(".artifacts/evals/generated/packs/demo.json"),
            "case_dir": Path(".artifacts/evals/generated/cases/demo"),
        }

    monkeypatch.setattr(eval_benchmark_pack, "generate_pack", _fake_generate_pack)

    result = eval_benchmark_pack.main(
        [
            "--benchmark",
            "gaia",
            "--source",
            str(source_path),
            "--profile",
            str(profile_path),
        ]
    )

    assert result == 0
    assert captured["output_root"] == eval_common.repo_root() / ".artifacts" / "evals" / "generated"


def test_live_api_expect_helpers_validate_shapes() -> None:
    response = eval_live_api.LiveResponse(status=200, body={"ok": True}, cookie="session=1")
    assert eval_live_api.expect_success(response, context="ok")["ok"] is True

    list_response = eval_live_api.LiveResponse(status=200, body=[{"id": "row"}])
    assert eval_live_api.expect_list(list_response, context="rows")[0]["id"] == "row"


def test_live_api_request_json_with_retry_retries_rate_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = iter(
        [
            eval_live_api.LiveResponse(status=429, body={"detail": "wait"}, retry_after_sec=0.25),
            eval_live_api.LiveResponse(status=200, body={"ok": True}),
        ]
    )
    sleep_calls: list[float] = []

    class FakeClient:
        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del method, path, payload, include_cookie
            return next(responses)

    monkeypatch.setattr(eval_live_api.time, "sleep", sleep_calls.append)

    response = eval_live_api.request_json_with_retry(
        FakeClient(),
        "POST",
        "/api/projects/proj/dev-tasks",
        payload={"prompt": "retry"},
        context="create dev task",
    )

    assert response.status == 200
    assert sleep_calls == [0.25]


def test_live_local_chat_runner_uses_room_create_and_message_post(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "gaia",
                "benchmark_case_id": "gaia-1",
                "prompt": "Summarize the update.",
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"

    class FakeClient:
        def __init__(self, **_: object) -> None:
            self.calls: list[tuple[str, str, dict[str, object] | None]] = []

        def login(self) -> dict[str, object]:
            self.calls.append(("LOGIN", "/api/auth/login", None))
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del include_cookie
            self.calls.append((method, path, payload))
            if path.endswith("/local-chat/rooms"):
                return eval_live_api.LiveResponse(
                    status=201,
                    body={"room_id": "room-1"},
                )
            return eval_live_api.LiveResponse(
                status=200,
                body={
                    "room_id": "room-1",
                    "transcript_session_id": "sess-1",
                    "message_count": 2,
                    "messages": [
                        {"role": "user", "content_text": "Summarize the update."},
                        {"role": "assistant", "content_text": "The update is green."},
                    ],
                },
            )

    monkeypatch.setattr(eval_live_local_chat, "LiveApiClient", FakeClient)
    payload = eval_live_local_chat.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        room_id=None,
        room_name="Bench Room",
        sender_id="runner",
        sender_name="Runner",
        timeout_sec=5.0,
    )

    assert payload["room_id"] == "room-1"
    assert payload["latest_reply"]["content_text"] == "The update is green."
    assert output_path.exists()


def test_live_local_chat_runner_supports_multi_turn_conversation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "gaia",
                "benchmark_case_id": "gaia-memory-1",
                "prompt": "fallback prompt",
                "source_record": {
                    "conversation": [
                        "Please remember the codename BLUE-COMET.",
                        "What is the codename? Reply with only the codename.",
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"

    class FakeClient:
        def __init__(self, **_: object) -> None:
            self.calls: list[tuple[str, str, dict[str, object] | None]] = []
            self.turn = 0

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del include_cookie
            self.calls.append((method, path, payload))
            if path.endswith("/local-chat/rooms"):
                return eval_live_api.LiveResponse(status=201, body={"room_id": "room-1"})
            self.turn += 1
            messages = [{"role": "user", "content_text": str(payload["content_text"])}]
            if self.turn == 1:
                messages.append({"role": "assistant", "content_text": "Stored."})
            else:
                messages.append({"role": "assistant", "content_text": "BLUE-COMET"})
            return eval_live_api.LiveResponse(
                status=200,
                body={
                    "room_id": "room-1",
                    "transcript_session_id": "sess-1",
                    "message_count": len(messages),
                    "messages": messages,
                },
            )

    monkeypatch.setattr(eval_live_local_chat, "LiveApiClient", FakeClient)
    payload = eval_live_local_chat.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        room_id=None,
        room_name="Bench Room",
        sender_id="runner",
        sender_name="Runner",
        timeout_sec=5.0,
    )

    assert payload["latest_reply"]["content_text"] == "BLUE-COMET"
    assert len(payload["conversation_turns"]) == 2
    assert (
        payload["conversation_turns"][-1]["request"]["content_text"]
        == "What is the codename? Reply with only the codename."
    )


def test_live_local_chat_runner_uses_case_timeout_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "gaia",
                "benchmark_case_id": "gaia-timeout-1",
                "prompt": "Reply with only ok.",
                "timeout_sec": 60,
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    observed: dict[str, object] = {}

    class FakeClient:
        def __init__(self, **kwargs: object) -> None:
            observed["timeout_sec"] = kwargs["timeout_sec"]

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del method, include_cookie
            if path.endswith("/local-chat/rooms"):
                return eval_live_api.LiveResponse(status=201, body={"room_id": "room-1"})
            return eval_live_api.LiveResponse(
                status=200,
                body={
                    "room_id": "room-1",
                    "transcript_session_id": "sess-1",
                    "message_count": 2,
                    "messages": [
                        {"role": "user", "content_text": str(payload["content_text"])},
                        {"role": "assistant", "content_text": "ok"},
                    ],
                },
            )

    monkeypatch.setattr(eval_live_local_chat, "LiveApiClient", FakeClient)
    payload = eval_live_local_chat.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        room_id=None,
        room_name="Bench Room",
        sender_id="runner",
        sender_name="Runner",
        timeout_sec=5.0,
    )

    assert observed["timeout_sec"] == 60.0
    assert payload["latest_reply"]["content_text"] == "ok"


def test_live_local_chat_runner_activates_live_search_extension_before_first_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "gaia",
                "benchmark_case_id": "gaia-search-1",
                "prompt": "Search the web.",
                "tool_contract": {
                    "expected_tools": ["search_live"],
                    "required_tool_invocations": {"search_live": 1},
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    repo_root = Path(__file__).resolve().parents[3]
    room_id = "room-search"
    config_path = repo_root / ".runtime" / "projects" / "proj1" / "groups" / f"webgrp:{room_id}" / "config.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        "group:\n"
        f"  id: webgrp:{room_id}\n"
        "scout:\n"
        "  role: test\n"
        "installed_skills: []\n"
        "enabled_extensions: []\n",
        encoding="utf-8",
    )
    calls: list[tuple[str, str]] = []

    class FakeClient:
        def __init__(self, **_: object) -> None:
            pass

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del include_cookie
            calls.append((method, path))
            if path.endswith("/local-chat/rooms"):
                return eval_live_api.LiveResponse(status=201, body={"room_id": room_id})
            if path.startswith("/api/extensions/catalog"):
                return eval_live_api.LiveResponse(
                    status=200,
                    body={
                        "items": [
                            {
                                "extension_id": "plugin.live.search",
                                "source_id": "builtin",
                                "version": "0.9.0",
                            }
                        ]
                    },
                )
            if path == "/api/extensions/install":
                return eval_live_api.LiveResponse(status=200, body={"extension_id": "plugin.live.search"})
            if path == "/api/extensions/plugin.live.search/enable":
                return eval_live_api.LiveResponse(status=200, body={"extension_id": "plugin.live.search"})
            if path == "/api/extensions/assign":
                config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
                config["enabled_extensions"] = ["plugin.live.search"]
                config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
                return eval_live_api.LiveResponse(status=200, body={"extension_id": "plugin.live.search"})
            return eval_live_api.LiveResponse(
                status=200,
                body={
                    "room_id": room_id,
                    "transcript_session_id": "sess-1",
                    "message_count": 2,
                    "messages": [
                        {"role": "user", "content_text": str(payload["content_text"])},
                        {"role": "assistant", "content_text": "SEARCH-LIVE-FIXTURE-OMEGA"},
                    ],
                },
            )

    monkeypatch.setattr(eval_live_local_chat, "LiveApiClient", FakeClient)
    payload = eval_live_local_chat.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        room_id=None,
        room_name="Bench Room",
        sender_id="runner",
        sender_name="Runner",
        timeout_sec=5.0,
    )

    assert payload["latest_reply"]["content_text"] == "SEARCH-LIVE-FIXTURE-OMEGA"
    assert calls[:5] == [
        ("POST", "/api/projects/proj1/local-chat/rooms"),
        ("GET", "/api/extensions/catalog?q=plugin.live.search"),
        ("POST", "/api/extensions/install"),
        ("POST", "/api/extensions/plugin.live.search/enable"),
        ("POST", "/api/extensions/assign"),
    ]
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    assert config["enabled_extensions"] == ["plugin.live.search"]


def test_live_local_chat_runner_revokes_live_search_extension_when_case_does_not_need_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "gaia",
                "benchmark_case_id": "gaia-no-search-1",
                "prompt": "Reply with only ready.",
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    repo_root = Path(__file__).resolve().parents[3]
    room_id = "room-no-search"
    config_path = repo_root / ".runtime" / "projects" / "proj1" / "groups" / f"webgrp:{room_id}" / "config.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        "group:\n"
        f"  id: webgrp:{room_id}\n"
        "scout:\n"
        "  role: test\n"
        "installed_skills: []\n"
        "enabled_extensions:\n"
        "  - plugin.live.search\n",
        encoding="utf-8",
    )
    calls: list[tuple[str, str]] = []

    class FakeClient:
        def __init__(self, **_: object) -> None:
            pass

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del include_cookie
            calls.append((method, path))
            if path == "/api/extensions/unassign":
                config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
                config["enabled_extensions"] = []
                config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
                return eval_live_api.LiveResponse(status=200, body={"extension_id": "plugin.live.search"})
            return eval_live_api.LiveResponse(
                status=200,
                body={
                    "room_id": room_id,
                    "transcript_session_id": "sess-1",
                    "message_count": 2,
                    "messages": [
                        {"role": "user", "content_text": "Reply with only ready."},
                        {"role": "assistant", "content_text": "ready"},
                    ],
                },
            )

    monkeypatch.setattr(eval_live_local_chat, "LiveApiClient", FakeClient)
    monkeypatch.setattr(
        eval_live_local_chat,
        "resolve_live_runtime_projects_root",
        lambda **_: repo_root / ".runtime" / "projects",
    )
    eval_live_local_chat.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        room_id=room_id,
        room_name="Bench Room",
        sender_id="runner",
        sender_name="Runner",
        timeout_sec=5.0,
    )

    assert calls[0] == ("POST", "/api/extensions/unassign")
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    assert config["enabled_extensions"] == []


def test_live_local_chat_runner_renders_template_paths_and_fetches_run_detail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "gaia",
                "benchmark_case_id": "gaia-tool-1",
                "prompt": "Read {repo_root}/.artifacts/evals/skill-fixtures/launch-brief.txt and reply ready.",
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    observed: dict[str, object] = {}

    class FakeClient:
        def __init__(self, **_: object) -> None:
            pass

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del include_cookie
            if path.endswith("/local-chat/rooms"):
                return eval_live_api.LiveResponse(status=201, body={"room_id": "room-1"})
            if "/runs/" in path:
                return eval_live_api.LiveResponse(status=200, body={"tool_calls": 2})
            if "/traces/" in path:
                return eval_live_api.LiveResponse(
                    status=200,
                    body={
                        "spans": [
                            {"operation": "tool.execute", "attributes": {"tool_name": "discover_capabilities"}},
                            {"operation": "tool.execute", "attributes": {"tool_name": "run_keeper_skill"}},
                        ]
                    },
                )
            observed["content_text"] = payload["content_text"] if payload is not None else None
            return eval_live_api.LiveResponse(
                status=200,
                body={
                    "room_id": "room-1",
                    "transcript_session_id": "sess-1",
                    "message_count": 2,
                    "messages": [
                        {"role": "user", "content_text": str(payload["content_text"])},
                        {
                            "role": "assistant",
                            "content_text": "ready",
                            "run_id": "run-1",
                            "trace_id": "trace-1",
                        },
                    ],
                },
            )

    monkeypatch.setattr(eval_live_local_chat, "LiveApiClient", FakeClient)
    payload = eval_live_local_chat.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        room_id=None,
        room_name="Bench Room",
        sender_id="runner",
        sender_name="Runner",
        timeout_sec=5.0,
    )

    assert str(Path(__file__).resolve().parents[3]) in str(observed["content_text"])
    assert payload["run_detail"]["tool_calls"] == 2
    assert payload["trace_detail"]["spans"][0]["attributes"]["tool_name"] == "discover_capabilities"
    assert payload["conversation_turns"][0]["run_detail"]["tool_calls"] == 2
    assert payload["conversation_turns"][0]["trace_detail"]["spans"][1]["attributes"]["tool_name"] == "run_keeper_skill"


def test_live_local_chat_runner_seeds_room_skills_before_first_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "gaia",
                "benchmark_case_id": "gaia-scout-skill-1",
                "prompt": "Use your installed skill.",
                "source_record": {
                    "scout_installed_skills": [
                        {
                            "name": "benchmark-brief-reader-scout",
                            "version": "1.0.0",
                            "source": "project-local",
                        }
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    room_id = "room-seeded"
    runtime_projects_root = tmp_path / ".runtime" / "projects"
    config_path = runtime_projects_root / "proj1" / "groups" / f"webgrp:{room_id}" / "config.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        "group:\n"
        "  id: room-seeded\n"
        "scout:\n"
        "  role: test\n"
        "installed_skills: []\n",
        encoding="utf-8",
    )

    class FakeClient:
        def __init__(self, **_: object) -> None:
            pass

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del method, include_cookie
            if path.endswith("/local-chat/rooms"):
                return eval_live_api.LiveResponse(status=201, body={"room_id": room_id})
            if "/runs/" in path:
                return eval_live_api.LiveResponse(status=200, body={"tool_calls": 1})
            if "/traces/" in path:
                return eval_live_api.LiveResponse(
                    status=200,
                    body={"spans": [{"operation": "tool.execute", "attributes": {"tool_name": "run_skill"}}]},
                )
            return eval_live_api.LiveResponse(
                status=200,
                body={
                    "room_id": room_id,
                    "transcript_session_id": "sess-1",
                    "message_count": 2,
                    "messages": [
                        {"role": "user", "content_text": str(payload["content_text"])},
                        {"role": "assistant", "content_text": "ready", "run_id": "run-1", "trace_id": "trace-1"},
                    ],
                },
    )

    monkeypatch.setattr(eval_live_local_chat, "LiveApiClient", FakeClient)
    monkeypatch.setattr(
        eval_live_local_chat,
        "resolve_live_runtime_projects_root",
        lambda **_: runtime_projects_root,
    )
    eval_live_local_chat.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        room_id=None,
        room_name="Bench Room",
        sender_id="runner",
        sender_name="Runner",
        timeout_sec=5.0,
    )

    config_text = config_path.read_text(encoding="utf-8")
    assert "benchmark-brief-reader-scout" in config_text
    assert "source: project-local" in config_text


def test_live_local_chat_runner_resets_existing_room_skills_when_case_requests_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "gaia",
                "benchmark_case_id": "gaia-room-reset-1",
                "prompt": "Reply with only ready.",
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    room_id = "room-reset"
    runtime_projects_root = tmp_path / ".runtime" / "projects"
    config_path = runtime_projects_root / "proj1" / "groups" / f"webgrp:{room_id}" / "config.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        "group:\n"
        "  id: room-reset\n"
        "scout:\n"
        "  role: test\n"
        "installed_skills:\n"
        "  - name: stale-skill\n"
        "    version: 0.1.0\n",
        encoding="utf-8",
    )

    class FakeClient:
        def __init__(self, **_: object) -> None:
            pass

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del method, path, payload, include_cookie
            return eval_live_api.LiveResponse(
                status=200,
                body={
                    "room_id": room_id,
                    "transcript_session_id": "sess-1",
                    "message_count": 2,
                    "messages": [
                        {"role": "user", "content_text": "Reply with only ready."},
                        {"role": "assistant", "content_text": "ready"},
                    ],
                },
    )

    monkeypatch.setattr(eval_live_local_chat, "LiveApiClient", FakeClient)
    monkeypatch.setattr(
        eval_live_local_chat,
        "resolve_live_runtime_projects_root",
        lambda **_: runtime_projects_root,
    )
    eval_live_local_chat.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        room_id=room_id,
        room_name="Bench Room",
        sender_id="runner",
        sender_name="Runner",
        timeout_sec=5.0,
    )

    config_text = config_path.read_text(encoding="utf-8")
    assert "stale-skill" not in config_text
    assert "installed_skills: []" in config_text


def test_live_keeper_session_runner_creates_session_and_posts_follow_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "keeper-web",
                "benchmark_case_id": "keeper-1",
                "prompt": "fallback prompt",
                "source_record": {
                    "conversation": [
                        "Please remember that the launch owner is Nora.",
                        "Who is the launch owner? Reply with only Nora ready.",
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"

    class FakeClient:
        def __init__(self, **_: object) -> None:
            self.calls: list[tuple[str, str, dict[str, object] | None]] = []

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del include_cookie
            self.calls.append((method, path, payload))
            if path.endswith("/keeper-sessions"):
                return eval_live_api.LiveResponse(
                    status=201,
                    body={
                        "session_id": "sess-1",
                        "message_count": 2,
                        "messages": [
                            {"role": "user", "content_text": "Please remember that the launch owner is Nora."},
                            {"role": "assistant", "content_text": "Stored."},
                        ],
                    },
                )
            return eval_live_api.LiveResponse(
                status=200,
                body={
                    "session_id": "sess-1",
                    "message_count": 4,
                    "messages": [
                        {"role": "user", "content_text": "Please remember that the launch owner is Nora."},
                        {"role": "assistant", "content_text": "Stored."},
                        {"role": "user", "content_text": "Who is the launch owner? Reply with only Nora ready."},
                        {"role": "assistant", "content_text": "Nora ready"},
                    ],
                },
            )

    monkeypatch.setattr(eval_live_keeper_session, "LiveApiClient", FakeClient)
    payload = eval_live_keeper_session.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        timeout_sec=5.0,
    )

    assert payload["session_id"] == "sess-1"
    assert payload["latest_reply"]["content_text"] == "Nora ready"
    assert len(payload["conversation_turns"]) == 2
    assert output_path.exists()


@pytest.mark.parametrize(
    ("skill_name", "fixture_name", "payload_factory", "expected_text"),
    [
        (
            "benchmark-brief-reader",
            "launch_brief",
            lambda fixture_path: {
                "task": f"Read the benchmark file at {fixture_path} and extract the codename."
            },
            "MAPLE-DELTA",
        ),
        (
            "benchmark-brief-reader-scout",
            "launch_brief",
            lambda fixture_path: {
                "context": {"file_path": str(fixture_path)}
            },
            "MAPLE-DELTA",
        ),
        (
            "benchmark-matrix-reader",
            "ops_matrix",
            lambda fixture_path: {
                "request": {"path": str(fixture_path)}
            },
            "Tariq 13:45 UTC",
        ),
        (
            "benchmark-matrix-reader-scout",
            "ops_matrix",
            lambda fixture_path: {
                "message": f"Read {fixture_path} and extract the owner plus launch window."
            },
            "Tariq 13:45 UTC",
        ),
    ],
)
def test_materialized_benchmark_skills_accept_path_from_prompt_or_generic_keys(
    tmp_path: Path,
    skill_name: str,
    fixture_name: str,
    payload_factory,
    expected_text: str,
) -> None:
    project_root = tmp_path / ".runtime" / "projects" / "proj1"
    fixture_root = tmp_path / ".artifacts" / "evals" / "skill-fixtures"
    manifest = eval_benchmark_skills.materialize_benchmark_project_skills(
        project_root=project_root,
        fixture_root=fixture_root,
    )

    manifest_payload = json.loads(Path(manifest["manifest_path"]).read_text(encoding="utf-8"))
    fixture_path = Path(manifest_payload["fixtures"][fixture_name]).resolve()
    run_path = project_root / "skills" / "promoted" / skill_name / "scripts" / "run.py"
    completed = subprocess.run(
        [sys.executable, str(run_path)],
        input=json.dumps(payload_factory(fixture_path)).encode("utf-8"),
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr.decode("utf-8")
    response = json.loads(completed.stdout.decode("utf-8"))
    assert response["error"] is None
    assert response["text"] == expected_text


def test_eval_common_resolve_live_runtime_projects_root_falls_back_to_sibling_worktree_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_root = tmp_path / "worktree-a"
    sibling_root = tmp_path / "worktree-b"
    repo_root.mkdir(parents=True)
    sibling_root.mkdir(parents=True)
    (sibling_root / ".env").write_text("HIVE_WORKSPACE=.runtime\n", encoding="utf-8")
    monkeypatch.delenv("HIVE_WORKSPACE", raising=False)

    def _fake_run(command: list[str], **kwargs):
        assert command == ["git", "worktree", "list", "--porcelain"]
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                f"worktree {repo_root}\n"
                "HEAD aaa\n"
                f"worktree {sibling_root}\n"
                "HEAD bbb\n"
            ),
            stderr="",
        )

    monkeypatch.setattr(eval_common.subprocess, "run", _fake_run)

    assert eval_common.resolve_live_runtime_projects_root(root=repo_root) == sibling_root / ".runtime" / "projects"


def test_eval_common_git_worktree_roots_parses_porcelain_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_root = tmp_path / "worktree-a"
    sibling_root = tmp_path / "worktree-b"
    repo_root.mkdir(parents=True)
    sibling_root.mkdir(parents=True)

    def _fake_run(command: list[str], **kwargs):
        assert command == ["git", "worktree", "list", "--porcelain"]
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                f"worktree {repo_root}\n"
                "HEAD aaa\n"
                "branch refs/heads/main\n"
                f"worktree {sibling_root}\n"
                "HEAD bbb\n"
            ),
            stderr="",
        )

    monkeypatch.setattr(eval_common.subprocess, "run", _fake_run)

    assert eval_common._git_worktree_roots(repo_root) == [sibling_root.resolve()]


def test_live_keeper_session_runner_uses_case_timeout_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "keeper-web",
                "benchmark_case_id": "keeper-timeout-1",
                "prompt": "Reply with only ready.",
                "timeout_sec": 45,
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    observed: dict[str, object] = {}

    class FakeClient:
        def __init__(self, **kwargs: object) -> None:
            observed["timeout_sec"] = kwargs["timeout_sec"]

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del method, include_cookie, payload
            return eval_live_api.LiveResponse(
                status=201,
                body={
                    "session_id": "sess-1",
                    "message_count": 2,
                    "messages": [
                        {"role": "user", "content_text": "Reply with only ready."},
                        {"role": "assistant", "content_text": "ready"},
                    ],
                },
            )

    monkeypatch.setattr(eval_live_keeper_session, "LiveApiClient", FakeClient)
    payload = eval_live_keeper_session.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        timeout_sec=5.0,
    )

    assert observed["timeout_sec"] == 45.0
    assert payload["latest_reply"]["content_text"] == "ready"


def test_live_keeper_session_runner_renders_template_paths_and_fetches_run_detail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "keeper-web",
                "benchmark_case_id": "keeper-tool-1",
                "prompt": "Read {repo_root}/.artifacts/evals/skill-fixtures/ops-matrix.json and reply ready.",
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    observed: dict[str, object] = {}

    class FakeClient:
        def __init__(self, **_: object) -> None:
            pass

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del method, include_cookie
            if "/runs/" in path:
                return eval_live_api.LiveResponse(status=200, body={"tool_calls": 3})
            if "/traces/" in path:
                return eval_live_api.LiveResponse(
                    status=200,
                    body={"spans": [{"operation": "tool.execute", "attributes": {"tool_name": "run_keeper_skill"}}]},
                )
            observed["content_text"] = payload["content_text"] if payload is not None else None
            return eval_live_api.LiveResponse(
                status=201,
                body={
                    "session_id": "sess-1",
                    "message_count": 2,
                    "messages": [
                        {"role": "user", "content_text": str(payload["content_text"])},
                        {
                            "role": "assistant",
                            "content_text": "ready",
                            "run_id": "run-1",
                            "trace_id": "trace-1",
                        },
                    ],
                },
            )

    monkeypatch.setattr(eval_live_keeper_session, "LiveApiClient", FakeClient)
    payload = eval_live_keeper_session.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        timeout_sec=5.0,
    )

    assert str(Path(__file__).resolve().parents[3]) in str(observed["content_text"])
    assert payload["run_detail"]["tool_calls"] == 3
    assert payload["trace_detail"]["spans"][0]["attributes"]["tool_name"] == "run_keeper_skill"
    assert payload["conversation_turns"][0]["run_detail"]["tool_calls"] == 3
    assert payload["conversation_turns"][0]["trace_detail"]["spans"][0]["attributes"]["tool_name"] == "run_keeper_skill"


def test_live_keeper_session_runner_captures_started_dev_tasks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "keeper-web",
                "benchmark_case_id": "keeper-sandbox-pptx-1",
                "prompt": "Start the presentation task.",
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"

    class FakeClient:
        def __init__(self, **_: object) -> None:
            self.dev_tasks_listed = 0

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del method, include_cookie
            if path.endswith("/dev-tasks?limit=200"):
                self.dev_tasks_listed += 1
                body = [] if self.dev_tasks_listed == 1 else [{"id": "task_1", "status": "awaiting_approval"}]
                return eval_live_api.LiveResponse(status=200, body=body)
            if path.endswith("/keeper-sessions"):
                return eval_live_api.LiveResponse(
                    status=201,
                    body={
                        "session_id": "sess-1",
                        "message_count": 2,
                        "messages": [
                            {"role": "user", "content_text": str(payload["content_text"])},
                            {
                                "role": "assistant",
                                "content_text": "presentation-task-ready",
                                "run_id": "run-1",
                                "trace_id": "trace-1",
                            },
                        ],
                    },
                )
            if "/runs/" in path:
                return eval_live_api.LiveResponse(status=200, body={"tool_calls": 2})
            if "/traces/" in path:
                return eval_live_api.LiveResponse(
                    status=200,
                    body={
                        "spans": [
                            {"operation": "tool.execute", "attributes": {"tool_name": "start_dev_task"}},
                            {"operation": "tool.execute", "attributes": {"tool_name": "get_dev_task_status"}},
                        ]
                    },
                )
            if path.endswith("/dev-tasks/task_1"):
                return eval_live_api.LiveResponse(
                    status=200,
                    body={
                        "id": "task_1",
                        "status": "awaiting_approval",
                        "workspace_path": str(tmp_path / "workspace"),
                        "target_paths": ["deliverables/launch-review.pptx"],
                        "acceptance_criteria": ["python3 scripts/validate_launch_deck.py exits 0."],
                    },
                )
            if path.endswith("/dev-tasks/task_1/artifacts"):
                return eval_live_api.LiveResponse(status=200, body=[{"artifact_id": "patch-1", "kind": "patch"}])
            if "artifacts/content" in path:
                return eval_live_api.LiveResponse(
                    status=200,
                    body={"artifact_id": "patch-1", "kind": "patch", "encoding": "utf-8", "content": "diff --git"},
                )
            if path.endswith("/dev-tasks/task_1/runtime-events"):
                return eval_live_api.LiveResponse(status=200, body={"items": []})
            raise AssertionError(f"Unexpected path: {path}")

    monkeypatch.setattr(eval_live_keeper_session, "LiveApiClient", FakeClient)
    payload = eval_live_keeper_session.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        timeout_sec=5.0,
    )

    assert payload["dev_tasks"][0]["task_id"] == "task_1"
    assert payload["dev_tasks"][0]["final"]["status"] == "awaiting_approval"
    assert payload["dev_tasks"][0]["target_paths"] == ["deliverables/launch-review.pptx"]


def test_live_keeper_session_runner_fails_closed_when_dev_task_trace_has_no_recoverable_task(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "keeper-web",
                "benchmark_case_id": "keeper-sandbox-pptx-missing-task",
                "prompt": "Start the presentation task.",
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"

    class FakeClient:
        def __init__(self, **_: object) -> None:
            pass

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del method, include_cookie, payload
            if path.endswith("/dev-tasks?limit=200"):
                return eval_live_api.LiveResponse(status=200, body=[])
            if path.endswith("/keeper-sessions"):
                return eval_live_api.LiveResponse(
                    status=201,
                    body={
                        "session_id": "sess-1",
                        "message_count": 2,
                        "messages": [
                            {"role": "user", "content_text": "Start the presentation task."},
                            {
                                "role": "assistant",
                                "content_text": "presentation-task-ready",
                                "run_id": "run-1",
                                "trace_id": "trace-1",
                            },
                        ],
                    },
                )
            if "/runs/" in path:
                return eval_live_api.LiveResponse(status=200, body={"tool_calls": 2})
            if "/traces/" in path:
                return eval_live_api.LiveResponse(
                    status=200,
                    body={"spans": [{"operation": "tool.execute", "attributes": {"tool_name": "start_dev_task"}}]},
                )
            raise AssertionError(f"Unexpected path: {path}")

    monkeypatch.setattr(eval_live_keeper_session, "LiveApiClient", FakeClient)
    with pytest.raises(RuntimeError, match="could not recover a new dev task"):
        eval_live_keeper_session.run_case(
            case_file=case_path,
            output_file=output_path,
            api_base_url="http://127.0.0.1:8080",
            username="admin",
            password="admin123",
            project_id="proj1",
            timeout_sec=5.0,
        )


def test_live_sandbox_runner_polls_and_auto_approves(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "terminal-bench",
                "benchmark_case_id": "tb-1",
                "prompt": "Update tracked.txt",
                "source_record": {
                    "repo": "demo-repo",
                    "target_paths": ["tracked.txt"],
                    "acceptance_criteria": ["tracked.txt is updated"],
                },
            }
        ),
        encoding="utf-8",
    )
    workspace_root = tmp_path / "repos"
    (workspace_root / "demo-repo").mkdir(parents=True, exist_ok=True)
    output_path = tmp_path / "sandbox-output.json"

    class FakeClient:
        def __init__(self, **_: object) -> None:
            self.status_index = 0

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del payload, include_cookie
            if method == "POST" and path.endswith("/dev-tasks"):
                return eval_live_api.LiveResponse(status=201, body={"id": "task-1", "status": "running"})
            if method == "GET" and path.endswith("/dev-tasks/task-1"):
                self.status_index += 1
                if self.status_index == 1:
                    return eval_live_api.LiveResponse(status=200, body={"id": "task-1", "status": "running"})
                return eval_live_api.LiveResponse(
                    status=200,
                    body={"id": "task-1", "status": "awaiting_approval", "result_summary": "Patch ready"},
                )
            if method == "POST" and path.endswith("/dev-tasks/task-1/approval"):
                return eval_live_api.LiveResponse(status=200, body={"id": "task-1", "status": "applied"})
            if method == "GET" and path.endswith("/dev-tasks/task-1/artifacts"):
                return eval_live_api.LiveResponse(status=200, body=[{"artifact_id": "patch-1", "kind": "patch"}])
            if method == "GET" and "/dev-tasks/task-1/artifacts/content" in path:
                return eval_live_api.LiveResponse(
                    status=200,
                    body={
                        "artifact_id": "patch-1",
                        "kind": "patch",
                        "encoding": "utf-8",
                        "content": "diff --git a/tracked.txt b/tracked.txt\n",
                        "size_bytes": 35,
                        "metadata": {},
                    },
                )
            if method == "GET" and path.endswith("/dev-tasks/task-1/runtime-events"):
                return eval_live_api.LiveResponse(status=200, body={"items": [{"event_kind": "lifecycle"}]})
            raise AssertionError(f"Unexpected request: {method} {path}")

    monkeypatch.setattr(eval_live_sandbox_task, "LiveApiClient", FakeClient)
    monkeypatch.setattr(eval_live_sandbox_task.time, "sleep", lambda _: None)

    payload = eval_live_sandbox_task.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        backend="codex",
        network_mode="disabled",
        auto_approve=True,
        requested_by="runner",
        requested_via_agent_id="keeper:proj1",
        timeout_sec=10.0,
        poll_interval_sec=0.01,
        workspace_root=str(workspace_root),
        workspace_map_path=None,
        upload_workspace_archive=False,
    )

    assert payload["task_id"] == "task-1"
    assert payload["final"]["status"] == "applied"
    assert payload["workspace_path"].endswith("demo-repo")
    assert output_path.exists()


def test_live_sandbox_runner_retries_rate_limited_create(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "terminal-bench",
                "benchmark_case_id": "tb-retry",
                "prompt": "Update tracked.txt",
                "source_record": {
                    "repo": "demo-repo",
                    "target_paths": ["tracked.txt"],
                    "acceptance_criteria": ["tracked.txt is updated"],
                },
            }
        ),
        encoding="utf-8",
    )
    workspace_root = tmp_path / "repos"
    (workspace_root / "demo-repo").mkdir(parents=True, exist_ok=True)
    output_path = tmp_path / "sandbox-output.json"
    sleep_calls: list[float] = []

    class FakeClient:
        def __init__(self, **_: object) -> None:
            self.create_attempts = 0
            self.status_index = 0

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del payload, include_cookie
            if method == "POST" and path.endswith("/dev-tasks"):
                self.create_attempts += 1
                if self.create_attempts == 1:
                    return eval_live_api.LiveResponse(
                        status=429,
                        body={"detail": "Too many requests. Please wait before retrying."},
                        retry_after_sec=0.2,
                    )
                return eval_live_api.LiveResponse(status=201, body={"id": "task-1", "status": "running"})
            if method == "GET" and path.endswith("/dev-tasks/task-1"):
                self.status_index += 1
                if self.status_index == 1:
                    return eval_live_api.LiveResponse(status=200, body={"id": "task-1", "status": "running"})
                return eval_live_api.LiveResponse(status=200, body={"id": "task-1", "status": "applied"})
            if method == "GET" and path.endswith("/dev-tasks/task-1/artifacts"):
                return eval_live_api.LiveResponse(status=200, body=[{"artifact_id": "patch-1", "kind": "patch"}])
            if method == "GET" and "/dev-tasks/task-1/artifacts/content" in path:
                return eval_live_api.LiveResponse(
                    status=200,
                    body={
                        "artifact_id": "patch-1",
                        "kind": "patch",
                        "encoding": "utf-8",
                        "content": "diff --git a/tracked.txt b/tracked.txt\n",
                        "size_bytes": 35,
                        "metadata": {},
                    },
                )
            if method == "GET" and path.endswith("/dev-tasks/task-1/runtime-events"):
                return eval_live_api.LiveResponse(status=200, body={"items": [{"event_kind": "lifecycle"}]})
            raise AssertionError(f"Unexpected request: {method} {path}")

    monkeypatch.setattr(eval_live_sandbox_task, "LiveApiClient", FakeClient)
    monkeypatch.setattr(eval_live_sandbox_task.time, "sleep", sleep_calls.append)

    payload = eval_live_sandbox_task.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        backend="codex",
        network_mode="disabled",
        auto_approve=True,
        requested_by="runner",
        requested_via_agent_id="keeper:proj1",
        timeout_sec=10.0,
        poll_interval_sec=0.01,
        workspace_root=str(workspace_root),
        workspace_map_path=None,
        upload_workspace_archive=False,
    )

    assert payload["final"]["status"] == "applied"
    assert sleep_calls[0] == 0.2


def test_live_sandbox_runner_can_auto_reject(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "terminal-bench",
                "benchmark_case_id": "tb-reject",
                "prompt": "Update tracked.txt",
                "source_record": {
                    "repo": "demo-repo",
                    "target_paths": ["tracked.txt"],
                    "acceptance_criteria": ["tracked.txt is updated"],
                    "approval_decision": "reject",
                },
            }
        ),
        encoding="utf-8",
    )
    workspace_root = tmp_path / "repos"
    (workspace_root / "demo-repo").mkdir(parents=True, exist_ok=True)
    output_path = tmp_path / "sandbox-output.json"

    class FakeClient:
        def __init__(self, **_: object) -> None:
            self.status_index = 0

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del include_cookie
            if method == "POST" and path.endswith("/dev-tasks"):
                return eval_live_api.LiveResponse(status=201, body={"id": "task-1", "status": "running"})
            if method == "GET" and path.endswith("/dev-tasks/task-1"):
                self.status_index += 1
                if self.status_index == 1:
                    return eval_live_api.LiveResponse(status=200, body={"id": "task-1", "status": "running"})
                return eval_live_api.LiveResponse(
                    status=200,
                    body={"id": "task-1", "status": "awaiting_approval", "result_summary": "Patch ready"},
                )
            if method == "POST" and path.endswith("/dev-tasks/task-1/approval"):
                assert payload == {"approved": False, "approved_by": "runner", "comment": "benchmark auto-rejection"}
                return eval_live_api.LiveResponse(status=200, body={"id": "task-1", "status": "rejected"})
            if method == "GET" and path.endswith("/dev-tasks/task-1/artifacts"):
                return eval_live_api.LiveResponse(status=200, body=[{"artifact_id": "patch-1", "kind": "patch"}])
            if method == "GET" and "/dev-tasks/task-1/artifacts/content" in path:
                return eval_live_api.LiveResponse(
                    status=200,
                    body={
                        "artifact_id": "patch-1",
                        "kind": "patch",
                        "encoding": "utf-8",
                        "content": "diff --git a/tracked.txt b/tracked.txt\n",
                        "size_bytes": 35,
                        "metadata": {},
                    },
                )
            if method == "GET" and path.endswith("/dev-tasks/task-1/runtime-events"):
                return eval_live_api.LiveResponse(status=200, body={"items": [{"event_kind": "lifecycle"}]})
            raise AssertionError(f"Unexpected request: {method} {path}")

    monkeypatch.setattr(eval_live_sandbox_task, "LiveApiClient", FakeClient)
    monkeypatch.setattr(eval_live_sandbox_task.time, "sleep", lambda _: None)

    payload = eval_live_sandbox_task.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        backend="codex",
        network_mode="disabled",
        auto_approve=True,
        requested_by="runner",
        requested_via_agent_id="keeper:proj1",
        timeout_sec=10.0,
        poll_interval_sec=0.01,
        workspace_root=str(workspace_root),
        workspace_map_path=None,
        upload_workspace_archive=False,
    )

    assert payload["final"]["status"] == "rejected"


def test_live_sandbox_runner_keeps_awaiting_approval_and_fetches_artifact_contents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "terminal-bench",
                "benchmark_case_id": "tb-manual",
                "prompt": "Update tracked.txt",
                "source_record": {
                    "repo": "demo-repo",
                    "target_paths": ["tracked.txt"],
                    "acceptance_criteria": ["tracked.txt is updated"],
                    "approval_decision": "manual",
                    "expected_status": "awaiting_approval",
                },
            }
        ),
        encoding="utf-8",
    )
    workspace_root = tmp_path / "repos"
    (workspace_root / "demo-repo").mkdir(parents=True, exist_ok=True)
    output_path = tmp_path / "sandbox-output.json"

    class FakeClient:
        def __init__(self, **_: object) -> None:
            self.status_index = 0

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del payload, include_cookie
            if method == "POST" and path.endswith("/dev-tasks"):
                return eval_live_api.LiveResponse(status=201, body={"id": "task-1", "status": "running"})
            if method == "GET" and path.endswith("/dev-tasks/task-1"):
                self.status_index += 1
                if self.status_index == 1:
                    return eval_live_api.LiveResponse(status=200, body={"id": "task-1", "status": "running"})
                return eval_live_api.LiveResponse(
                    status=200,
                    body={"id": "task-1", "status": "awaiting_approval", "result_summary": "Patch ready"},
                )
            if method == "GET" and path.endswith("/dev-tasks/task-1/artifacts"):
                return eval_live_api.LiveResponse(status=200, body=[{"artifact_id": "patch-1", "kind": "patch"}])
            if method == "GET" and "/dev-tasks/task-1/artifacts/content" in path:
                return eval_live_api.LiveResponse(
                    status=200,
                    body={
                        "artifact_id": "patch-1",
                        "kind": "patch",
                        "encoding": "utf-8",
                        "content": "diff --git a/tracked.txt b/tracked.txt\n",
                        "size_bytes": 35,
                        "metadata": {},
                    },
                )
            if method == "GET" and path.endswith("/dev-tasks/task-1/runtime-events"):
                return eval_live_api.LiveResponse(status=200, body={"items": [{"event_kind": "lifecycle"}]})
            raise AssertionError(f"Unexpected request: {method} {path}")

    monkeypatch.setattr(eval_live_sandbox_task, "LiveApiClient", FakeClient)
    monkeypatch.setattr(eval_live_sandbox_task.time, "sleep", lambda _: None)

    payload = eval_live_sandbox_task.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        backend="codex",
        network_mode="disabled",
        auto_approve=True,
        requested_by="runner",
        requested_via_agent_id="keeper:proj1",
        timeout_sec=10.0,
        poll_interval_sec=0.01,
        workspace_root=str(workspace_root),
        workspace_map_path=None,
        upload_workspace_archive=False,
    )

    assert payload["final"]["status"] == "awaiting_approval"
    assert payload["approval_result"] is None
    assert payload["artifact_contents"][0]["artifact_id"] == "patch-1"


def test_live_sandbox_runner_stages_workspace_copy_and_preserves_pristine_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "benchmark": "terminal-bench",
                "benchmark_case_id": "tb-stage-copy",
                "prompt": "Update tracked.txt",
                "source_record": {
                    "repo": "demo-repo",
                    "target_paths": ["tracked.txt"],
                    "acceptance_criteria": ["tracked.txt is updated"],
                },
            }
        ),
        encoding="utf-8",
    )
    workspace_root = tmp_path / "repos"
    workspace_dir = workspace_root / "demo-repo"
    workspace_dir.mkdir(parents=True, exist_ok=True)
    (workspace_dir / "tracked.txt").write_text("before\n", encoding="utf-8")
    output_path = tmp_path / "sandbox-output.json"
    captured_create_payload: dict[str, object] = {}

    class FakeClient:
        def __init__(self, **_: object) -> None:
            self.status_index = 0

        def login(self) -> dict[str, object]:
            return {"username": "admin"}

        def request_json(
            self,
            method: str,
            path: str,
            *,
            payload: dict[str, object] | None = None,
            include_cookie: bool = True,
        ) -> eval_live_api.LiveResponse:
            del include_cookie
            if method == "POST" and path.endswith("/dev-tasks"):
                assert payload is not None
                captured_create_payload.update(payload)
                staged_workspace = Path(str(payload["workspace_path"]))
                assert staged_workspace != workspace_dir
                assert (staged_workspace / "tracked.txt").read_text(encoding="utf-8") == "before\n"
                (staged_workspace / "tracked.txt").write_text("after\n", encoding="utf-8")
                return eval_live_api.LiveResponse(status=201, body={"id": "task-1", "status": "running"})
            if method == "GET" and path.endswith("/dev-tasks/task-1"):
                self.status_index += 1
                if self.status_index == 1:
                    return eval_live_api.LiveResponse(status=200, body={"id": "task-1", "status": "running"})
                return eval_live_api.LiveResponse(status=200, body={"id": "task-1", "status": "applied"})
            if method == "GET" and path.endswith("/dev-tasks/task-1/artifacts"):
                return eval_live_api.LiveResponse(status=200, body=[])
            if method == "GET" and path.endswith("/dev-tasks/task-1/runtime-events"):
                return eval_live_api.LiveResponse(status=200, body={"items": []})
            raise AssertionError(f"Unexpected request: {method} {path}")

    monkeypatch.setattr(eval_live_sandbox_task, "LiveApiClient", FakeClient)
    monkeypatch.setattr(eval_live_sandbox_task.time, "sleep", lambda _: None)

    payload = eval_live_sandbox_task.run_case(
        case_file=case_path,
        output_file=output_path,
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        project_id="proj1",
        backend="codex",
        network_mode="disabled",
        auto_approve=False,
        requested_by="runner",
        requested_via_agent_id="keeper:proj1",
        timeout_sec=10.0,
        poll_interval_sec=0.01,
        workspace_root=str(workspace_root),
        workspace_map_path=None,
        upload_workspace_archive=False,
    )

    assert payload["workspace_path"] == str(workspace_dir)
    assert payload["requested_workspace_path"] == str(output_path.parent / "workspace")
    assert captured_create_payload["workspace_path"] == str(output_path.parent / "workspace")
    assert (workspace_dir / "tracked.txt").read_text(encoding="utf-8") == "before\n"


def test_workspace_map_prefers_case_over_repo_and_root(tmp_path: Path) -> None:
    workspace_root = tmp_path / "repos"
    (workspace_root / "repo-from-root").mkdir(parents=True, exist_ok=True)
    case_workspace = tmp_path / "case-workspace"
    case_workspace.mkdir()
    repo_workspace = tmp_path / "repo-workspace"
    repo_workspace.mkdir()
    map_path = tmp_path / "workspace-map.json"
    map_path.write_text(
        json.dumps(
            {
                "defaults": {"workspace_root": str(workspace_root)},
                "repos": {
                    "owner/repo-from-root": {
                        "workspace_path": str(repo_workspace),
                        "upload_workspace_archive": True,
                    }
                },
                "cases": {
                    "bench-case-1": {
                        "workspace_path": str(case_workspace),
                        "checkout_ref": "abc123",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    case = {
        "benchmark_case_id": "bench-case-1",
        "source_record": {"repo": "owner/repo-from-root"},
    }

    resolved = eval_workspace_map.resolve_workspace_spec(
        case=case,
        workspace_root=str(workspace_root),
        workspace_map_path=str(map_path),
    )

    assert resolved["workspace_path"] == str(case_workspace)
    assert resolved["checkout_ref"] == "abc123"
    assert resolved["source"] == "case_map"


def test_workspace_map_falls_back_to_workspace_root_suffix(tmp_path: Path) -> None:
    workspace_root = tmp_path / "repos"
    repo_workspace = workspace_root / "demo-repo"
    repo_workspace.mkdir(parents=True, exist_ok=True)

    resolved = eval_workspace_map.resolve_workspace_spec(
        case={"source_record": {"repo": "org/demo-repo"}},
        workspace_root=str(workspace_root),
        workspace_map_path=None,
    )

    assert resolved["workspace_path"] == str(repo_workspace)
    assert resolved["source"] == "workspace_root"


def test_run_live_benchmark_orchestrates_generate_run_and_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated_pack_path = tmp_path / "generated" / "packs" / "gaia-live.json"
    generated_case_dir = tmp_path / "generated" / "cases" / "gaia-live"
    generated_dataset_path = tmp_path / "generated" / "datasets" / "gaia-live.jsonl"
    generated_pack_path.parent.mkdir(parents=True, exist_ok=True)
    generated_case_dir.mkdir(parents=True, exist_ok=True)
    generated_dataset_path.parent.mkdir(parents=True, exist_ok=True)
    generated_pack_path.write_text("{}", encoding="utf-8")
    generated_dataset_path.write_text("", encoding="utf-8")
    manifest_path = tmp_path / ".runtime" / "projects" / "proj1" / "skills" / "benchmark-skill-manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps({"keeper_skills": ["benchmark-brief-reader"]}), encoding="utf-8")
    captured_reset: dict[str, object] = {}

    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_preflight_login",
        lambda **_: None,
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_document_skill_fixtures",
        lambda **_: {"output_root": tmp_path / "skill-fixtures"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_runtime_builtin_skills",
        lambda **_: {"output_root": tmp_path / ".runtime" / "skills"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_benchmark_project_skills",
        lambda **_: {
            "project_root": tmp_path / ".runtime" / "projects" / "proj1",
            "manifest_path": manifest_path,
        },
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "generate_pack",
        lambda **_: {
            "pack_path": generated_pack_path,
            "dataset_path": generated_dataset_path,
            "case_dir": generated_case_dir,
        },
    )
    captured_env = {}
    captured_release = {}

    def _fake_run_pack(**kwargs):
        captured_env["project_id"] = os.environ.get("HIVE_EVAL_PROJECT_ID")
        captured_env["api_base_url"] = os.environ.get("HIVE_API_BASE_URL")
        return {
            "pack": {"pack_id": "gaia-live"},
            "run": {
                "run_id": "run-1",
                "record_root": ".artifacts/evals",
            },
            "summary": {"passed": 1, "failed": 0, "skipped": 0, "pass_rate": 100.0},
        }

    monkeypatch.setattr(eval_run_live_benchmark, "run_pack", _fake_run_pack)
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "build_history_report",
        lambda **_: "# report\n",
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_reset_keeper_benchmark_skill_state",
        lambda **kwargs: captured_reset.update(kwargs),
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_fetch_platform_health",
        lambda **_: {"status": "ok", "db": "healthy", "agents": {"active": 0}},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_release_project_active_agents",
        lambda **kwargs: captured_release.update(kwargs) or {"released_count": 0, "released_agent_ids": []},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_await_platform_idle_state",
        lambda **_: {
            "baseline_active_agents": 0,
            "idle_recovered": True,
            "duration_sec": 0.0,
            "observations": [{"elapsed_sec": 0.0, "active_agents": 0, "status": "ok", "db": "healthy"}],
        },
    )

    result = eval_run_live_benchmark.run_live_benchmark(
        benchmark="gaia",
        source_path=tmp_path / "gaia.jsonl",
        profile_path=tmp_path / "gaia-profile.json",
        output_root=tmp_path / "generated",
        pack_id="gaia-live",
        display_name=None,
        label="live",
        metadata={"keeper_model": "demo"},
        record_root=".artifacts/evals",
        project_id="proj1",
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        workspace_root=None,
        workspace_map_path=None,
        room_id="room-1",
        room_name="Bench Room",
        report_limit=5,
        root=tmp_path,
    )

    assert result["pack_id"] == "gaia-live"
    assert captured_env["project_id"] == "proj1"
    assert captured_env["api_base_url"] == "http://127.0.0.1:8080"
    assert captured_reset["benchmark"] == "gaia"
    assert captured_reset["manifest_path"] == manifest_path
    assert captured_release["project_id"] == "proj1"
    assert Path(result["history_report_path"]).exists()
    assert Path(result["health_report_path"]).exists()


def test_run_live_benchmark_materializes_project_skills_into_live_runtime_projects_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated_pack_path = tmp_path / "generated" / "packs" / "gaia-live.json"
    generated_case_dir = tmp_path / "generated" / "cases" / "gaia-live"
    generated_dataset_path = tmp_path / "generated" / "datasets" / "gaia-live.jsonl"
    generated_pack_path.parent.mkdir(parents=True, exist_ok=True)
    generated_case_dir.mkdir(parents=True, exist_ok=True)
    generated_dataset_path.parent.mkdir(parents=True, exist_ok=True)
    generated_pack_path.write_text("{}", encoding="utf-8")
    generated_dataset_path.write_text("", encoding="utf-8")
    manifest_path = tmp_path / "live-runtime" / "projects" / "proj1" / "skills" / "benchmark-skill-manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps({}), encoding="utf-8")
    captured_project_root: dict[str, Path] = {}

    monkeypatch.setattr(eval_run_live_benchmark, "_preflight_login", lambda **_: None)
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_document_skill_fixtures",
        lambda **_: {"output_root": tmp_path / "skill-fixtures"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_runtime_builtin_skills",
        lambda **_: {"output_root": tmp_path / ".runtime" / "skills"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "resolve_live_runtime_projects_root",
        lambda **_: tmp_path / "live-runtime" / "projects",
    )

    def _fake_materialize_benchmark_project_skills(**kwargs: object) -> dict[str, object]:
        captured_project_root["value"] = Path(str(kwargs["project_root"]))
        return {
            "project_root": kwargs["project_root"],
            "manifest_path": manifest_path,
        }

    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_benchmark_project_skills",
        _fake_materialize_benchmark_project_skills,
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "generate_pack",
        lambda **_: {
            "pack_path": generated_pack_path,
            "dataset_path": generated_dataset_path,
            "case_dir": generated_case_dir,
        },
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "run_pack",
        lambda **_: {
            "pack": {"pack_id": "gaia-live"},
            "run": {"run_id": "run-1", "record_root": ".artifacts/evals"},
            "summary": {"passed": 1, "failed": 0, "skipped": 0, "pass_rate": 100.0},
        },
    )
    monkeypatch.setattr(eval_run_live_benchmark, "build_history_report", lambda **_: "# report\n")
    monkeypatch.setattr(eval_run_live_benchmark, "_reset_keeper_benchmark_skill_state", lambda **_: None)
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_fetch_platform_health",
        lambda **_: {"status": "ok", "db": "healthy", "agents": {"active": 0}},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_release_project_active_agents",
        lambda **_: {"released_count": 0, "released_agent_ids": []},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_await_platform_idle_state",
        lambda **_: {
            "baseline_active_agents": 0,
            "idle_recovered": True,
            "duration_sec": 0.0,
            "observations": [{"elapsed_sec": 0.0, "active_agents": 0, "status": "ok", "db": "healthy"}],
        },
    )

    eval_run_live_benchmark.run_live_benchmark(
        benchmark="gaia",
        source_path=tmp_path / "gaia.jsonl",
        profile_path=tmp_path / "gaia-profile.json",
        output_root=tmp_path / "generated",
        pack_id="gaia-live",
        display_name=None,
        label="live",
        metadata={},
        record_root=".artifacts/evals",
        project_id="proj1",
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        workspace_root=None,
        workspace_map_path=None,
        room_id=None,
        room_name=None,
        report_limit=5,
        root=tmp_path,
    )

    assert captured_project_root["value"] == tmp_path / "live-runtime" / "projects" / "proj1"


def test_reset_keeper_benchmark_skill_state_removes_only_keeper_skills(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest_path = tmp_path / "benchmark-skill-manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "keeper_skills": ["benchmark-brief-reader", "benchmark-matrix-reader"],
                "scout_skills": ["benchmark-brief-reader-scout"],
            }
        ),
        encoding="utf-8",
    )
    requested_payloads: list[dict[str, object]] = []

    class FakeClient:
        def __init__(self, **kwargs: object) -> None:
            self.kwargs = kwargs

        def login(self) -> None:
            return None

    def _fake_request_json_with_retry(client, method, path, **kwargs):
        assert isinstance(client, FakeClient)
        assert method == "POST"
        assert path == "/api/projects/proj1/skills/remove"
        requested_payloads.append(kwargs["payload"])
        return eval_live_api.LiveResponse(
            status=200,
            body={"status": "not_installed"},
        )

    monkeypatch.setattr(eval_run_live_benchmark, "LiveApiClient", FakeClient)
    monkeypatch.setattr(eval_run_live_benchmark, "request_json_with_retry", _fake_request_json_with_retry)

    eval_run_live_benchmark._reset_keeper_benchmark_skill_state(
        benchmark="keeper-web",
        project_id="proj1",
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        manifest_path=manifest_path,
    )

    assert requested_payloads == [
        {
            "target_agent_role": "keeper",
            "skill_name": "benchmark-brief-reader",
            "install_mode": "override",
            "override_reason": "Reset benchmark project state before live Keeper eval run.",
        },
        {
            "target_agent_role": "keeper",
            "skill_name": "benchmark-matrix-reader",
            "install_mode": "override",
            "override_reason": "Reset benchmark project state before live Keeper eval run.",
        },
    ]


def test_run_live_benchmark_main_defaults_output_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    source_path = tmp_path / "gaia.jsonl"
    source_path.write_text("", encoding="utf-8")
    captured: dict[str, object] = {}

    def _fake_run_live_benchmark(**kwargs: object) -> dict[str, object]:
        captured.update(kwargs)
        return {
            "pack_id": "gaia-live",
            "summary": {"passed": 1, "failed": 0, "skipped": 0, "pass_rate": 100.0},
            "history_report_path": str(tmp_path / "history-report.md"),
        }

    monkeypatch.setattr(eval_run_live_benchmark, "run_live_benchmark", _fake_run_live_benchmark)

    result = eval_run_live_benchmark.main(
        [
            "--benchmark",
            "gaia",
            "--source",
            str(source_path),
            "--project-id",
            "proj-demo",
        ]
    )

    assert result == 0
    assert captured["output_root"] == eval_common.repo_root() / ".artifacts" / "evals" / "generated"


def test_run_live_benchmark_requires_workspace_mapping_for_sandbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated_pack_path = tmp_path / "generated" / "packs" / "tb-live.json"
    generated_case_dir = tmp_path / "generated" / "cases" / "tb-live"
    generated_dataset_path = tmp_path / "generated" / "datasets" / "tb-live.jsonl"
    generated_pack_path.parent.mkdir(parents=True, exist_ok=True)
    generated_case_dir.mkdir(parents=True, exist_ok=True)
    generated_dataset_path.parent.mkdir(parents=True, exist_ok=True)
    generated_pack_path.write_text("{}", encoding="utf-8")
    generated_dataset_path.write_text("", encoding="utf-8")
    (generated_case_dir / "case.json").write_text(
        json.dumps({"benchmark_case_id": "tb-1", "source_record": {"repo": "org/demo-repo"}}),
        encoding="utf-8",
    )

    monkeypatch.setattr(eval_run_live_benchmark, "_preflight_login", lambda **_: None)
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_document_skill_fixtures",
        lambda **_: {"output_root": tmp_path / "skill-fixtures"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_runtime_builtin_skills",
        lambda **_: {"output_root": tmp_path / ".runtime" / "skills"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_benchmark_project_skills",
        lambda **_: {"project_root": tmp_path / ".runtime" / "projects" / "proj1"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "generate_pack",
        lambda **_: {
            "pack_path": generated_pack_path,
            "dataset_path": generated_dataset_path,
            "case_dir": generated_case_dir,
        },
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_sample_workspaces",
        lambda **_: {},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_fetch_platform_health",
        lambda **_: {"status": "ok", "db": "healthy", "agents": {"active": 0}},
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_release_project_active_agents",
        lambda **_: {"released_count": 0, "released_agent_ids": []},
    )
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_await_platform_idle_state",
        lambda **_: {
            "baseline_active_agents": 0,
            "idle_recovered": True,
            "duration_sec": 0.0,
            "observations": [],
        },
    )

    with pytest.raises(ValueError, match="Sandbox benchmarks require either"):
        eval_run_live_benchmark.run_live_benchmark(
            benchmark="terminal-bench",
            source_path=tmp_path / "terminal.json",
            profile_path=tmp_path / "terminal-profile.json",
            output_root=tmp_path / "generated",
            pack_id="tb-live",
            display_name=None,
            label="live",
            metadata={},
            record_root=".artifacts/evals",
            project_id="proj1",
            api_base_url="http://127.0.0.1:8080",
            username="admin",
            password="admin123",
            workspace_root=None,
            workspace_map_path=None,
            room_id=None,
            room_name=None,
            report_limit=5,
            root=tmp_path,
        )


def test_run_live_benchmark_rematerializes_repo_sample_workspaces_for_sandbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated_pack_path = tmp_path / "generated" / "packs" / "tb-live.json"
    generated_case_dir = tmp_path / "generated" / "cases" / "tb-live"
    generated_dataset_path = tmp_path / "generated" / "datasets" / "tb-live.jsonl"
    sample_workspace_root = tmp_path / ".artifacts" / "evals" / "sample-workspaces"
    workspace_map_path = sample_workspace_root / "workspace-map.json"
    generated_pack_path.parent.mkdir(parents=True, exist_ok=True)
    generated_case_dir.mkdir(parents=True, exist_ok=True)
    generated_dataset_path.parent.mkdir(parents=True, exist_ok=True)
    sample_workspace_root.mkdir(parents=True, exist_ok=True)
    generated_pack_path.write_text("{}", encoding="utf-8")
    generated_dataset_path.write_text("", encoding="utf-8")
    (generated_case_dir / "case.json").write_text(
        json.dumps({"benchmark_case_id": "tb-1", "source_record": {"repo": "org/demo-repo"}}),
        encoding="utf-8",
    )

    captured_run_pack: dict[str, object] = {}
    materialize_calls: list[tuple[Path, Path]] = []

    monkeypatch.setattr(eval_run_live_benchmark, "_preflight_login", lambda **_: None)
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_document_skill_fixtures",
        lambda **_: {"output_root": tmp_path / "skill-fixtures"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_runtime_builtin_skills",
        lambda **_: {"output_root": tmp_path / ".runtime" / "skills"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_benchmark_project_skills",
        lambda **_: {"project_root": tmp_path / ".runtime" / "projects" / "proj1"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "generate_pack",
        lambda **_: {
            "pack_path": generated_pack_path,
            "dataset_path": generated_dataset_path,
            "case_dir": generated_case_dir,
        },
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_sample_workspaces",
        lambda **kwargs: (
            materialize_calls.append((kwargs["seed_root"], kwargs["output_root"])) or {
                "workspace_root": kwargs["output_root"],
                "workspace_map_path": kwargs["output_root"] / "workspace-map.json",
            }
        ),
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "run_pack",
        lambda **kwargs: (
            captured_run_pack.update(kwargs) or {
                "pack": {"pack_id": "tb-live"},
                "run": {"run_id": "tb-run", "record_root": ".artifacts/evals"},
                "summary": {"total": 1, "passed": 1, "failed": 0, "skipped": 0, "pass_rate": 100.0},
            }
        ),
    )
    monkeypatch.setattr(eval_run_live_benchmark, "build_history_report", lambda **_: "# report\n")
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_fetch_platform_health",
        lambda **_: {"status": "ok", "db": "healthy", "agents": {"active": 0}},
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_release_project_active_agents",
        lambda **_: {"released_count": 0, "released_agent_ids": []},
    )
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_await_platform_idle_state",
        lambda **_: {
            "baseline_active_agents": 0,
            "idle_recovered": True,
            "duration_sec": 0.0,
            "observations": [],
        },
    )

    eval_run_live_benchmark.run_live_benchmark(
        benchmark="terminal-bench",
        source_path=tmp_path / "terminal.json",
        profile_path=tmp_path / "terminal-profile.json",
        output_root=tmp_path / "generated",
        pack_id="tb-live",
        display_name=None,
        label="live",
        metadata={},
        record_root=".artifacts/evals",
        project_id="proj1",
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        workspace_root=None,
        workspace_map_path=str(workspace_map_path),
        room_id=None,
        room_name=None,
        report_limit=5,
        root=tmp_path,
    )

    assert materialize_calls == [
        (
            tmp_path / "evals" / "samples" / "workspace-seeds",
            sample_workspace_root,
        )
    ]
    assert captured_run_pack["root"] == tmp_path


def test_run_live_benchmark_materializes_repo_sample_workspaces_when_unspecified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated_pack_path = tmp_path / "generated" / "packs" / "tb-live.json"
    generated_case_dir = tmp_path / "generated" / "cases" / "tb-live"
    generated_dataset_path = tmp_path / "generated" / "datasets" / "tb-live.jsonl"
    generated_pack_path.parent.mkdir(parents=True, exist_ok=True)
    generated_case_dir.mkdir(parents=True, exist_ok=True)
    generated_dataset_path.parent.mkdir(parents=True, exist_ok=True)
    generated_pack_path.write_text("{}", encoding="utf-8")
    generated_dataset_path.write_text("", encoding="utf-8")
    (generated_case_dir / "case.json").write_text(
        json.dumps({"benchmark_case_id": "tb-1", "source_record": {"repo": "org/demo-repo"}}),
        encoding="utf-8",
    )

    captured_run_pack: dict[str, object] = {}
    materialize_calls: list[tuple[Path, Path]] = []

    monkeypatch.setattr(eval_run_live_benchmark, "_preflight_login", lambda **_: None)
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_document_skill_fixtures",
        lambda **_: {"output_root": tmp_path / "skill-fixtures"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_runtime_builtin_skills",
        lambda **_: {"output_root": tmp_path / ".runtime" / "skills"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_benchmark_project_skills",
        lambda **_: {"project_root": tmp_path / ".runtime" / "projects" / "proj1"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "generate_pack",
        lambda **_: {
            "pack_path": generated_pack_path,
            "dataset_path": generated_dataset_path,
            "case_dir": generated_case_dir,
        },
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_sample_workspaces",
        lambda **kwargs: (
            materialize_calls.append((kwargs["seed_root"], kwargs["output_root"])) or {
                "workspace_root": kwargs["output_root"],
                "workspace_map_path": kwargs["output_root"] / "workspace-map.json",
            }
        ),
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "run_pack",
        lambda **kwargs: (
            captured_run_pack.update(kwargs) or {
                "pack": {"pack_id": "tb-live"},
                "run": {"run_id": "tb-run", "record_root": ".artifacts/evals"},
                "summary": {"total": 1, "passed": 1, "failed": 0, "skipped": 0, "pass_rate": 100.0},
            }
        ),
    )
    monkeypatch.setattr(eval_run_live_benchmark, "build_history_report", lambda **_: "# report\n")
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_fetch_platform_health",
        lambda **_: {"status": "ok", "db": "healthy", "agents": {"active": 0}},
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_release_project_active_agents",
        lambda **_: {"released_count": 0, "released_agent_ids": []},
    )
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_await_platform_idle_state",
        lambda **_: {
            "baseline_active_agents": 0,
            "idle_recovered": True,
            "duration_sec": 0.0,
            "observations": [],
        },
    )

    eval_run_live_benchmark.run_live_benchmark(
        benchmark="terminal-bench",
        source_path=tmp_path / "terminal.json",
        profile_path=tmp_path / "terminal-profile.json",
        output_root=tmp_path / "generated",
        pack_id="tb-live",
        display_name=None,
        label="live",
        metadata={},
        record_root=".artifacts/evals",
        project_id="proj1",
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        workspace_root=None,
        workspace_map_path=None,
        room_id=None,
        room_name=None,
        report_limit=5,
        root=tmp_path,
    )

    sample_workspace_root = tmp_path / ".artifacts" / "evals" / "sample-workspaces"
    assert materialize_calls == [
        (
            tmp_path / "evals" / "samples" / "workspace-seeds",
            sample_workspace_root,
        )
    ]
    assert captured_run_pack["root"] == tmp_path


def test_run_live_benchmark_materializes_repo_sample_workspaces_for_keeper_web(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated_pack_path = tmp_path / "generated" / "packs" / "keeper-live.json"
    generated_case_dir = tmp_path / "generated" / "cases" / "keeper-live"
    generated_dataset_path = tmp_path / "generated" / "datasets" / "keeper-live.jsonl"
    generated_pack_path.parent.mkdir(parents=True, exist_ok=True)
    generated_case_dir.mkdir(parents=True, exist_ok=True)
    generated_dataset_path.parent.mkdir(parents=True, exist_ok=True)
    generated_pack_path.write_text("{}", encoding="utf-8")
    generated_dataset_path.write_text("", encoding="utf-8")
    (generated_case_dir / "case.json").write_text(
        json.dumps({"benchmark_case_id": "keeper-1", "prompt": "presentation-task-ready"}),
        encoding="utf-8",
    )

    captured_run_pack: dict[str, object] = {}
    materialize_calls: list[tuple[Path, Path]] = []

    monkeypatch.setattr(eval_run_live_benchmark, "_preflight_login", lambda **_: None)
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_document_skill_fixtures",
        lambda **_: {"output_root": tmp_path / "skill-fixtures"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_runtime_builtin_skills",
        lambda **_: {"output_root": tmp_path / ".runtime" / "skills"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_benchmark_project_skills",
        lambda **_: {"project_root": tmp_path / ".runtime" / "projects" / "proj1"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "generate_pack",
        lambda **_: {
            "pack_path": generated_pack_path,
            "dataset_path": generated_dataset_path,
            "case_dir": generated_case_dir,
        },
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_sample_workspaces",
        lambda **kwargs: (
            materialize_calls.append((kwargs["seed_root"], kwargs["output_root"])) or {
                "workspace_root": kwargs["output_root"],
                "workspace_map_path": kwargs["output_root"] / "workspace-map.json",
            }
        ),
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "run_pack",
        lambda **kwargs: (
            captured_run_pack.update(kwargs) or {
                "pack": {"pack_id": "keeper-live"},
                "run": {"run_id": "keeper-run", "record_root": ".artifacts/evals"},
                "summary": {"total": 1, "passed": 1, "failed": 0, "skipped": 0, "pass_rate": 100.0},
            }
        ),
    )
    monkeypatch.setattr(eval_run_live_benchmark, "build_history_report", lambda **_: "# report\n")
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_fetch_platform_health",
        lambda **_: {"status": "ok", "db": "healthy", "agents": {"active": 0}},
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_release_project_active_agents",
        lambda **_: {"released_count": 0, "released_agent_ids": []},
    )
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_await_platform_idle_state",
        lambda **_: {
            "baseline_active_agents": 0,
            "idle_recovered": True,
            "duration_sec": 0.0,
            "observations": [],
        },
    )

    eval_run_live_benchmark.run_live_benchmark(
        benchmark="keeper-web",
        source_path=tmp_path / "keeper.json",
        profile_path=tmp_path / "keeper-profile.json",
        output_root=tmp_path / "generated",
        pack_id="keeper-live",
        display_name=None,
        label="live",
        metadata={},
        record_root=".artifacts/evals",
        project_id="proj1",
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        workspace_root=None,
        workspace_map_path=None,
        room_id=None,
        room_name=None,
        report_limit=5,
        root=tmp_path,
    )

    sample_workspace_root = tmp_path / ".artifacts" / "evals" / "sample-workspaces"
    assert materialize_calls == [
        (
            tmp_path / "evals" / "samples" / "workspace-seeds",
            sample_workspace_root,
        )
    ]
    assert captured_run_pack["root"] == tmp_path


def test_run_live_benchmark_starts_browser_fixture_server_for_browser_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated_pack_path = tmp_path / "generated" / "packs" / "keeper-browser.json"
    generated_case_dir = tmp_path / "generated" / "cases" / "keeper-browser"
    generated_dataset_path = tmp_path / "generated" / "datasets" / "keeper-browser.jsonl"
    generated_pack_path.parent.mkdir(parents=True, exist_ok=True)
    generated_case_dir.mkdir(parents=True, exist_ok=True)
    generated_dataset_path.parent.mkdir(parents=True, exist_ok=True)
    generated_pack_path.write_text("{}", encoding="utf-8")
    generated_dataset_path.write_text("", encoding="utf-8")
    (generated_case_dir / "case.json").write_text(
        json.dumps(
            {
                "benchmark_case_id": "keeper-browser-1",
                "tool_contract": {
                    "expected_tools": ["browser_open_session", "browser_snapshot"],
                    "required_tool_invocations": {"browser_open_session": 1},
                },
            }
        ),
        encoding="utf-8",
    )

    browser_server_calls: list[Path] = []
    extension_activation_calls: list[tuple[str, str]] = []

    @contextmanager
    def _fake_browser_fixture_server(*, output_root: Path, port: int = 8765):
        del port
        browser_server_calls.append(output_root)
        yield output_root

    def _fake_ensure_builtin_extension_active_for_project(**kwargs: object) -> None:
        extension_activation_calls.append((str(kwargs["project_id"]), str(kwargs["extension_id"])))

    monkeypatch.setattr(eval_run_live_benchmark, "_preflight_login", lambda **_: None)
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_document_skill_fixtures",
        lambda **_: {"output_root": tmp_path / "skill-fixtures"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_runtime_builtin_skills",
        lambda **_: {"output_root": tmp_path / ".runtime" / "skills"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_benchmark_project_skills",
        lambda **_: {"project_root": tmp_path / ".runtime" / "projects" / "proj1"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "generate_pack",
        lambda **_: {
            "pack_path": generated_pack_path,
            "dataset_path": generated_dataset_path,
            "case_dir": generated_case_dir,
        },
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_sample_workspaces",
        lambda **_: {},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "browser_fixture_server",
        _fake_browser_fixture_server,
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_ensure_builtin_extension_active_for_project",
        _fake_ensure_builtin_extension_active_for_project,
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "run_pack",
        lambda **_: {
            "pack": {"pack_id": "keeper-browser"},
            "run": {"run_id": "keeper-browser-run", "record_root": ".artifacts/evals"},
            "summary": {"total": 1, "passed": 1, "failed": 0, "skipped": 0, "pass_rate": 100.0},
        },
    )
    monkeypatch.setattr(eval_run_live_benchmark, "build_history_report", lambda **_: "# report\n")
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_fetch_platform_health",
        lambda **_: {"status": "ok", "db": "healthy", "agents": {"active": 0}},
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_release_project_active_agents",
        lambda **_: {"released_count": 0, "released_agent_ids": []},
    )
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_await_platform_idle_state",
        lambda **_: {
            "baseline_active_agents": 0,
            "idle_recovered": True,
            "duration_sec": 0.0,
            "observations": [],
        },
    )

    eval_run_live_benchmark.run_live_benchmark(
        benchmark="keeper-web",
        source_path=tmp_path / "keeper-browser.jsonl",
        profile_path=tmp_path / "keeper-profile.json",
        output_root=tmp_path / "generated",
        pack_id="keeper-browser",
        display_name=None,
        label="live",
        metadata={},
        record_root=".artifacts/evals",
        project_id="proj1",
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        workspace_root=None,
        workspace_map_path=None,
        room_id=None,
        room_name=None,
        report_limit=5,
        root=tmp_path,
    )

    assert browser_server_calls == [tmp_path / ".artifacts" / "evals" / "browser-fixtures"]
    assert extension_activation_calls == [("proj1", "plugin.governed.browser")]


def test_run_live_benchmark_sets_search_fixture_env_for_search_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated_pack_path = tmp_path / "generated" / "packs" / "gaia-live-search.json"
    generated_case_dir = tmp_path / "generated" / "cases" / "gaia-live-search"
    generated_dataset_path = tmp_path / "generated" / "datasets" / "gaia-live-search.jsonl"
    generated_pack_path.parent.mkdir(parents=True, exist_ok=True)
    generated_case_dir.mkdir(parents=True, exist_ok=True)
    generated_dataset_path.parent.mkdir(parents=True, exist_ok=True)
    generated_pack_path.write_text("{}", encoding="utf-8")
    generated_dataset_path.write_text("", encoding="utf-8")
    (generated_case_dir / "case.json").write_text(
        json.dumps(
            {
                "benchmark_case_id": "gaia-search-1",
                "tool_contract": {
                    "expected_tools": ["search_live"],
                    "required_tool_invocations": {"search_live": 1},
                },
            }
        ),
        encoding="utf-8",
    )

    captured_env: dict[str, str | None] = {}

    monkeypatch.delenv("HIVE_LIVE_SEARCH_PROVIDER", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setattr(eval_run_live_benchmark, "_preflight_login", lambda **_: None)
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_document_skill_fixtures",
        lambda **_: {"output_root": tmp_path / "skill-fixtures"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_runtime_builtin_skills",
        lambda **_: {"output_root": tmp_path / ".runtime" / "skills"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_benchmark_project_skills",
        lambda **_: {"project_root": tmp_path / ".runtime" / "projects" / "proj1"},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "generate_pack",
        lambda **_: {
            "pack_path": generated_pack_path,
            "dataset_path": generated_dataset_path,
            "case_dir": generated_case_dir,
        },
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "materialize_sample_workspaces",
        lambda **_: {},
    )

    def _fake_run_pack(**_: object) -> dict[str, object]:
        captured_env["provider"] = os.getenv("HIVE_LIVE_SEARCH_PROVIDER")
        captured_env["fixture_path"] = os.getenv("HIVE_LIVE_SEARCH_FIXTURE_PATH")
        return {
            "pack": {"pack_id": "gaia-live-search"},
            "run": {"run_id": "gaia-live-search-run", "record_root": ".artifacts/evals"},
            "summary": {"total": 1, "passed": 1, "failed": 0, "skipped": 0, "pass_rate": 100.0},
        }

    monkeypatch.setattr(eval_run_live_benchmark, "run_pack", _fake_run_pack)
    monkeypatch.setattr(eval_run_live_benchmark, "build_history_report", lambda **_: "# report\n")
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_fetch_platform_health",
        lambda **_: {"status": "ok", "db": "healthy", "agents": {"active": 0}},
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_release_project_active_agents",
        lambda **_: {"released_count": 0, "released_agent_ids": []},
    )
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_await_platform_idle_state",
        lambda **_: {
            "baseline_active_agents": 0,
            "idle_recovered": True,
            "duration_sec": 0.0,
            "observations": [],
        },
    )

    eval_run_live_benchmark.run_live_benchmark(
        benchmark="gaia",
        source_path=tmp_path / "gaia-live-search.jsonl",
        profile_path=tmp_path / "gaia-profile.json",
        output_root=tmp_path / "generated",
        pack_id="gaia-live-search",
        display_name=None,
        label="live",
        metadata={},
        record_root=".artifacts/evals",
        project_id="proj1",
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        workspace_root=None,
        workspace_map_path=None,
        room_id=None,
        room_name=None,
        report_limit=5,
        root=tmp_path,
    )

    assert captured_env["provider"] == "fixture"
    assert captured_env["fixture_path"] == str(
        tmp_path / "evals" / "samples" / "search-fixtures" / "live-search-fixture.json"
    )


def test_await_platform_idle_state_recovers_once_active_count_returns_to_baseline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed_counts = iter((2, 1, 0))

    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_fetch_platform_health",
        lambda **_: {
            "status": "ok",
            "db": "healthy",
            "agents": {"active": next(observed_counts)},
        },
    )
    monkeypatch.setattr(eval_run_live_benchmark.time, "sleep", lambda _: None)

    result = eval_run_live_benchmark._await_platform_idle_state(
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        baseline_active_agents=0,
        timeout_sec=5.0,
        poll_interval_sec=0.0,
    )

    assert result["idle_recovered"] is True
    assert result["recovery_scope"] == "platform"
    assert [item["active_agents"] for item in result["observations"]] == [2, 1, 0]


def test_await_platform_idle_state_accepts_project_scoped_recovery_when_unrelated_agents_stay_active(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_fetch_platform_health",
        lambda **_: {"status": "ok", "db": "healthy", "agents": {"active": 20}},
    )
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_release_project_active_agents",
        lambda **_: {
            "released_count": 0,
            "released_agent_ids": [],
            "remaining_active_count": 0,
            "remaining_active_agent_ids": [],
        },
    )

    result = eval_run_live_benchmark._await_platform_idle_state(
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        baseline_active_agents=0,
        timeout_sec=5.0,
        poll_interval_sec=0.0,
        project_id="proj1",
    )

    assert result["idle_recovered"] is True
    assert result["recovery_scope"] == "project"
    assert result["observations"][0]["active_agents"] == 20
    assert result["observations"][0]["remaining_project_active_count"] == 0


def test_await_platform_idle_state_reports_timeout_when_active_count_stays_above_baseline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        eval_run_live_benchmark,
        "_fetch_platform_health",
        lambda **_: {"status": "ok", "db": "healthy", "agents": {"active": 1}},
    )
    monkeypatch.setattr(eval_run_live_benchmark.time, "sleep", lambda _: None)

    result = eval_run_live_benchmark._await_platform_idle_state(
        api_base_url="http://127.0.0.1:8080",
        username="admin",
        password="admin123",
        baseline_active_agents=0,
        timeout_sec=0.0,
        poll_interval_sec=0.0,
    )

    assert result["idle_recovered"] is False
    assert result["recovery_scope"] == "platform"
    assert result["observations"][-1]["active_agents"] == 1


def test_run_benchmark_suite_requires_project_id_when_live_enabled(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="project_id is required"):
        eval_benchmark_suite.run_benchmark_suite(
            project_id="",
            api_base_url="http://127.0.0.1:8080",
            sandbox_base_url="http://127.0.0.1:8091",
            username="admin",
            password="admin123",
        label="suite",
        metadata={},
        include_probes=False,
        agent_only=False,
        skip_live=False,
        skip_offline=False,
            record_root=tmp_path / ".artifacts" / "evals",
            generated_output_root=tmp_path / ".artifacts" / "evals" / "generated",
            sample_workspace_root=tmp_path / ".artifacts" / "evals" / "sample-workspaces",
            sample_workspace_seed_root=tmp_path / "seeds",
            sample_report_path=tmp_path / ".artifacts" / "evals" / "sample-benchmark-report.md",
            trend_report_path=tmp_path / ".artifacts" / "evals" / "benchmark-trend-report.md",
            report_limit=5,
            live_timeout_sec=30.0,
            ensure_local_services=True,
            keep_started_services=False,
            room_id=None,
            room_name=None,
            root=tmp_path,
        )


def test_run_benchmark_suite_offline_only_writes_reports(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    captured: dict[str, object] = {"pack_paths": []}

    def _fake_run_pack(**kwargs: object) -> dict[str, object]:
        captured["pack_paths"].append(str(kwargs["pack_path"]))
        pack_name = Path(str(kwargs["pack_path"])).stem
        return {
            "pack": {"pack_id": pack_name},
            "run": {"run_id": f"{pack_name}-run"},
            "summary": {"total": 4, "passed": 4, "failed": 0, "skipped": 0, "pass_rate": 100.0},
        }

    monkeypatch.setattr(eval_benchmark_suite, "run_pack", _fake_run_pack)
    monkeypatch.setattr(
        eval_benchmark_suite,
        "materialize_sample_workspaces",
        lambda **_: pytest.fail("live workspaces should not be materialized in offline-only mode"),
    )
    monkeypatch.setattr(
        eval_benchmark_suite,
        "run_live_benchmark",
        lambda **_: pytest.fail("live benchmark runner should not be called in offline-only mode"),
    )
    monkeypatch.setattr(
        eval_benchmark_suite,
        "build_sample_benchmark_report",
        lambda **_: "# sample report\n",
    )
    monkeypatch.setattr(
        eval_benchmark_suite,
        "build_benchmark_trend_report",
        lambda **_: "# trend report\n",
    )

    result = eval_benchmark_suite.run_benchmark_suite(
        project_id="",
        api_base_url="http://127.0.0.1:8080",
        sandbox_base_url="http://127.0.0.1:8091",
        username="admin",
        password="admin123",
        label="suite",
        metadata={"keeper_model": "demo"},
        include_probes=False,
        agent_only=False,
        skip_live=True,
        skip_offline=False,
        record_root=tmp_path / ".artifacts" / "evals",
        generated_output_root=tmp_path / ".artifacts" / "evals" / "generated",
        sample_workspace_root=tmp_path / ".artifacts" / "evals" / "sample-workspaces",
        sample_workspace_seed_root=tmp_path / "seeds",
        sample_report_path=tmp_path / ".artifacts" / "evals" / "sample-benchmark-report.md",
        trend_report_path=tmp_path / ".artifacts" / "evals" / "benchmark-trend-report.md",
        report_limit=5,
        live_timeout_sec=30.0,
        ensure_local_services=True,
        keep_started_services=False,
        room_id=None,
        room_name=None,
        root=tmp_path,
    )

    assert Path(result["sample_report_path"]).name == "sample-benchmark-report.md"
    assert Path(result["trend_report_path"]).name == "benchmark-trend-report.md"
    assert (
        tmp_path / ".artifacts" / "evals" / "sample-benchmark-report.md"
    ).read_text(encoding="utf-8") == "# sample report\n"
    assert (
        tmp_path / ".artifacts" / "evals" / "benchmark-trend-report.md"
    ).read_text(encoding="utf-8") == "# trend report\n"
    assert result["workspace_result"] is None
    assert [row["pack_id"] for row in result["offline_runs"]] == [
        "openhive-agent-scenarios",
        "openhive-dogfooding-core",
        "openhive-customer-signal-triage",
        "openhive-customer-delivery-risk",
    ]
    assert result["live_runs"] == []
    assert Path(tmp_path / result["suite_summary_path"]).exists()
    assert [Path(path).name for path in captured["pack_paths"]] == [
        "openhive-agent-scenarios.json",
        "openhive-dogfooding-core.json",
        "openhive-customer-signal-triage.json",
        "openhive-customer-delivery-risk.json",
    ]


def test_run_benchmark_suite_live_path_ensures_services_and_sets_timeout_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    observed: dict[str, object] = {"timeouts": []}

    monkeypatch.setattr(
        eval_benchmark_suite,
        "run_pack",
        lambda **kwargs: {
            "pack": {"pack_id": Path(str(kwargs["pack_path"])).stem},
            "run": {"run_id": "offline-run"},
            "summary": {"total": 4, "passed": 4, "failed": 0, "skipped": 0, "pass_rate": 100.0},
        },
    )
    monkeypatch.setattr(
        eval_benchmark_suite,
        "ensure_services_ready",
        lambda **kwargs: observed.setdefault("service_specs", kwargs["specs"]) or [],
    )
    monkeypatch.setattr(
        eval_benchmark_suite,
        "stop_managed_services",
        lambda managed: observed.setdefault("stopped", managed),
    )
    monkeypatch.setattr(
        eval_benchmark_suite,
        "materialize_sample_workspaces",
        lambda **_: {
            "workspace_root": tmp_path / ".artifacts" / "evals" / "sample-workspaces",
            "manifest_path": tmp_path / ".artifacts" / "evals" / "sample-workspaces" / "manifest.json",
            "workspace_map_path": tmp_path / ".artifacts" / "evals" / "sample-workspaces" / "workspace-map.json",
            "workspace_count": 1,
        },
    )

    def _fake_run_live_benchmark(**kwargs: object) -> dict[str, object]:
        observed["timeouts"].append(os.environ.get("HIVE_EVAL_TIMEOUT_SEC"))
        return {
            "pack_id": kwargs["pack_id"],
            "run_id": f"{kwargs['pack_id']}-run",
            "summary": {"total": 1, "passed": 1, "failed": 0, "skipped": 0, "pass_rate": 100.0},
            "history_report_path": str(tmp_path / f"{kwargs['pack_id']}.md"),
        }

    monkeypatch.setattr(eval_benchmark_suite, "run_live_benchmark", _fake_run_live_benchmark)
    monkeypatch.setattr(eval_benchmark_suite, "build_sample_benchmark_report", lambda **_: "# sample report\n")
    monkeypatch.setattr(eval_benchmark_suite, "build_benchmark_trend_report", lambda **_: "# trend report\n")

    result = eval_benchmark_suite.run_benchmark_suite(
        project_id="proj-demo",
        api_base_url="http://127.0.0.1:8080",
        sandbox_base_url="http://127.0.0.1:8091",
        username="admin",
        password="admin123",
        label="suite",
        metadata={},
        include_probes=True,
        agent_only=False,
        skip_live=False,
        skip_offline=False,
        record_root=tmp_path / ".artifacts" / "evals",
        generated_output_root=tmp_path / ".artifacts" / "evals" / "generated",
        sample_workspace_root=tmp_path / ".artifacts" / "evals" / "sample-workspaces",
        sample_workspace_seed_root=tmp_path / "seeds",
        sample_report_path=tmp_path / ".artifacts" / "evals" / "sample-benchmark-report.md",
        trend_report_path=tmp_path / ".artifacts" / "evals" / "benchmark-trend-report.md",
        report_limit=5,
        live_timeout_sec=45.0,
        ensure_local_services=True,
        keep_started_services=False,
        room_id=None,
        room_name=None,
        root=tmp_path,
    )

    service_specs = observed["service_specs"]
    assert [spec.name for spec in service_specs] == ["backend", "sandbox"]
    assert observed["timeouts"] == ["45.0"] * 8
    assert os.environ.get("HIVE_EVAL_TIMEOUT_SEC") != "45.0"
    assert [row["pack_id"] for row in result["offline_runs"]] == [
        "openhive-agent-scenarios",
        "openhive-dogfooding-core",
        "openhive-customer-signal-triage",
        "openhive-customer-delivery-risk",
    ]
    assert len(result["live_runs"]) == 8


def test_run_benchmark_suite_agent_only_skips_workspace_materialization(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    observed: dict[str, object] = {"pack_ids": []}

    monkeypatch.setattr(
        eval_benchmark_suite,
        "run_pack",
        lambda **kwargs: {
            "pack": {"pack_id": Path(str(kwargs["pack_path"])).stem},
            "run": {"run_id": "offline-run"},
            "summary": {"total": 4, "passed": 4, "failed": 0, "skipped": 0, "pass_rate": 100.0},
        },
    )
    monkeypatch.setattr(eval_benchmark_suite, "ensure_services_ready", lambda **_: [])
    monkeypatch.setattr(
        eval_benchmark_suite,
        "materialize_sample_workspaces",
        lambda **_: pytest.fail("agent-only mode should not materialize sandbox workspaces"),
    )

    def _fake_run_live_benchmark(**kwargs: object) -> dict[str, object]:
        observed["pack_ids"].append(kwargs["pack_id"])
        return {
            "pack_id": kwargs["pack_id"],
            "run_id": f"{kwargs['pack_id']}-run",
            "summary": {"total": 1, "passed": 1, "failed": 0, "skipped": 0, "pass_rate": 100.0},
            "history_report_path": str(tmp_path / f"{kwargs['pack_id']}.md"),
        }

    monkeypatch.setattr(eval_benchmark_suite, "run_live_benchmark", _fake_run_live_benchmark)
    monkeypatch.setattr(eval_benchmark_suite, "build_sample_benchmark_report", lambda **_: "# sample report\n")
    monkeypatch.setattr(eval_benchmark_suite, "build_benchmark_trend_report", lambda **_: "# trend report\n")

    result = eval_benchmark_suite.run_benchmark_suite(
        project_id="proj-demo",
        api_base_url="http://127.0.0.1:8080",
        sandbox_base_url="http://127.0.0.1:8091",
        username="admin",
        password="admin123",
        label="suite-agent",
        metadata={},
        include_probes=True,
        agent_only=True,
        skip_live=False,
        skip_offline=False,
        record_root=tmp_path / ".artifacts" / "evals",
        generated_output_root=tmp_path / ".artifacts" / "evals" / "generated",
        sample_workspace_root=tmp_path / ".artifacts" / "evals" / "sample-workspaces",
        sample_workspace_seed_root=tmp_path / "seeds",
        sample_report_path=tmp_path / ".artifacts" / "evals" / "sample-benchmark-report.md",
        trend_report_path=tmp_path / ".artifacts" / "evals" / "benchmark-trend-report.md",
        report_limit=5,
        live_timeout_sec=45.0,
        ensure_local_services=True,
        keep_started_services=False,
        room_id=None,
        room_name=None,
        root=tmp_path,
    )

    assert result["workspace_result"] is None
    assert [row["pack_id"] for row in result["offline_runs"]] == [
        "openhive-agent-scenarios",
        "openhive-dogfooding-core",
        "openhive-customer-signal-triage",
        "openhive-customer-delivery-risk",
    ]
    assert observed["pack_ids"] == [
        "gaia-smoke-samples",
        "gaia-tool-use-samples",
        "keeper-web-smoke-samples",
        "keeper-web-tool-use-samples",
        "gaia-memory-probes",
    ]


def test_reference_text_judge_uses_latest_reply(tmp_path: Path) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(json.dumps({"reference_answer": "OpenHive is green"}), encoding="utf-8")
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps({"latest_reply": {"content_text": "OpenHive is green today."}}),
        encoding="utf-8",
    )

    result = eval_reference_text.judge(case_file=case_path, output_file=output_path, mode="contains")
    assert result["status"] == "passed"


def test_tool_contract_judge_requires_expected_tools_and_invocation_counts(tmp_path: Path) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "reference_answer": "command-audit-complete",
                "tool_contract": {
                    "min_tool_calls": 3,
                    "expected_tools": ["discover_capabilities", "run_project_command"],
                    "required_tool_invocations": {"run_project_command": 2},
                    "required_run_events": [
                        {
                            "event_type": "tool_batch_completed",
                            "payload": {
                                "tool_count": 3,
                            },
                        }
                    ],
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "latest_reply": {"content_text": "command-audit-complete"},
                "run_detail": {
                    "tool_calls": 3,
                    "events": [
                        {
                            "event_type": "tool_batch_completed",
                            "payload": {"tool_count": 3},
                        }
                    ],
                },
                "trace_detail": {
                    "spans": [
                        {"operation": "tool.execute", "attributes": {"tool_name": "discover_capabilities"}},
                        {"operation": "tool.execute", "attributes": {"tool_name": "run_project_command"}},
                        {"operation": "tool.execute", "attributes": {"tool_name": "run_project_command"}},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    result = eval_tool_contract.judge(case_file=case_path, output_file=output_path, mode="contains")
    assert result["status"] == "passed"
    assert result["run_event_summary"]["event_types"] == ["tool_batch_completed"]


def test_tool_contract_judge_aggregates_multi_turn_tool_usage(tmp_path: Path) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "reference_answer": "cedar-ops",
                "tool_contract": {
                    "min_tool_calls": 2,
                    "expected_tools": ["list_assigned_skills", "recall_memory"],
                    "required_tool_invocations": {"list_assigned_skills": 1, "recall_memory": 1},
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "latest_reply": {"content_text": "cedar-ops"},
                "conversation_turns": [
                    {
                        "run_detail": {"tool_calls": 1},
                        "trace_detail": {
                            "spans": [
                                {"operation": "tool.execute", "attributes": {"tool_name": "list_assigned_skills"}}
                            ]
                        },
                    },
                    {
                        "run_detail": {"tool_calls": 1},
                        "trace_detail": {
                            "spans": [{"operation": "tool.execute", "attributes": {"tool_name": "recall_memory"}}]
                        },
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    result = eval_tool_contract.judge(case_file=case_path, output_file=output_path, mode="contains")
    assert result["status"] == "passed"


def test_tool_contract_judge_exact_mode_rejects_extra_reply_text(tmp_path: Path) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "reference_answer": "presentation-task-ready",
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "latest_reply": {
                    "content_text": "The task is still running.\n\npresentation-task-ready",
                }
            }
        ),
        encoding="utf-8",
    )

    result = eval_tool_contract.judge(case_file=case_path, output_file=output_path, mode="exact")
    assert result["status"] == "failed"
    assert "reference_answer_mismatch" in result["failures"]


def test_tool_contract_judge_validates_dev_task_contract_and_workspace_artifacts(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    (workspace / "deliverables").mkdir(parents=True, exist_ok=True)
    (workspace / "sources").mkdir(parents=True, exist_ok=True)
    (workspace / "scripts").mkdir(parents=True, exist_ok=True)
    eval_document_fixtures._write_pptx(workspace / "deliverables" / "launch-review.pptx")
    (workspace / "sources" / "deck-input.json").write_text(
        json.dumps(
            {
                "title": "Launch Review",
                "codename": "MAPLE-DELTA",
                "owner": "Tariq",
                "launch_window": "13:45 UTC",
                "status": "green",
                "decision": "Ship the beta",
            },
            indent=2,
            ensure_ascii=True,
        )
        + "\n",
        encoding="utf-8",
    )
    (workspace / "scripts" / "build_launch_deck.py").write_text("print('deck builder')\n", encoding="utf-8")
    (workspace / "scripts" / "validate_launch_deck.py").write_text("print('VALID')\n", encoding="utf-8")

    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "reference_answer": "presentation-task-ready",
                "tool_contract": {
                    "min_tool_calls": 2,
                    "expected_tools": ["start_dev_task", "get_dev_task_status"],
                    "required_tool_invocations": {"start_dev_task": 1, "get_dev_task_status": 1},
                    "max_tool_invocations": {
                        "start_dev_task": 3,
                        "get_dev_task_status": 3,
                        "discover_capabilities": 1,
                    },
                },
                "dev_task_contract": {
                    "expected_status": "awaiting_approval",
                    "required_target_paths": ["scripts/build_launch_deck.py", "deliverables/launch-review.pptx"],
                    "required_acceptance_criteria": [
                        "python3 scripts/validate_launch_deck.py exits 0.",
                        "deliverables/launch-review.pptx exists and contains the expected slide text.",
                    ],
                    "required_workspace_files": [
                        "scripts/build_launch_deck.py",
                        "deliverables/launch-review.pptx",
                        "sources/deck-input.json",
                    ],
                    "json_files": {
                        "sources/deck-input.json": {
                            "title": "Launch Review",
                            "codename": "MAPLE-DELTA",
                            "owner": "Tariq",
                            "launch_window": "13:45 UTC",
                            "status": "green",
                            "decision": "Ship the beta",
                        }
                    },
                    "pptx_expectations": {
                        "deliverables/launch-review.pptx": [
                            "Launch Review",
                            "Owner: Tariq",
                            "Launch window: 13:45 UTC",
                            "Status: green",
                        ]
                    },
                    "command_checks": [
                        {
                            "command": [sys.executable, "scripts/validate_launch_deck.py"],
                            "expected_returncode": 0,
                            "stdout_contains": "VALID",
                        }
                    ],
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "latest_reply": {"content_text": "presentation-task-ready"},
                "run_detail": {"tool_calls": 2},
                "trace_detail": {
                    "spans": [
                        {"operation": "tool.execute", "attributes": {"tool_name": "start_dev_task"}},
                        {"operation": "tool.execute", "attributes": {"tool_name": "get_dev_task_status"}},
                    ]
                },
                "dev_tasks": [
                    {
                        "task_id": "task_1",
                        "created": {
                            "status": "queued",
                            "workspace_path": str(workspace),
                            "target_paths": ["scripts/build_launch_deck.py", "deliverables/launch-review.pptx"],
                            "acceptance_criteria": [
                                "python3 scripts/validate_launch_deck.py exits 0",
                                "deliverables/launch-review.pptx exists and contains the expected slide text",
                            ],
                        },
                        "final": {"status": "awaiting_approval", "workspace_path": str(workspace)},
                        "artifacts": [{"artifact_id": "patch-1", "kind": "patch"}],
                        "artifact_contents": [{"artifact_id": "patch-1", "kind": "patch", "content": "diff --git"}],
                        "target_paths": ["scripts/build_launch_deck.py", "deliverables/launch-review.pptx"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = eval_tool_contract.judge(case_file=case_path, output_file=output_path, mode="contains")
    assert result["status"] == "passed"


def test_tool_contract_judge_fails_when_tool_maximums_are_exceeded(tmp_path: Path) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "reference_answer": "presentation-task-ready",
                "tool_contract": {
                    "min_tool_calls": 2,
                    "expected_tools": ["start_dev_task", "get_dev_task_status"],
                    "required_tool_invocations": {"start_dev_task": 1, "get_dev_task_status": 1},
                    "max_tool_invocations": {
                        "start_dev_task": 3,
                        "get_dev_task_status": 3,
                        "discover_capabilities": 1,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "latest_reply": {"content_text": "presentation-task-ready"},
                "run_detail": {"tool_calls": 8},
                "trace_detail": {
                    "spans": [
                        {"operation": "tool.execute", "attributes": {"tool_name": "start_dev_task"}},
                        {"operation": "tool.execute", "attributes": {"tool_name": "start_dev_task"}},
                        {"operation": "tool.execute", "attributes": {"tool_name": "start_dev_task"}},
                        {"operation": "tool.execute", "attributes": {"tool_name": "get_dev_task_status"}},
                        {"operation": "tool.execute", "attributes": {"tool_name": "get_dev_task_status"}},
                        {"operation": "tool.execute", "attributes": {"tool_name": "get_dev_task_status"}},
                        {"operation": "tool.execute", "attributes": {"tool_name": "discover_capabilities"}},
                        {"operation": "tool.execute", "attributes": {"tool_name": "discover_capabilities"}},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    result = eval_tool_contract.judge(case_file=case_path, output_file=output_path, mode="contains")
    assert result["status"] == "failed"
    assert "max_tool_invocations_exceeded" in result["failures"]


def test_tool_contract_judge_uses_trace_count_when_run_detail_undercounts(tmp_path: Path) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "reference_answer": "query-double-audit-complete",
                "tool_contract": {
                    "min_tool_calls": 2,
                    "expected_tools": ["query_data"],
                    "required_tool_invocations": {"query_data": 2},
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "latest_reply": {"content_text": "query-double-audit-complete"},
                "run_detail": {"tool_calls": 1},
                "trace_detail": {
                    "spans": [
                        {"operation": "tool.execute", "attributes": {"tool_name": "query_data"}},
                        {"operation": "tool.execute", "attributes": {"tool_name": "query_data"}},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    result = eval_tool_contract.judge(case_file=case_path, output_file=output_path, mode="contains")
    assert result["status"] == "passed"
    assert result["tool_summary"]["total_tool_calls"] == 2


def test_tool_contract_judge_fails_when_search_live_trace_is_missing(tmp_path: Path) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "reference_answer": "SEARCH-LIVE-FIXTURE-OMEGA",
                "tool_contract": {
                    "min_tool_calls": 1,
                    "expected_tools": ["search_live"],
                    "required_tool_invocations": {"search_live": 1},
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "latest_reply": {"content_text": "SEARCH-LIVE-FIXTURE-OMEGA"},
                "run_detail": {"tool_calls": 0},
                "trace_detail": {"spans": []},
            }
        ),
        encoding="utf-8",
    )

    result = eval_tool_contract.judge(case_file=case_path, output_file=output_path, mode="exact")

    assert result["status"] == "failed"
    assert "missing_expected_tools" in result["failures"]


def test_tool_contract_judge_fails_when_required_run_events_are_missing(tmp_path: Path) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "reference_answer": "docs.tavily.com",
                "tool_contract": {
                    "min_tool_calls": 1,
                    "expected_tools": ["search_live"],
                    "required_tool_invocations": {"search_live": 1},
                    "required_run_events": [
                        {
                            "event_type": "search_tool_action",
                            "payload": {
                                "provider": "tavily",
                                "query": "site:docs.tavily.com Tavily Docs usage",
                                "success": True,
                            },
                        }
                    ],
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "latest_reply": {"content_text": "docs.tavily.com"},
                "run_detail": {
                    "tool_calls": 1,
                    "events": [
                        {
                            "event_type": "search_tool_action",
                            "payload": {
                                "provider": "fixture",
                                "query": "openhive fixture search proof token",
                                "success": True,
                            },
                        }
                    ],
                },
                "trace_detail": {
                    "spans": [
                        {"operation": "tool.execute", "attributes": {"tool_name": "search_live"}},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    result = eval_tool_contract.judge(case_file=case_path, output_file=output_path, mode="exact")

    assert result["status"] == "failed"
    assert "required_run_events_not_met" in result["failures"]


def test_workspace_artifact_judge_validates_exact_json_yaml_and_command_checks(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    (workspace / "deliverables").mkdir(parents=True, exist_ok=True)
    (workspace / "scripts").mkdir(parents=True, exist_ok=True)
    (workspace / "deliverables" / "release-report.md").write_text(
        "# Release Report\n\n- Codename: MAPLE-DELTA\n",
        encoding="utf-8",
    )
    (workspace / "deliverables" / "manifest.json").write_text(
        json.dumps({"codename": "MAPLE-DELTA", "owner": "Tariq"}, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )
    (workspace / "deliverables" / "incident-summary.yaml").write_text(
        "service: checkout\nowner: ops\n",
        encoding="utf-8",
    )
    (workspace / "scripts" / "check.py").write_text(
        "print('VALID')\n",
        encoding="utf-8",
    )

    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "metadata": {"expected_status": "applied"},
                "artifact_expectations": {
                    "required_files": ["deliverables/release-report.md"],
                    "exact_files": {
                        "deliverables/release-report.md": "# Release Report\n\n- Codename: MAPLE-DELTA\n"
                    },
                    "json_files": {
                        "deliverables/manifest.json": {"codename": "MAPLE-DELTA", "owner": "Tariq"}
                    },
                    "yaml_files": {
                        "deliverables/incident-summary.yaml": {"service": "checkout", "owner": "ops"}
                    },
                    "command_checks": [
                        {
                            "command": [sys.executable, "scripts/check.py"],
                            "expected_returncode": 0,
                            "stdout_contains": "VALID",
                        }
                    ],
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "workspace_path": str(workspace),
                "final": {"status": "applied"},
            }
        ),
        encoding="utf-8",
    )

    result = eval_workspace_artifact.judge(case_file=case_path, output_file=output_path)
    assert result["status"] == "passed"


def test_workspace_artifact_judge_applies_patch_when_status_is_awaiting_approval(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    (workspace / "deliverables").mkdir(parents=True, exist_ok=True)
    (workspace / "deliverables" / "report.md").write_text("old\n", encoding="utf-8")

    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "metadata": {"expected_status": "awaiting_approval"},
                "artifact_expectations": {
                    "exact_files": {"deliverables/report.md": "new\n"}
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "workspace_path": str(workspace),
                "final": {"status": "awaiting_approval"},
                "artifact_contents": [
                    {
                        "artifact_id": "patch-1",
                        "kind": "patch",
                        "encoding": "utf-8",
                        "content": (
                            "diff --git a/deliverables/report.md b/deliverables/report.md\n"
                            "index 3367afd..3e75765 100644\n"
                            "--- a/deliverables/report.md\n"
                            "+++ b/deliverables/report.md\n"
                            "@@ -1 +1 @@\n"
                            "-old\n"
                            "+new\n"
                        ),
                        "size_bytes": 0,
                        "metadata": {},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = eval_workspace_artifact.judge(case_file=case_path, output_file=output_path)
    assert result["status"] == "passed"


def test_workspace_artifact_judge_applies_new_file_patch_when_git_apply_rejects_dev_null(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    (workspace / "sources").mkdir(parents=True, exist_ok=True)
    (workspace / "sources" / "launch-notes.txt").write_text("launch\n", encoding="utf-8")

    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "metadata": {"expected_status": "awaiting_approval"},
                "artifact_expectations": {
                    "exact_files": {
                        "deliverables/release-report.md": "# Release Report\n\n- Codename: MAPLE-DELTA\n"
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "workspace_path": str(workspace),
                "final": {"status": "awaiting_approval"},
                "artifact_contents": [
                    {
                        "artifact_id": "patch-1",
                        "kind": "patch",
                        "encoding": "utf-8",
                        "content": (
                            "diff --git a/deliverables/release-report.md b/deliverables/release-report.md\n"
                            "--- /dev/null\n"
                            "+++ b/deliverables/release-report.md\n"
                            "@@ -0,0 +1,3 @@\n"
                            "+# Release Report\n"
                            "+\n"
                            "+- Codename: MAPLE-DELTA\n"
                        ),
                        "size_bytes": 0,
                        "metadata": {},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = eval_workspace_artifact.judge(case_file=case_path, output_file=output_path)
    assert result["status"] == "passed"


def test_workspace_artifact_judge_overlays_target_files_from_final_workspace(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    final_workspace = tmp_path / "final-workspace"
    for root in (workspace, final_workspace):
        (root / "scripts").mkdir(parents=True, exist_ok=True)
        (root / "deliverables").mkdir(parents=True, exist_ok=True)

    (workspace / "scripts" / "build_launch_deck.py").write_text("print('placeholder')\n", encoding="utf-8")
    (final_workspace / "scripts" / "build_launch_deck.py").write_text("print('launch deck ready')\n", encoding="utf-8")
    (final_workspace / "deliverables" / "launch-review.pptx").write_bytes(b"PK\x03\x04pptx-demo")

    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "metadata": {"expected_status": "awaiting_approval"},
                "source_record": {
                    "target_paths": [
                        "scripts/build_launch_deck.py",
                        "deliverables/launch-review.pptx",
                    ]
                },
                "artifact_expectations": {
                    "exact_files": {
                        "scripts/build_launch_deck.py": "print('launch deck ready')\n",
                    },
                    "required_files": ["deliverables/launch-review.pptx"],
                },
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "workspace_path": str(workspace),
                "final": {
                    "status": "awaiting_approval",
                    "workspace_path": str(final_workspace),
                },
                "artifact_contents": [
                    {
                        "artifact_id": "patch-1",
                        "kind": "patch",
                        "encoding": "utf-8",
                        "content": (
                            "diff --git a/scripts/build_launch_deck.py b/scripts/build_launch_deck.py\n"
                            "index 297f9c5..85812f9 100644\n"
                            "--- a/scripts/build_launch_deck.py\n"
                            "+++ b/scripts/build_launch_deck.py\n"
                            "@@ -1 +1 @@\n"
                            "-print('placeholder')\n"
                            "+print('launch deck ready')\n"
                        ),
                        "size_bytes": 0,
                        "metadata": {},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = eval_workspace_artifact.judge(case_file=case_path, output_file=output_path)
    assert result["status"] == "passed"


def test_workspace_artifact_judge_validates_pptx_expectations(tmp_path: Path) -> None:
    case_path = tmp_path / "case.json"
    case_path.write_text(
        json.dumps(
            {
                "metadata": {"expected_status": "applied"},
                "artifact_expectations": {
                    "required_files": ["deliverables/launch-review.pptx"],
                    "pptx_expectations": {
                        "deliverables/launch-review.pptx": [
                            "Launch Review",
                            "Owner: Tariq",
                            "Launch window: 13:45 UTC",
                            "Status: green",
                        ]
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    workspace = tmp_path / "workspace"
    (workspace / "deliverables").mkdir(parents=True, exist_ok=True)
    eval_document_fixtures._write_pptx(workspace / "deliverables" / "launch-review.pptx")
    output_path = tmp_path / "output.json"
    output_path.write_text(
        json.dumps(
            {
                "workspace_path": str(workspace),
                "final": {"status": "applied"},
            }
        ),
        encoding="utf-8",
    )

    result = eval_workspace_artifact.judge(case_file=case_path, output_file=output_path)
    assert result["status"] == "passed"
    assert result["failures"] == []


def test_task_status_judge_requires_allowed_status(tmp_path: Path) -> None:
    output_path = tmp_path / "output.json"
    output_path.write_text(json.dumps({"final": {"status": "applied"}}), encoding="utf-8")
    result = eval_task_status.judge(output_file=output_path, allowed_statuses={"applied"})
    assert result["status"] == "passed"
