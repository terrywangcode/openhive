"""Tests for the reusable Customer & Delivery Risk benchmark runner."""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path
from types import ModuleType


def _load_benchmark_module() -> ModuleType:
    repo_root = Path(__file__).resolve().parents[3]
    module_path = repo_root / "scripts" / "evals" / "run_customer_delivery_risk_benchmark.py"
    spec = importlib.util.spec_from_file_location("run_customer_delivery_risk_benchmark", module_path)
    if spec is None or spec.loader is None:
        raise AssertionError("failed to load benchmark module")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_customer_delivery_risk_benchmark_passes_seed_corpus(tmp_path: Path) -> None:
    module = _load_benchmark_module()
    repo_root = Path(__file__).resolve().parents[3]
    output_path = tmp_path / "scorecard.json"

    exit_code = asyncio.run(
        module.run_benchmark(
            corpus_path=repo_root / "evals" / "datasets" / "customer_delivery_risk_v1.jsonl",
            thresholds_path=repo_root / "evals" / "thresholds" / "customer_delivery_risk_v1.yml",
            output_json_path=output_path,
        )
    )

    assert exit_code == 0
    assert output_path.exists()
    assert '"passed": true' in output_path.read_text(encoding="utf-8")
