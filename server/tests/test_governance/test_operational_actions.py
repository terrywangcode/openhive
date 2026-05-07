"""Tests for generic operational-action metadata and demo pack processing."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from hive.governance.operational_actions import (
    OPERATIONAL_ACTION_SCHEMA,
    OPERATIONAL_PACK_SCHEMA,
    OperationalActionRuleProcessor,
    OperationalActionSchemaError,
    OperationalPackConfig,
    build_operational_action_metadata,
    build_operational_action_metadata_from_operational_rule,
    load_demo_pack,
    load_operational_pack,
    operational_pack_to_demo_pack,
    parse_operational_action_metadata,
    seed_pack_sample_signals,
    validate_operational_action_metadata,
)
from hive.governance.operational_policy import ApprovalPolicy


class FakeScopedDB:
    def __init__(self) -> None:
        self.signals: list[dict[str, Any]] = []
        self.changes: list[dict[str, Any]] = []
        self.findings: list[dict[str, Any]] = []
        self.proposals: list[dict[str, Any]] = []
        self.executions: list[dict[str, Any]] = []
        self.audit_events: list[dict[str, Any]] = []
        self.entities: list[dict[str, Any]] = []
        self.entity_aliases: list[dict[str, Any]] = []
        self.updated_signal_ids: list[int] = []
        self._next_signal_id = 1
        self._next_change_id = 100
        self._next_finding_id = 200
        self._next_proposal_id = 300
        self._next_execution_id = 400
        self._next_audit_event_id = 500

    async def query(self, table: str, **filters: object) -> list[dict[str, Any]]:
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
        elif table == "project_entities":
            rows = self.entities
        elif table == "project_entity_aliases":
            rows = self.entity_aliases
        else:
            raise AssertionError(f"unexpected table {table}")
        return [row for row in rows if all(row.get(key) == value for key, value in filters.items())]

    async def get_by_id(self, table: str, row_id: object) -> dict[str, Any] | None:
        if table == "project_entities":
            rows = self.entities
        elif table == "project_entity_aliases":
            rows = self.entity_aliases
        else:
            raise AssertionError(f"unexpected get_by_id table {table}")
        for row in rows:
            if row.get("id") == row_id:
                return row
        return None

    async def insert(self, table: str, **data: object) -> dict[str, Any]:
        if table == "agent_changes":
            row = {"id": self._next_change_id, **data}
            self._next_change_id += 1
            self.changes.append(row)
            return row
        if table == "signal_queue":
            row = {"id": self._next_signal_id, **data}
            self._next_signal_id += 1
            self.signals.append(row)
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
        if table == "operational_action_proposals":
            for proposal in self.proposals:
                if proposal["id"] == row_id:
                    proposal.update(data)
                    return
            raise AssertionError(f"missing proposal {row_id}")
        if table != "signal_queue":
            raise AssertionError(f"unexpected update table {table}")
        self.updated_signal_ids.append(int(row_id))
        for signal in self.signals:
            if signal["id"] == row_id:
                signal.update(data)
                return
        raise AssertionError(f"missing signal {row_id}")


def test_operational_action_metadata_validates_required_sections() -> None:
    pack = load_demo_pack("customer_signal_triage")
    rule = pack.exception_rules[0]
    metadata = build_operational_action_metadata(
        pack=pack,
        rule=rule,
        signal={
            "id": 7,
            "raw_content": "We may cancel before renewal next week.",
            "signal_type": "local_chat",
            "sender_name": "Morgan Lee",
            "created_at": datetime(2026, 5, 2, tzinfo=UTC),
            "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
        },
    )

    payload = metadata.to_json_map()
    assert payload["proposal_schema"] == OPERATIONAL_ACTION_SCHEMA
    assert payload["application"]["type"] == "business_action"
    assert payload["finding"]["severity"] == "high"
    assert validate_operational_action_metadata(payload).finding.subject.label == "Acme Retail"


def test_operational_action_metadata_rejects_generation_payload_without_evidence() -> None:
    pack = load_demo_pack("policy_monitor")
    rule = pack.exception_rules[0]
    payload = build_operational_action_metadata(
        pack=pack,
        rule=rule,
        signal={
            "id": 8,
            "raw_content": "The deadline is within 30 days.",
            "signal_type": "policy_update",
            "extra": {"subject_label": "Policy Bulletin", "subject_kind": "policy"},
        },
    ).to_json_map()
    payload["evidence_packet"]["excerpts"] = []
    payload["evidence_packet"]["refs"] = []

    with pytest.raises(OperationalActionSchemaError, match="evidence_packet"):
        validate_operational_action_metadata(payload)


def test_operational_action_read_parser_degrades_for_malformed_metadata() -> None:
    parsed = parse_operational_action_metadata({"proposal_schema": OPERATIONAL_ACTION_SCHEMA})

    assert parsed.is_valid is False
    assert parsed.metadata is None
    assert parsed.reason


def test_builtin_customer_signal_triage_pack_uses_operational_pack_v1() -> None:
    pack = load_operational_pack("customer_signal_triage")
    demo_pack = operational_pack_to_demo_pack(pack)
    original = load_demo_pack("customer_signal_triage")

    assert pack.schema_version == OPERATIONAL_PACK_SCHEMA
    assert pack.version == "1.0.0"
    assert pack.id == original.id
    assert pack.dashboard.inbox_title == original.inbox_title
    assert [rule.id for rule in pack.rules] == [rule.id for rule in original.exception_rules]
    assert demo_pack.exception_rules[0].match.keywords == original.exception_rules[0].match.keywords
    assert demo_pack.exception_rules[0].action.application_path == "actions/customer-signal-triage.md"
    assert pack.sample_signals[0].subject_label == "Acme Retail"


def test_builtin_policy_monitor_pack_uses_operational_pack_v1() -> None:
    pack = load_operational_pack("policy_monitor")

    assert pack.schema_version == OPERATIONAL_PACK_SCHEMA
    assert pack.version == "1.0.0"
    assert [rule.id for rule in pack.rules] == ["deadline", "new_requirement", "penalty", "compliance_impact"]
    assert pack.sample_signals[0].subject_kind == "policy"


def test_operational_pack_loader_reads_v1_pack_fixture(tmp_path) -> None:
    packs_root = tmp_path / "packs"
    packs_root.mkdir()
    (packs_root / "fixture_pack.yaml").write_text(
        """
