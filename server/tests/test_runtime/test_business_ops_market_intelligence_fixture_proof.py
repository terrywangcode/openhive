"""Tests for the Market Intelligence fixture proof script helpers."""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = REPO_ROOT / "scripts" / "demo" / "run_business_ops_market_intelligence_fixture_proof.py"

_SPEC = importlib.util.spec_from_file_location("run_business_ops_market_intelligence_fixture_proof", SCRIPT_PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
market_proof = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = market_proof
_SPEC.loader.exec_module(market_proof)


@dataclass(frozen=True)
class _Run:
    proposal_id: int | None


@dataclass(frozen=True)
class _Result:
    pack_runs: tuple[_Run, ...]


def test_first_proposal_run_returns_proposal_run() -> None:
    result = _Result(pack_runs=(_Run(proposal_id=None), _Run(proposal_id=42)))

    run = market_proof._first_proposal_run(result, "fixture proposal")

    assert run.proposal_id == 42


def test_payload_value_reads_work_run_kind_without_exposing_payloads() -> None:
    metadata = {
        "proposed_action": {
            "payload": {
                "run_kind": "market_intelligence_report",
                "secret_like_context": "sk-live-should-not-be-used",
            }
        }
    }

    assert market_proof._payload_value(metadata, "run_kind") == "market_intelligence_report"
    assert market_proof._payload_value(metadata, "missing") is None
