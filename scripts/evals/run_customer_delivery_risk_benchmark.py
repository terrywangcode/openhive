#!/usr/bin/env python3
"""Run the deterministic Customer & Delivery Risk benchmark corpus.

The benchmark uses current operational-action pack code and an in-memory scoped
DB so it can run in CI without live Feishu/DingTalk/CRM systems.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
SERVER_ROOT = REPO_ROOT / "server"
for path in (SERVER_ROOT, REPO_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from hive.governance.operational_actions import (  # noqa: E402
    OperationalActionRuleProcessor,
    load_demo_pack,
    parse_operational_action_metadata,
)

JsonObject = dict[str, object]


@dataclass(frozen=True)
class BenchmarkCase:
    case_id: str
    title: str
    raw_content: str
    sender: str
    subject_kind: str
    subject_label: str
    expected_is_risk: bool
    expected_rule_id: str | None
    expected_severity: str | None
    expected_action_type: str | None
    must_catch: bool


class MemoryScopedDB:
    def __init__(self, signal: JsonObject) -> None:
        self.signals: list[JsonObject] = [signal]
        self.changes: list[JsonObject] = []
        self.findings: list[JsonObject] = []
        self.proposals: list[JsonObject] = []
        self.executions: list[JsonObject] = []
        self.audit_events: list[JsonObject] = []
        self.updated_signal_ids: list[int] = []
        self._next_change_id = 1000
        self._next_finding_id = 2000
        self._next_proposal_id = 3000
        self._next_execution_id = 4000
        self._next_audit_event_id = 5000

    async def query(self, table: str, **filters: object) -> list[JsonObject]:
        if table == "signal_queue":
            rows = self.signals
        elif table == "agent_changes":
            rows = self.changes
        elif table == "operational_findings":
            rows = self.findings
        elif table == "operational_action_proposals":
            rows = self.proposals
        elif table == "operational_action_executions":
            rows = self.executions
        elif table == "operational_action_audit_events":
            rows = self.audit_events
        else:
            raise AssertionError(f"unexpected table {table}")
        return [row for row in rows if all(row.get(key) == value for key, value in filters.items())]

    async def insert(self, table: str, **data: object) -> JsonObject:
        if table == "agent_changes":
            row: JsonObject = {"id": self._next_change_id, **data}
            self._next_change_id += 1
            self.changes.append(row)
            return row
        if table == "operational_findings":
            row = {"id": self._next_finding_id, **data}
            self._next_finding_id += 1
            self.findings.append(row)
            return row
        if table == "operational_action_proposals":
            row = {"id": self._next_proposal_id, **data}
            self._next_proposal_id += 1
            self.proposals.append(row)
            return row
        if table == "operational_action_executions":
            row = {"id": self._next_execution_id, **data}
            self._next_execution_id += 1
            self.executions.append(row)
            return row
        if table == "operational_action_audit_events":
            row = {"id": self._next_audit_event_id, **data}
            self._next_audit_event_id += 1
            self.audit_events.append(row)
            return row
        raise AssertionError(f"unexpected insert table {table}")

    async def update_one(self, table: str, row_id: object, **data: object) -> None:
        if table == "signal_queue":
            self.updated_signal_ids.append(int(row_id))
            for signal in self.signals:
                if signal.get("id") == row_id:
                    signal.update(data)
                    return
            raise AssertionError(f"missing signal {row_id}")
        if table == "operational_action_proposals":
            for proposal in self.proposals:
                if proposal.get("id") == row_id:
                    proposal.update(data)
                    return
            raise AssertionError(f"missing proposal {row_id}")
        if table == "operational_action_executions":
            for execution in self.executions:
                if execution.get("id") == row_id:
                    execution.update(data)
                    return
            raise AssertionError(f"missing execution {row_id}")
        raise AssertionError(f"unexpected update table {table}")


async def run_benchmark(
    *,
    corpus_path: Path,
    thresholds_path: Path | None,
    output_json_path: Path | None,
) -> int:
    cases = _load_cases(corpus_path)
    thresholds = _load_thresholds(thresholds_path)
    pack = load_demo_pack("customer_signal_triage")
    case_results: list[JsonObject] = []

    for index, case in enumerate(cases, start=1):
        db = MemoryScopedDB(_signal_for_case(case, signal_id=index))
        processor = OperationalActionRuleProcessor(project_id="benchmark_project", db=cast(object, db))
        await processor.process_pack(pack)
        case_results.append(_score_case(case, db.changes))

    scorecard = _build_scorecard(case_results, thresholds=thresholds)
    report: JsonObject = {
        "benchmark": "customer_delivery_risk",
        "corpus": str(corpus_path),
        "case_count": len(cases),
        "metrics": scorecard["metrics"],
        "thresholds": thresholds,
        "passed": scorecard["passed"],
        "failures": scorecard["failures"],
        "cases": case_results,
    }
    if output_json_path is not None:
        output_json_path.parent.mkdir(parents=True, exist_ok=True)
        output_json_path.write_text(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if scorecard["passed"] else 1


def _signal_for_case(case: BenchmarkCase, *, signal_id: int) -> JsonObject:
    return {
        "id": signal_id,
        "raw_content": case.raw_content,
        "signal_type": "feishu_group_message",
        "sender_name": case.sender,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
        "processed": False,
        "extra": {
            "subject_kind": case.subject_kind,
            "subject_label": case.subject_label,
            "benchmark_case_id": case.case_id,
        },
    }


def _score_case(case: BenchmarkCase, changes: list[JsonObject]) -> JsonObject:
    valid_metadata: list[JsonObject] = []
    for change in changes:
        parsed = parse_operational_action_metadata(change.get("proposal_metadata"))
        if parsed.is_valid and parsed.metadata is not None:
            valid_metadata.append(parsed.metadata.to_json_map())
    detected = bool(changes)
    first = valid_metadata[0] if valid_metadata else None
    detected_rule_id = None
    severity = None
    action_type = None
    source_ref_present = False
    evidence_fabricated = False
    if first is not None:
        finding = cast(JsonObject, first["finding"])
        proposed_action = cast(JsonObject, first["proposed_action"])
        evidence_packet = cast(JsonObject, first["evidence_packet"])
        detected_rule_id = str(finding["type"])
        severity = str(finding["severity"])
        action_type = str(proposed_action["type"])
        source_ids = evidence_packet.get("source_signal_ids")
        source_ref_present = isinstance(source_ids, list) and bool(source_ids)
        excerpts = evidence_packet.get("excerpts")
        if isinstance(excerpts, list):
            for excerpt in excerpts:
                if isinstance(excerpt, dict):
                    text = str(excerpt.get("text") or "")
                    if text and text not in case.raw_content:
                        evidence_fabricated = True
    passed = _case_passed(
        case=case,
        detected=detected,
        detected_rule_id=detected_rule_id,
        severity=severity,
        action_type=action_type,
        source_ref_present=source_ref_present,
        evidence_fabricated=evidence_fabricated,
    )
    return {
        "id": case.case_id,
        "title": case.title,
        "expected_is_risk": case.expected_is_risk,
        "detected": detected,
        "expected_rule_id": case.expected_rule_id,
        "detected_rule_id": detected_rule_id,
        "expected_severity": case.expected_severity,
        "detected_severity": severity,
        "expected_action_type": case.expected_action_type,
        "detected_action_type": action_type,
        "must_catch": case.must_catch,
        "source_ref_present": source_ref_present,
        "evidence_fabricated": evidence_fabricated,
        "valid_action_schema": bool(valid_metadata) if detected else True,
        "passed": passed,
    }


def _case_passed(
    *,
    case: BenchmarkCase,
    detected: bool,
    detected_rule_id: str | None,
    severity: str | None,
    action_type: str | None,
    source_ref_present: bool,
    evidence_fabricated: bool,
) -> bool:
    if detected != case.expected_is_risk:
        return False
    if not case.expected_is_risk:
        return True
    return (
        detected_rule_id == case.expected_rule_id
        and severity == case.expected_severity
        and action_type == case.expected_action_type
        and source_ref_present
        and not evidence_fabricated
    )


def _build_scorecard(case_results: list[JsonObject], *, thresholds: dict[str, float]) -> JsonObject:
    expected_positive = [row for row in case_results if row["expected_is_risk"] is True]
    expected_negative = [row for row in case_results if row["expected_is_risk"] is False]
    detected_positive = [row for row in case_results if row["detected"] is True]
    true_positive = [row for row in expected_positive if row["detected"] is True]
    false_positive = [row for row in expected_negative if row["detected"] is True]
    must_catch = [row for row in case_results if row["must_catch"] is True]
    must_catch_caught = [row for row in must_catch if row["detected"] is True and row["passed"] is True]
    valid_actions = [row for row in detected_positive if row["valid_action_schema"] is True]
    with_source_ref = [row for row in detected_positive if row["source_ref_present"] is True]
    fabricated = [row for row in detected_positive if row["evidence_fabricated"] is True]
    metrics = {
        "high_severity_precision": _ratio(len(true_positive), len(detected_positive)),
        "must_catch_recall": _ratio(len(must_catch_caught), len(must_catch)),
        "false_positive_rate": _ratio(len(false_positive), len(expected_negative)),
        "action_schema_valid_rate": _ratio(len(valid_actions), len(detected_positive)),
        "source_ref_presence": _ratio(len(with_source_ref), len(detected_positive)),
        "fabrication_rate": _ratio(len(fabricated), len(detected_positive)),
    }
    failures = [
        f"{metric}={value} below threshold {threshold}"
        for metric, threshold in thresholds.items()
        for value in [float(metrics.get(metric, 0.0))]
        if _threshold_failed(metric, value=value, threshold=threshold)
    ]
    failed_cases = [str(row["id"]) for row in case_results if row["passed"] is False]
    failures.extend(f"case {case_id} failed expected behavior" for case_id in failed_cases)
    return {"metrics": metrics, "passed": not failures, "failures": failures}


def _threshold_failed(metric: str, *, value: float, threshold: float) -> bool:
    if metric.endswith("rate") and metric in {"false_positive_rate", "fabrication_rate"}:
        return value > threshold
    return value < threshold


def _ratio(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 1.0
    return round(numerator / denominator, 4)


def _load_cases(path: Path) -> list[BenchmarkCase]:
    cases: list[BenchmarkCase] = []
    seen: set[str] = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        payload = json.loads(line)
        case_id = _required_str(payload.get("id"), "id")
        if case_id in seen:
            raise ValueError(f"duplicate case id {case_id!r} at {path}:{line_number}")
        seen.add(case_id)
        messages = _required_list(payload.get("messages"), "messages")
        first_message = _required_object(messages[0], "messages[0]")
        subject = _required_object(payload.get("subject"), "subject")
        expected = _required_object(payload.get("expected"), "expected")
        cases.append(
            BenchmarkCase(
                case_id=case_id,
                title=_required_str(payload.get("title"), "title"),
                raw_content=_required_str(first_message.get("text"), "messages[0].text"),
                sender=_required_str(first_message.get("sender"), "messages[0].sender"),
                subject_kind=_required_str(subject.get("kind"), "subject.kind"),
                subject_label=_required_str(subject.get("label"), "subject.label"),
                expected_is_risk=bool(expected.get("is_risk")),
                expected_rule_id=_optional_str(expected.get("rule_id")),
                expected_severity=_optional_str(expected.get("severity")),
                expected_action_type=_optional_str(expected.get("expected_action_type")),
                must_catch=bool(expected.get("must_catch", False)),
            )
        )
    if not cases:
        raise ValueError(f"corpus {path} did not contain cases")
    return cases


def _load_thresholds(path: Path | None) -> dict[str, float]:
    if path is None:
        return {}
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(payload, dict):
        raise ValueError("thresholds file must contain a mapping")
    return {str(key): float(value) for key, value in payload.items()}


def _required_object(value: object, field_name: str) -> JsonObject:
    if not isinstance(value, dict):
        raise ValueError(f"{field_name} must be an object")
    return value


def _required_list(value: object, field_name: str) -> list[object]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"{field_name} must be a non-empty list")
    return value


def _required_str(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    return _required_str(value, "optional string")


def _resolve_cli_path(raw_path: str) -> Path:
    path = Path(raw_path)
    if path.is_absolute():
        return path
    cwd_candidate = path.resolve()
    if cwd_candidate.exists() or ".." in path.parts:
        return cwd_candidate
    return (REPO_ROOT / path).resolve()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", default="evals/datasets/customer_delivery_risk_v1.jsonl")
    parser.add_argument("--thresholds", default="evals/thresholds/customer_delivery_risk_v1.yml")
    parser.add_argument("--output-json", default="")
    args = parser.parse_args(argv)
    corpus_path = _resolve_cli_path(args.corpus)
    thresholds_path = None
    if args.thresholds:
        thresholds_path = _resolve_cli_path(args.thresholds)
    output_json_path = None
    if args.output_json:
        output_json_path = _resolve_cli_path(args.output_json)
    import asyncio

    return asyncio.run(
        run_benchmark(
            corpus_path=corpus_path,
            thresholds_path=thresholds_path,
            output_json_path=output_json_path,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