operational_pack:
  schema_version: operational_pack.v1
  id: fixture_pack
  version: 1.0.0
  display_name: Fixture Pack
  description: Fixture operational pack.
  source_requirements:
    - capability: group_message.read
      recommended_connectors: [feishu.group_message.source]
  entity_requirements:
    - entity_type: customer
      required: false
  rules:
    - id: fixture_rule
      rule_type: single_signal_match
      match:
        any_keywords: [renewal, cancel]
      finding_template:
        title: Fixture finding
        summary: Fixture summary
        severity: high
        confidence: 0.91
      evidence_template:
        why_it_matters: Fixture evidence matters.
      action_template:
        type: notify_owner
        title: Fixture action
        summary: Save a fixture action.
        target_label: Owner follow-up
        application_path: actions/fixture.md
  approval_defaults:
    required_role: pm
  dashboard:
    inbox_title: Fixture Action Inbox
    subject_label: Account
    action_label: Next step
""",
        encoding="utf-8",
    )

    pack = load_operational_pack("fixture_pack", packs_root=packs_root)
    demo_pack = operational_pack_to_demo_pack(pack)

    assert pack.version == "1.0.0"
    assert pack.source_requirements[0].recommended_connectors == ["feishu.group_message.source"]
    assert pack.approval_defaults.required_role == "pm"
    assert demo_pack.inbox_title == "Fixture Action Inbox"
    assert demo_pack.exception_rules[0].match.keywords == ["renewal", "cancel"]


def test_operational_pack_loader_rejects_unknown_schema_version(tmp_path) -> None:
    packs_root = tmp_path / "packs"
    packs_root.mkdir()
    (packs_root / "bad_version.yaml").write_text(
        """
operational_pack:
  schema_version: operational_pack.v9
  id: bad_version
  version: 1.0.0
  display_name: Bad Version
  description: Bad schema.
  rules: []
""",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="operational_pack.v1"):
        load_operational_pack("bad_version", packs_root=packs_root)


def test_operational_pack_loader_rejects_unknown_rule_type(tmp_path) -> None:
    packs_root = tmp_path / "packs"
    packs_root.mkdir()
    (packs_root / "bad_rule.yaml").write_text(
        """
operational_pack:
  schema_version: operational_pack.v1
  id: bad_rule
  version: 1.0.0
  display_name: Bad Rule
  description: Bad rule type.
  rules:
    - id: vertical_rule
      rule_type: beverage_negative_sentiment_rule
      match:
        any_keywords: [bad]
      finding_template:
        title: Bad
        summary: Bad
        severity: low
      evidence_template:
        why_it_matters: Bad.
      action_template:
        type: save_note
        title: Bad
        summary: Bad.
""",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="beverage_negative_sentiment_rule"):
        load_operational_pack("bad_rule", packs_root=packs_root)


def test_publish_proposal_rule_requires_review_and_target_binding_flags() -> None:
    with pytest.raises(ValueError, match="requires_review_before_publish"):
        OperationalPackConfig.model_validate(
            {
                "schema_version": "operational_pack.v1",
                "id": "unsafe_publish",
                "version": "1.0.0",
                "display_name": "Unsafe Publish",
                "description": "Fixture with missing publish safeguards.",
                "rules": [
                    {
                        "id": "publish_now",
                        "rule_type": "publish_proposal",
                        "match": {"fields": {"extra.signal_label": "report_ready"}},
                        "finding_template": {
                            "title": "Report ready",
                            "summary": "Report ready.",
                            "severity": "medium",
                        },
                        "evidence_template": {"why_it_matters": "Publishing must be governed."},
                        "action_template": {
                            "type": "publish_report",
                            "title": "Publish report",
                            "summary": "Publish report.",
                            "payload": {"requires_target_binding": True},
                        },
                    }
                ],
            }
        )


def test_trend_baseline_rule_requires_trend_config() -> None:
    with pytest.raises(ValueError, match="trend_baseline rules require trend config"):
        OperationalPackConfig.model_validate(
            {
                "schema_version": "operational_pack.v1",
                "id": "trend_fixture",
                "version": "1.0.0",
                "display_name": "Trend Fixture",
                "description": "Fixture with missing trend config.",
                "rules": [
                    {
                        "id": "rising_mentions",
                        "rule_type": "trend_baseline",
                        "match": {"any_keywords": ["risk mention"]},
                        "finding_template": {
                            "title": "Rising mentions",
                            "summary": "Mentions are rising against baseline.",
                            "severity": "medium",
                        },
                        "evidence_template": {"why_it_matters": "Rising mentions need review."},
                        "action_template": {
                            "type": "review_trend",
                            "title": "Review rising mentions",
                            "summary": "Review trend evidence.",
                        },
                    }
                ],
            }
        )


def test_dedupe_suppression_rule_requires_dedupe_config() -> None:
    with pytest.raises(ValueError, match="dedupe_suppression rules require dedupe config"):
        OperationalPackConfig.model_validate(
            {
                "schema_version": "operational_pack.v1",
                "id": "dedupe_fixture",
                "version": "1.0.0",
                "display_name": "Dedupe Fixture",
                "description": "Fixture with missing dedupe config.",
                "rules": [
                    {
                        "id": "repeat_topic",
                        "rule_type": "dedupe_suppression",
                        "match": {"fields": {"extra.signal_label": "repeat_topic"}},
                        "finding_template": {
                            "title": "Repeated topic",
                            "summary": "Repeated topic detected.",
                            "severity": "medium",
                        },
                        "evidence_template": {"why_it_matters": "Repeated topics need one governed follow-up."},
                        "action_template": {
                            "type": "review_topic",
                            "title": "Review repeated topic",
                            "summary": "Create one review note.",
                        },
                    }
                ],
            }
        )


@pytest.mark.asyncio
async def test_operational_pack_aggregate_threshold_materializes_one_proposal() -> None:
    pack = OperationalPackConfig.model_validate(
        {
            "schema_version": "operational_pack.v1",
            "id": "aggregate_fixture",
            "version": "1.0.0",
            "display_name": "Aggregate Fixture",
            "description": "Aggregate threshold fixture.",
            "rules": [
                {
                    "id": "repeat_risk",
                    "rule_type": "aggregate_threshold",
                    "match": {"any_keywords": ["renewal risk"]},
                    "aggregate": {"threshold_count": 3, "window_minutes": 60},
                    "finding_template": {
                        "title": "Repeated renewal risk",
                        "summary": "Multiple renewal risk signals appeared in the window.",
                        "severity": "high",
                        "confidence": 0.87,
                    },
                    "evidence_template": {"why_it_matters": "Repeated signals need owner review."},
                    "action_template": {
                        "type": "notify_owner",
                        "title": "Review repeated renewal risk",
                        "summary": "Create a review note for repeated renewal risk.",
                        "application_path": "actions/aggregate-fixture.md",
                    },
                }
            ],
            "dashboard": {"inbox_title": "Action Inbox", "subject_label": "Account", "action_label": "Next step"},
        }
    )
    db = FakeScopedDB()
    for signal_id, minutes_ago in [(1, 55), (2, 30), (3, 0), (4, 120)]:
        db.signals.append(
            {
                "id": signal_id,
                "project_id": "demo",
                "group_id": "customer-demo-room",
                "raw_content": f"renewal risk mentioned {signal_id}",
                "signal_type": "group_message",
                "sender_name": "Morgan Lee",
                "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
                "processed": False,
                "created_at": datetime(2026, 5, 4, 12, 0, tzinfo=UTC) - timedelta(minutes=minutes_ago),
            }
        )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == (100,)
    assert result.processed_signal_ids == (1, 2, 3)
    assert db.proposals[0]["payload"]["proposal_schema"] == OPERATIONAL_ACTION_SCHEMA
    metadata = db.changes[0]["proposal_metadata"]
    assert metadata["proposed_action"]["payload"]["operational_pack_id"] == "aggregate_fixture"
    assert metadata["evidence_packet"]["source_signal_ids"] == [1, 2, 3]
    assert len(metadata["evidence_packet"]["excerpts"]) == 3


@pytest.mark.asyncio
async def test_operational_pack_structured_fields_filter_source_binding_and_pack_ids() -> None:
    pack = OperationalPackConfig.model_validate(
        {
            "schema_version": "operational_pack.v1",
            "id": "source_filter_fixture",
            "version": "1.0.0",
            "display_name": "Source Filter Fixture",
            "description": "Structured source binding filter fixture.",
            "rules": [
                {
                    "id": "bound_pack_signal",
                    "rule_type": "structured_field_match",
                    "match": {
                        "fields": {
                            "extra.source_binding_id": "source_binding_1",
                            "extra.pack_ids": "source_filter_fixture",
                        }
                    },
                    "finding_template": {
                        "title": "Bound pack signal",
                        "summary": "A source-bound pack signal matched.",
                        "severity": "medium",
                    },
                    "evidence_template": {"why_it_matters": "Only enabled pack/source bindings should trigger."},
                    "action_template": {
                        "type": "review_source_signal",
                        "title": "Review source signal",
                        "summary": "Create a review note for the bound source signal.",
                    },
                }
            ],
        }
    )
    db = FakeScopedDB()
    base_signal = {
        "project_id": "demo",
        "group_id": "fixture-feed",
        "raw_content": "Authorized fixture source signal.",
        "signal_type": "fixture_signal",
        "sender_name": "Fixture source",
        "processed": False,
        "created_at": datetime(2026, 5, 4, 12, 0, tzinfo=UTC),
    }
    db.signals.extend(
        [
            {
                **base_signal,
                "id": 41,
                "extra": {
                    "source_binding_id": "source_binding_1",
                    "pack_ids": ["source_filter_fixture", "other_pack"],
                    "subject_label": "Bound Source",
                    "subject_kind": "source",
                },
            },
            {
                **base_signal,
                "id": 42,
                "extra": {
                    "source_binding_id": "other_binding",
                    "pack_ids": ["source_filter_fixture"],
                    "subject_label": "Other Source",
                    "subject_kind": "source",
                },
            },
        ]
    )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == (100,)
    assert result.processed_signal_ids == (41,)
    assert db.changes[0]["proposal_metadata"]["evidence_packet"]["source_signal_ids"] == [41]


@pytest.mark.asyncio
async def test_operational_pack_entity_alias_match_sets_subject_and_entity_ref() -> None:
    pack = OperationalPackConfig.model_validate(
        {
            "schema_version": "operational_pack.v1",
            "id": "entity_fixture",
            "version": "1.0.0",
            "display_name": "Entity Fixture",
            "description": "Entity alias matching fixture.",
            "rules": [
                {
                    "id": "brand_alias_seen",
                    "rule_type": "single_signal_match",
                    "match": {"entity_types": ["brand", "brand"]},
                    "finding_template": {
                        "title": "Brand alias signal",
                        "summary": "A configured brand alias appeared in a signal.",
                        "severity": "medium",
                    },
                    "evidence_template": {"why_it_matters": "Pack rules can bind signals to project entity data."},
                    "action_template": {
                        "type": "review_entity_signal",
                        "title": "Review entity signal",
                        "summary": "Create a review note for the entity signal.",
                    },
                }
            ],
        }
    )
    db = FakeScopedDB()
    db.entities.append(
        {
            "id": "ent_brand_1",
            "project_id": "demo",
            "entity_type": "brand",
            "entity_key": "acme",
            "display_name": "Acme Brand",
            "attributes": {"tier": "strategic"},
            "status": "active",
        }
    )
    db.entity_aliases.append(
        {
            "id": 1,
            "project_id": "demo",
            "entity_id": "ent_brand_1",
            "alias": "Acme",
            "locale": None,
            "source": "fixture",
        }
    )
    db.signals.append(
        {
            "id": 51,
            "project_id": "demo",
            "group_id": "entity-feed",
            "raw_content": "Acme appeared in an authorized fixture signal.",
            "signal_type": "fixture_signal",
            "sender_name": "Fixture source",
            "extra": {"subject_label": "Fallback Subject", "subject_kind": "topic"},
            "processed": False,
            "created_at": datetime(2026, 5, 4, 12, 0, tzinfo=UTC),
        }
    )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == (100,)
    assert result.processed_signal_ids == (51,)
    metadata = db.changes[0]["proposal_metadata"]
    assert metadata["finding"]["subject"] == {"kind": "brand", "label": "Acme Brand"}
    assert metadata["proposed_action"]["payload"]["entity_ref"] == {
        "entity_id": "ent_brand_1",
        "entity_type": "brand",
        "entity_key": "acme",
        "display_name": "Acme Brand",
        "matched_alias": "Acme",
    }


@pytest.mark.asyncio
async def test_operational_pack_aggregate_threshold_groups_by_entity_alias() -> None:
    pack = OperationalPackConfig.model_validate(
        {
            "schema_version": "operational_pack.v1",
            "id": "entity_aggregate_fixture",
            "version": "1.0.0",
            "display_name": "Entity Aggregate Fixture",
            "description": "Entity-aware aggregate threshold fixture.",
            "rules": [
                {
                    "id": "brand_spike",
                    "rule_type": "aggregate_threshold",
                    "match": {"entity_types": ["brand"]},
                    "aggregate": {"threshold_count": 2, "window_minutes": 60},
                    "finding_template": {
                        "title": "Brand signal spike",
                        "summary": "Multiple signals appeared for the same configured entity.",
                        "severity": "medium",
                    },
                    "evidence_template": {"why_it_matters": "Entity-specific spikes need focused review."},
                    "action_template": {
                        "type": "review_entity_spike",
                        "title": "Review entity spike",
                        "summary": "Create a review note for the entity spike.",
                    },
                }
            ],
        }
    )
    db = FakeScopedDB()
    db.entities.extend(
        [
            {
                "id": "ent_acme",
                "project_id": "demo",
                "entity_type": "brand",
                "entity_key": "acme",
                "display_name": "Acme Brand",
                "attributes": {},
                "status": "active",
            },
            {
                "id": "ent_bravo",
                "project_id": "demo",
                "entity_type": "brand",
                "entity_key": "bravo",
                "display_name": "Bravo Brand",
                "attributes": {},
                "status": "active",
            },
        ]
    )
    db.entity_aliases.extend(
        [
            {"id": 1, "project_id": "demo", "entity_id": "ent_acme", "alias": "Acme"},
            {"id": 2, "project_id": "demo", "entity_id": "ent_bravo", "alias": "Bravo"},
        ]
    )
    base_time = datetime(2026, 5, 4, 12, 0, tzinfo=UTC)
    for signal_id, text, minutes_ago in [
        (61, "Acme appeared in an authorized source.", 50),
        (62, "Bravo appeared in an authorized source.", 20),
        (63, "Another Acme mention in an authorized source.", 0),
    ]:
        db.signals.append(
            {
                "id": signal_id,
                "project_id": "demo",
                "group_id": "entity-aggregate-feed",
                "raw_content": text,
                "signal_type": "fixture_signal",
                "sender_name": "Fixture source",
                "extra": {"subject_label": "Fallback Subject", "subject_kind": "topic"},
                "processed": False,
                "created_at": base_time - timedelta(minutes=minutes_ago),
            }
        )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == (100,)
    assert result.processed_signal_ids == (61, 63)
    metadata = db.changes[0]["proposal_metadata"]
    assert metadata["finding"]["subject"] == {"kind": "brand", "label": "Acme Brand"}
    assert metadata["evidence_packet"]["source_signal_ids"] == [61, 63]
    assert metadata["proposed_action"]["payload"]["entity_ref"]["entity_id"] == "ent_acme"


@pytest.mark.asyncio
async def test_market_intelligence_fixture_pack_triggers_alert_and_report_work_run() -> None:
    pack = load_operational_pack("market_intelligence")
    db = FakeScopedDB()
    base_time = datetime(2026, 5, 4, 12, 0, tzinfo=UTC)
    for signal_id, minutes_ago in [(1, 90), (2, 45), (3, 0)]:
        db.signals.append(
            {
                "id": signal_id,
                "project_id": "demo",
                "group_id": "market-fixture-feed",
                "raw_content": f"Authorized review source reports negative feedback sample {signal_id}.",
                "signal_type": "market_signal",
                "sender_name": "Fixture market feed",
                "extra": {
                    "subject_label": "Configurable Product A",
                    "subject_kind": "product",
                    "signal_label": "negative_feedback",
                },
                "processed": False,
                "created_at": base_time - timedelta(minutes=minutes_ago),
            }
        )
    db.signals.append(
        {
            "id": 4,
            "project_id": "demo",
            "group_id": "market-fixture-feed",
            "raw_content": "Authorized source indicates a competitor launch with cited product details.",
            "signal_type": "market_signal",
            "sender_name": "Fixture market feed",
            "extra": {
                "subject_label": "Configurable Competitor",
                "subject_kind": "competitor",
                "signal_label": "competitor_launch",
            },
            "processed": False,
            "created_at": base_time,
        }
    )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == (100, 101)
    assert result.processed_signal_ids == (1, 2, 3, 4)
    alert_metadata = db.changes[0]["proposal_metadata"]
    report_metadata = db.changes[1]["proposal_metadata"]
    assert alert_metadata["finding"]["type"] == "negative_feedback_spike"
    assert alert_metadata["proposed_action"]["type"] == "create_investigation_task"
    assert alert_metadata["evidence_packet"]["source_signal_ids"] == [1, 2, 3]
    assert report_metadata["finding"]["type"] == "competitor_launch_report"
    assert report_metadata["proposed_action"]["type"] == "start_work_run_report"
    assert report_metadata["proposed_action"]["payload"]["run_kind"] == "market_intelligence_report"
    assert report_metadata["proposed_action"]["payload"]["requires_review_before_publish"] is True
    assert report_metadata["display"]["inbox_title"] == "Market Intelligence Inbox"


@pytest.mark.asyncio
async def test_market_intelligence_fixture_pack_triggers_trend_review() -> None:
    pack = load_operational_pack("market_intelligence")
    db = FakeScopedDB()
    base_time = datetime(2026, 5, 4, 12, 0, tzinfo=UTC)
    db.signals.append(
        {
            "id": 20,
            "project_id": "demo",
            "group_id": "market-fixture-feed",
            "raw_content": "Historical authorized feedback trend baseline sample.",
            "signal_type": "market_signal",
            "sender_name": "Fixture market feed",
            "extra": {
                "subject_label": "Configurable Product A",
                "subject_kind": "product",
                "signal_label": "negative_feedback_trend",
            },
            "processed": True,
            "created_at": base_time - timedelta(minutes=240),
        }
    )
    for signal_id, minutes_ago in [(21, 90), (22, 45), (23, 0)]:
        db.signals.append(
            {
                "id": signal_id,
                "project_id": "demo",
                "group_id": "market-fixture-feed",
                "raw_content": f"Current authorized feedback trend sample {signal_id}.",
                "signal_type": "market_signal",
                "sender_name": "Fixture market feed",
                "extra": {
                    "subject_label": "Configurable Product A",
                    "subject_kind": "product",
                    "signal_label": "negative_feedback_trend",
                },
                "processed": False,
                "created_at": base_time - timedelta(minutes=minutes_ago),
            }
        )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == (100,)
    assert result.processed_signal_ids == (21, 22, 23)
    metadata = db.changes[0]["proposal_metadata"]
    assert metadata["finding"]["type"] == "negative_feedback_trend"
    assert metadata["proposed_action"]["type"] == "create_trend_review_task"
    assert metadata["evidence_packet"]["source_signal_ids"] == [21, 22, 23]
    assert metadata["proposed_action"]["payload"]["trend_baseline"]["baseline_count"] == 1
    assert metadata["display"]["inbox_title"] == "Market Intelligence Inbox"


@pytest.mark.asyncio
async def test_market_intelligence_publish_rule_creates_governed_proposal_only() -> None:
    pack = load_operational_pack("market_intelligence")
    db = FakeScopedDB()
    db.signals.append(
        {
            "id": 9,
            "project_id": "demo",
            "group_id": "market-fixture-feed",
            "raw_content": "Reviewed market report artifact is ready for a publish decision with citations.",
            "signal_type": "market_signal",
            "sender_name": "Fixture analyst",
            "extra": {
                "subject_label": "Reviewed Market Brief",
                "subject_kind": "report",
                "signal_label": "reviewed_report_ready",
            },
            "processed": False,
            "created_at": datetime(2026, 5, 4, 12, 0, tzinfo=UTC),
        }
    )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == (100,)
    assert result.processed_signal_ids == (9,)
    assert db.executions == []
    metadata = db.changes[0]["proposal_metadata"]
    assert metadata["finding"]["type"] == "reviewed_report_publish_proposal"
    assert metadata["proposed_action"]["type"] == "propose_publish_report"
    assert metadata["proposed_action"]["target"]["label"] == "Approved publish target"
    assert metadata["proposed_action"]["payload"]["requires_review_before_publish"] is True
    assert metadata["proposed_action"]["payload"]["requires_target_binding"] is True
    assert metadata["application"]["path"] == "actions/market-intelligence.md"


@pytest.mark.asyncio
async def test_intelligence_briefing_fixture_pack_triggers_briefing_and_publish_proposals() -> None:
    pack = load_operational_pack("intelligence_briefing")
    db = FakeScopedDB()
    base_signal = {
        "project_id": "demo",
        "group_id": "briefing-fixture-feed",
        "signal_type": "briefing_source",
        "sender_name": "Fixture briefing feed",
        "processed": False,
        "created_at": datetime(2026, 5, 4, 12, 0, tzinfo=UTC),
    }
    db.signals.extend(
        [
            {
                **base_signal,
                "id": 11,
                "raw_content": "Morning source set is ready with citations for the operations briefing.",
                "extra": {
                    "subject_label": "Operations Watchlist",
                    "subject_kind": "topic",
                    "signal_label": "briefing_window_ready",
                },
            },
            {
                **base_signal,
                "id": 12,
                "raw_content": "Reviewed briefing artifact is ready for a publish decision.",
                "extra": {
                    "subject_label": "Operations Watchlist",
                    "subject_kind": "topic",
                    "signal_label": "reviewed_briefing_ready",
                },
            },
        ]
    )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == (100, 101)
    assert result.processed_signal_ids == (11, 12)
    assert db.executions == []
    briefing_metadata = db.changes[0]["proposal_metadata"]
    publish_metadata = db.changes[1]["proposal_metadata"]
    assert briefing_metadata["finding"]["type"] == "briefing_generation_trigger"
    assert briefing_metadata["proposed_action"]["type"] == "start_work_run_briefing"
    assert briefing_metadata["proposed_action"]["payload"]["run_kind"] == "intelligence_briefing"
    assert briefing_metadata["proposed_action"]["payload"]["citation_required"] is True
    assert publish_metadata["finding"]["type"] == "reviewed_briefing_publish_proposal"
    assert publish_metadata["proposed_action"]["type"] == "propose_publish_briefing"
    assert publish_metadata["proposed_action"]["payload"]["requires_target_binding"] is True
    assert publish_metadata["display"]["inbox_title"] == "Intelligence Briefing Inbox"


@pytest.mark.asyncio
async def test_operational_pack_aggregate_threshold_deduplicates_existing_window() -> None:
    pack = OperationalPackConfig.model_validate(
        {
            "schema_version": "operational_pack.v1",
            "id": "aggregate_fixture",
            "version": "1.0.0",
            "display_name": "Aggregate Fixture",
            "description": "Aggregate threshold fixture.",
            "rules": [
                {
                    "id": "repeat_risk",
                    "rule_type": "aggregate_threshold",
                    "match": {"any_keywords": ["renewal risk"]},
                    "aggregate": {"threshold_count": 2, "window_minutes": 60},
                    "finding_template": {
                        "title": "Repeated renewal risk",
                        "summary": "Multiple renewal risk signals appeared in the window.",
                        "severity": "high",
                    },
                    "evidence_template": {"why_it_matters": "Repeated signals need owner review."},
                    "action_template": {
                        "type": "notify_owner",
                        "title": "Review repeated renewal risk",
                        "summary": "Create a review note for repeated renewal risk.",
                    },
                }
            ],
        }
    )
    db = FakeScopedDB()
    signals = [
        {
            "id": signal_id,
            "project_id": "demo",
            "group_id": "customer-demo-room",
            "raw_content": "renewal risk",
            "signal_type": "group_message",
            "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
            "processed": False,
            "created_at": datetime(2026, 5, 4, 12, 0, tzinfo=UTC),
        }
        for signal_id in (7, 8)
    ]
    db.signals.extend(signals)
    metadata = build_operational_action_metadata_from_operational_rule(
        pack=pack,
        rule=pack.rules[0],
        signals=signals,
    ).to_json_map()
    db.changes.append({"id": 99, "change_type": "business_action", "proposal_metadata": metadata})

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == ()
    assert result.skipped_duplicate_signal_ids == (7, 8)


@pytest.mark.asyncio
async def test_operational_pack_trend_baseline_uses_processed_history() -> None:
    pack = OperationalPackConfig.model_validate(
        {
            "schema_version": "operational_pack.v1",
            "id": "trend_fixture",
            "version": "1.0.0",
            "display_name": "Trend Fixture",
            "description": "Trend baseline fixture.",
            "rules": [
                {
                    "id": "rising_mentions",
                    "rule_type": "trend_baseline",
                    "match": {"fields": {"extra.signal_label": "risk_mention"}},
                    "trend": {
                        "current_window_minutes": 60,
                        "baseline_window_minutes": 240,
                        "minimum_current_count": 3,
                        "increase_factor": 2.0,
                        "minimum_delta_count": 1,
                    },
                    "finding_template": {
                        "title": "Rising risk mentions",
                        "summary": "Current risk mentions are elevated against the baseline.",
                        "severity": "medium",
                        "confidence": 0.82,
                    },
                    "evidence_template": {"why_it_matters": "Trend changes need owner review."},
                    "action_template": {
                        "type": "review_trend",
                        "title": "Review rising risk mentions",
                        "summary": "Create a trend review note.",
                        "application_path": "actions/trend-fixture.md",
                    },
                }
            ],
        }
    )
    db = FakeScopedDB()
    base_time = datetime(2026, 5, 4, 12, 0, tzinfo=UTC)
    db.signals.append(
        {
            "id": 1,
            "project_id": "demo",
            "group_id": "trend-feed",
            "raw_content": "Historical risk mention from earlier baseline window.",
            "signal_type": "trend_signal",
            "sender_name": "Fixture source",
            "extra": {
                "subject_label": "Configurable Topic",
                "subject_kind": "topic",
                "signal_label": "risk_mention",
            },
            "processed": True,
            "created_at": base_time - timedelta(minutes=120),
        }
    )
    for signal_id, minutes_ago in [(2, 50), (3, 20), (4, 0)]:
        db.signals.append(
            {
                "id": signal_id,
                "project_id": "demo",
                "group_id": "trend-feed",
                "raw_content": f"Current risk mention sample {signal_id}.",
                "signal_type": "trend_signal",
                "sender_name": "Fixture source",
                "extra": {
                    "subject_label": "Configurable Topic",
                    "subject_kind": "topic",
                    "signal_label": "risk_mention",
                },
                "processed": False,
                "created_at": base_time - timedelta(minutes=minutes_ago),
            }
        )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == (100,)
    assert result.processed_signal_ids == (2, 3, 4)
    metadata = db.changes[0]["proposal_metadata"]
    assert metadata["finding"]["type"] == "rising_mentions"
    assert metadata["evidence_packet"]["source_signal_ids"] == [2, 3, 4]
    assert metadata["proposed_action"]["payload"]["trend_baseline"] == {
        "current_count": 3,
        "baseline_count": 1,
        "current_window_minutes": 60,
        "baseline_window_minutes": 240,
        "increase_factor": 2.0,
        "minimum_delta_count": 1,
    }


@pytest.mark.asyncio
async def test_operational_pack_trend_baseline_matches_entity_aliases() -> None:
    pack = OperationalPackConfig.model_validate(
        {
            "schema_version": "operational_pack.v1",
            "id": "entity_trend_fixture",
            "version": "1.0.0",
            "display_name": "Entity Trend Fixture",
            "description": "Entity-aware trend baseline fixture.",
            "rules": [
                {
                    "id": "brand_trend",
                    "rule_type": "trend_baseline",
                    "match": {"entity_types": ["brand"]},
                    "trend": {
                        "current_window_minutes": 60,
                        "baseline_window_minutes": 240,
                        "minimum_current_count": 3,
                        "increase_factor": 2.0,
                        "minimum_delta_count": 1,
                    },
                    "finding_template": {
                        "title": "Brand trend increase",
                        "summary": "Current entity mentions are elevated against the baseline.",
                        "severity": "medium",
                    },
                    "evidence_template": {"why_it_matters": "Entity-specific trends need focused review."},
                    "action_template": {
                        "type": "review_entity_trend",
                        "title": "Review entity trend",
                        "summary": "Create an entity trend review note.",
                    },
                }
            ],
        }
    )
    db = FakeScopedDB()
    db.entities.append(
        {
            "id": "ent_acme",
            "project_id": "demo",
            "entity_type": "brand",
            "entity_key": "acme",
            "display_name": "Acme Brand",
            "attributes": {},
            "status": "active",
        }
    )
    db.entity_aliases.append({"id": 1, "project_id": "demo", "entity_id": "ent_acme", "alias": "Acme"})
    base_time = datetime(2026, 5, 4, 12, 0, tzinfo=UTC)
    db.signals.append(
        {
            "id": 71,
            "project_id": "demo",
            "group_id": "entity-trend-feed",
            "raw_content": "Historical Acme mention in the baseline window.",
            "signal_type": "fixture_signal",
            "sender_name": "Fixture source",
            "extra": {"subject_label": "Fallback Subject", "subject_kind": "topic"},
            "processed": True,
            "created_at": base_time - timedelta(minutes=120),
        }
    )
    for signal_id, minutes_ago in [(72, 50), (73, 20), (74, 0)]:
        db.signals.append(
            {
                "id": signal_id,
                "project_id": "demo",
                "group_id": "entity-trend-feed",
                "raw_content": f"Current Acme mention sample {signal_id}.",
                "signal_type": "fixture_signal",
                "sender_name": "Fixture source",
                "extra": {"subject_label": "Fallback Subject", "subject_kind": "topic"},
                "processed": False,
                "created_at": base_time - timedelta(minutes=minutes_ago),
            }
        )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == (100,)
    assert result.processed_signal_ids == (72, 73, 74)
    metadata = db.changes[0]["proposal_metadata"]
    assert metadata["finding"]["subject"] == {"kind": "brand", "label": "Acme Brand"}
    assert metadata["evidence_packet"]["source_signal_ids"] == [72, 73, 74]
    assert metadata["proposed_action"]["payload"]["entity_ref"]["entity_id"] == "ent_acme"
    assert metadata["proposed_action"]["payload"]["trend_baseline"]["baseline_count"] == 1


@pytest.mark.asyncio
async def test_operational_pack_dedupe_suppression_suppresses_same_key_within_window() -> None:
    pack = OperationalPackConfig.model_validate(
        {
            "schema_version": "operational_pack.v1",
            "id": "dedupe_fixture",
            "version": "1.0.0",
            "display_name": "Dedupe Fixture",
            "description": "Dedupe suppression fixture.",
            "rules": [
                {
                    "id": "repeat_topic",
                    "rule_type": "dedupe_suppression",
                    "match": {"fields": {"extra.signal_label": "repeat_topic"}},
                    "dedupe": {
                        "window_minutes": 120,
                        "key_fields": ["extra.subject_kind", "extra.subject_label", "extra.subject_label"],
                    },
                    "finding_template": {
                        "title": "Repeated topic",
                        "summary": "Repeated topic detected.",
                        "severity": "medium",
                        "confidence": 0.81,
                    },
                    "evidence_template": {"why_it_matters": "Repeated topics need one governed follow-up."},
                    "action_template": {
                        "type": "review_topic",
                        "title": "Review repeated topic",
                        "summary": "Create one review note.",
                        "application_path": "actions/dedupe-fixture.md",
                    },
                }
            ],
        }
    )
    db = FakeScopedDB()
    base_time = datetime(2026, 5, 4, 12, 0, tzinfo=UTC)
    for signal_id, minutes_ago in [(31, 15), (32, 0)]:
        db.signals.append(
            {
                "id": signal_id,
                "project_id": "demo",
                "group_id": "dedupe-feed",
                "raw_content": f"Repeated topic sample {signal_id}.",
                "signal_type": "topic_signal",
                "sender_name": "Fixture source",
                "extra": {
                    "subject_label": "Configurable Topic",
                    "subject_kind": "topic",
                    "signal_label": "repeat_topic",
                },
                "processed": False,
                "created_at": base_time - timedelta(minutes=minutes_ago),
            }
        )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == (100,)
    assert result.processed_signal_ids == (31, 32)
    assert result.skipped_duplicate_signal_ids == (32,)
    metadata = db.changes[0]["proposal_metadata"]
    suppression = metadata["proposed_action"]["payload"]["dedupe_suppression"]
    assert suppression["window_minutes"] == 120
    assert suppression["key_fields"] == ["extra.subject_kind", "extra.subject_label"]
    assert len(suppression["key_hash"]) == 24
    assert "Configurable Topic" not in suppression["key_hash"]
    assert metadata["evidence_packet"]["source_signal_ids"] == [31]


@pytest.mark.asyncio
async def test_operational_pack_trend_baseline_skips_when_current_does_not_exceed_baseline() -> None:
    pack = OperationalPackConfig.model_validate(
        {
            "schema_version": "operational_pack.v1",
            "id": "trend_fixture",
            "version": "1.0.0",
            "display_name": "Trend Fixture",
            "description": "Trend baseline fixture.",
            "rules": [
                {
                    "id": "flat_mentions",
                    "rule_type": "trend_baseline",
                    "match": {"any_keywords": ["risk mention"]},
                    "trend": {
                        "current_window_minutes": 60,
                        "baseline_window_minutes": 240,
                        "minimum_current_count": 2,
                        "increase_factor": 2.0,
                        "minimum_delta_count": 1,
                    },
                    "finding_template": {
                        "title": "Rising risk mentions",
                        "summary": "Current risk mentions are elevated against the baseline.",
                        "severity": "medium",
                    },
                    "evidence_template": {"why_it_matters": "Trend changes need owner review."},
                    "action_template": {
                        "type": "review_trend",
                        "title": "Review rising risk mentions",
                        "summary": "Create a trend review note.",
                    },
                }
            ],
        }
    )
    db = FakeScopedDB()
    base_time = datetime(2026, 5, 4, 12, 0, tzinfo=UTC)
    for signal_id, minutes_ago, processed in [
        (1, 180, True),
        (2, 150, True),
        (3, 30, False),
        (4, 0, False),
    ]:
        db.signals.append(
            {
                "id": signal_id,
                "project_id": "demo",
                "group_id": "trend-feed",
                "raw_content": "risk mention",
                "signal_type": "trend_signal",
                "extra": {"subject_label": "Configurable Topic", "subject_kind": "topic"},
                "processed": processed,
                "created_at": base_time - timedelta(minutes=minutes_ago),
            }
        )

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert result.generated_change_ids == ()
    assert result.processed_signal_ids == ()


@pytest.mark.asyncio
async def test_rule_processor_generates_customer_and_policy_actions_from_same_engine() -> None:
    customer_pack = load_demo_pack("customer_signal_triage")
    policy_pack = load_demo_pack("policy_monitor")

    customer_db = FakeScopedDB()
    customer_db.signals.append(
        {
            "id": 1,
            "project_id": "demo",
            "group_id": "customer-demo-room",
            "raw_content": "If this is not fixed before renewal next week, we will pause expansion.",
            "signal_type": "local_chat",
            "sender_name": "Morgan Lee",
            "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
            "processed": False,
            "created_at": datetime(2026, 5, 2, tzinfo=UTC),
        }
    )
    customer_result = await OperationalActionRuleProcessor(
        project_id="demo",
        db=customer_db,
    ).process_pack(customer_pack)

    policy_db = FakeScopedDB()
    policy_db.signals.append(
        {
            "id": 2,
            "project_id": "demo",
            "group_id": "policy-demo-feed",
            "raw_content": "New reporting controls are required within 30 days and penalties may apply.",
            "signal_type": "policy_update",
            "sender_name": "Local Policy Fixture",
            "extra": {"subject_label": "Example Data Protection Bulletin", "subject_kind": "policy"},
            "processed": False,
            "created_at": datetime(2026, 5, 2, tzinfo=UTC),
        }
    )
    policy_result = await OperationalActionRuleProcessor(project_id="demo", db=policy_db).process_pack(policy_pack)

    assert customer_result.generated_change_ids
    assert policy_result.generated_change_ids
    assert customer_db.changes[0]["change_type"] == "business_action"
    assert policy_db.changes[0]["change_type"] == "business_action"
    assert customer_db.changes[0]["proposal_metadata"]["display"]["subject_label"] == "Customer"
    assert policy_db.changes[0]["proposal_metadata"]["display"]["subject_label"] == "Policy"
    assert customer_db.findings[0]["title"] == customer_db.changes[0]["description"]
    assert customer_db.proposals[0]["change_id"] == customer_db.changes[0]["id"]
    assert policy_db.proposals[0]["status"] == "pending"
    assert customer_db.updated_signal_ids == [1]
    assert policy_db.updated_signal_ids == [2]


@pytest.mark.asyncio
async def test_rule_processor_applies_project_approval_policy_to_proposals() -> None:
    pack = load_demo_pack("customer_signal_triage")
    db = FakeScopedDB()
    db.signals.append(
        {
            "id": 4,
            "project_id": "demo",
            "group_id": "customer-demo-room",
            "raw_content": "We will cancel service before renewal.",
            "signal_type": "local_chat",
            "sender_name": "Morgan Lee",
            "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
            "processed": False,
            "created_at": datetime(2026, 5, 2, tzinfo=UTC),
        }
    )

    await OperationalActionRuleProcessor(
        project_id="demo",
        db=db,
        approval_policy=ApprovalPolicy(approval_required=True, required_role="admin"),
    ).process_pack(pack)

    assert db.proposals[0]["approval_policy"]["required_role"] == "admin"


@pytest.mark.asyncio
async def test_operational_pack_approval_defaults_materialize_when_project_policy_absent() -> None:
    base_pack = load_operational_pack("customer_signal_triage")
    pack = base_pack.model_copy(
        update={
            "approval_defaults": base_pack.approval_defaults.model_copy(
                update={"required_role": "admin", "external_write_requires_approval": True}
            )
        }
    )
    db = FakeScopedDB()
    db.signals.append(
        {
            "id": 5,
            "project_id": "demo",
            "group_id": "customer-demo-room",
            "raw_content": "We may cancel service before renewal.",
            "signal_type": "local_chat",
            "sender_name": "Morgan Lee",
            "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
            "processed": False,
            "created_at": datetime(2026, 5, 2, tzinfo=UTC),
        }
    )

    await OperationalActionRuleProcessor(project_id="demo", db=db).process_operational_pack(pack)

    assert db.proposals[0]["approval_policy"]["required_role"] == "admin"
    assert db.proposals[0]["approval_policy"]["policy"]["external_write_requires_approval"] is True


@pytest.mark.asyncio
async def test_rule_processor_deduplicates_by_pack_rule_and_signal() -> None:
    pack = load_demo_pack("customer_signal_triage")
    db = FakeScopedDB()
    signal = {
        "id": 3,
        "project_id": "demo",
        "group_id": "customer-demo-room",
        "raw_content": "We will cancel service.",
        "signal_type": "local_chat",
        "sender_name": "Morgan Lee",
        "extra": {"subject_label": "Acme Retail", "subject_kind": "customer"},
        "processed": False,
    }
    metadata = build_operational_action_metadata(pack=pack, rule=pack.exception_rules[0], signal=signal).to_json_map()
    db.signals.append(dict(signal))
    db.changes.append({"id": 99, "change_type": "business_action", "proposal_metadata": metadata})

    result = await OperationalActionRuleProcessor(project_id="demo", db=db).process_pack(pack)

    assert result.generated_change_ids == ()
    assert result.skipped_duplicate_signal_ids == (3,)
    assert db.updated_signal_ids == [3]


@pytest.mark.asyncio
async def test_seed_pack_sample_signals_reuses_existing_fixture_rows() -> None:
    pack = load_demo_pack("customer_signal_triage")
    db = FakeScopedDB()

    first_ids = await seed_pack_sample_signals(project_id="demo", pack=pack, db=db)
    second_ids = await seed_pack_sample_signals(project_id="demo", pack=pack, db=db)

    assert first_ids == second_ids
    assert len(db.signals) == len(pack.sample_signals)
