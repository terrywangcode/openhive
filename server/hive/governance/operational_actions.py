"""Generic operational-action proposal metadata and demo pack processing.

The models in this module describe the scenario-agnostic loop:
Signal -> Finding -> Evidence Packet -> Proposed Action -> Approval -> Audit.
Business-specific labels, keywords, and sample data belong in pack YAML files,
not in this runtime module.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Literal, cast

import yaml
from packages.shared.api_types import JsonMap, JsonValue
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from hive.agent.scope import AgentScope
from hive.db.scoped import ScopedDB
from hive.governance.operational_policy import ApprovalPolicy
from hive.governance.project_entities import ProjectEntityAliasMatch, ProjectEntityRegistry

OPERATIONAL_ACTION_SCHEMA = "operational_action.v1"
OPERATIONAL_PACK_SCHEMA = "operational_pack.v1"
_DEFAULT_PACKS_ROOT = Path(__file__).resolve().parents[2] / "demo_packs" / "operational_action"


class OperationalActionSchemaError(ValueError):
    """Raised when operational-action metadata is invalid on a write path."""


class DemoPackError(ValueError):
    """Raised when a demo pack config is invalid or missing."""


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class OperationalSubject(_StrictModel):
    """Generic subject of a finding; concrete kinds come from pack config."""

    kind: str = "generic"
    label: str

    @field_validator("kind", "label")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("subject fields must be non-empty")
        return value.strip()


class EvidenceRef(_StrictModel):
    ref_type: str
    ref_id: str
    label: str


class EvidenceExcerpt(_StrictModel):
    text: str
    sender: str | None = None
    timestamp: str | None = None

    @field_validator("text")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("evidence excerpt text must be non-empty")
        return value.strip()


class OperationalFinding(_StrictModel):
    type: str
    title: str
    summary: str
    severity: Literal["low", "medium", "high"]
    subject: OperationalSubject = Field(default_factory=lambda: OperationalSubject(kind="generic", label="Generic"))
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("type", "title", "summary")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("finding text fields must be non-empty")
        return value.strip()


class EvidencePacket(_StrictModel):
    source_signal_ids: list[int | str] = Field(default_factory=list)
    refs: list[EvidenceRef] = Field(default_factory=list)
    excerpts: list[EvidenceExcerpt] = Field(default_factory=list)
    why_it_matters: str

    @field_validator("why_it_matters")
    @classmethod
    def _non_empty_reason(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("why_it_matters must be non-empty")
        return value.strip()

    @model_validator(mode="after")
    def _has_evidence(self) -> EvidencePacket:
        if not self.refs and not self.excerpts:
            raise ValueError("evidence_packet must include at least one ref or excerpt")
        return self


class ProposedActionTarget(_StrictModel):
    system: str = "openhive"
    label: str


class ProposedAction(_StrictModel):
    type: str
    title: str
    summary: str
    target: ProposedActionTarget = Field(default_factory=lambda: ProposedActionTarget(label="Project workspace"))
    payload: JsonMap = Field(default_factory=dict)
    requires_approval: bool = True

    @field_validator("type", "title", "summary")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("proposed action text fields must be non-empty")
        return value.strip()


class OperationalDisplay(_StrictModel):
    inbox_title: str = "Exceptions Inbox"
    subject_label: str = "Subject"
    action_label: str = "Proposed action"


class OperationalApplication(_StrictModel):
    type: Literal["business_action"] = "business_action"
    action: Literal["record_approved_action"] = "record_approved_action"
    path: str = "actions/approved-business-actions.md"
    mode: Literal["append", "replace"] = "append"

    @field_validator("path")
    @classmethod
    def _valid_relative_path(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("application path must be non-empty")
        parts = Path(stripped).parts
        if Path(stripped).is_absolute() or ".." in parts:
            raise ValueError("application path must stay relative to the project workspace")
        return stripped


class OperationalActionMetadata(_StrictModel):
    proposal_schema: Literal["operational_action.v1"] = OPERATIONAL_ACTION_SCHEMA
    finding: OperationalFinding
    evidence_packet: EvidencePacket
    proposed_action: ProposedAction
    display: OperationalDisplay = Field(default_factory=OperationalDisplay)
    application: OperationalApplication

    def to_json_map(self) -> JsonMap:
        return cast(JsonMap, self.model_dump(mode="json"))


@dataclass(frozen=True)
class OperationalActionReadResult:
    """Safe read-side parser result for API/dashboard consumers."""

    is_valid: bool
    metadata: OperationalActionMetadata | None
    reason: str | None = None


def validate_operational_action_metadata(payload: Mapping[str, object]) -> OperationalActionMetadata:
    """Validate metadata for generation/application paths and fail loudly."""
    try:
        return OperationalActionMetadata.model_validate(payload)
    except ValidationError as exc:
        raise OperationalActionSchemaError(str(exc)) from exc


def parse_operational_action_metadata(payload: object) -> OperationalActionReadResult:
    """Parse metadata for read-only paths without raising into the UI."""
    if not isinstance(payload, Mapping):
        return OperationalActionReadResult(is_valid=False, metadata=None, reason="metadata is not an object")
    if payload.get("proposal_schema") != OPERATIONAL_ACTION_SCHEMA:
        return OperationalActionReadResult(is_valid=False, metadata=None, reason="unsupported proposal schema")
    try:
        return OperationalActionReadResult(
            is_valid=True,
            metadata=OperationalActionMetadata.model_validate(payload),
        )
    except ValidationError as exc:
        return OperationalActionReadResult(is_valid=False, metadata=None, reason=str(exc))


class MatchConfig(_StrictModel):
    keywords: list[str] = Field(default_factory=list)
    regex: str | None = None

    @model_validator(mode="after")
    def _has_matcher(self) -> MatchConfig:
        if not self.keywords and not self.regex:
            raise ValueError("rule match must include keywords or regex")
        if self.regex:
            re.compile(self.regex)
        return self


class EvidenceConfig(_StrictModel):
    why_it_matters: str
    include_excerpt: bool = True
    include_sender: bool = True


class ActionConfig(_StrictModel):
    type: str
    title: str
    summary: str
    target_label: str = "Project workspace"
    application_action: Literal["record_approved_action"] = "record_approved_action"
    application_path: str = "actions/approved-business-actions.md"
    payload: JsonMap = Field(default_factory=dict)


class ExceptionRuleConfig(_StrictModel):
    id: str
    title: str
    summary: str
    severity: Literal["low", "medium", "high"]
    confidence: float = Field(ge=0.0, le=1.0)
    match: MatchConfig
    evidence: EvidenceConfig
    action: ActionConfig


class SignalSourceConfig(_StrictModel):
    type: str
    label: str


class SampleSignalConfig(_StrictModel):
    group_id: str
    raw_content: str
    signal_type: str | None = None
    severity: str | None = None
    sender_id: str | None = None
    sender_name: str | None = None
    subject_label: str
    subject_kind: str = "generic"
    extra: JsonMap = Field(default_factory=dict)


class DemoPackConfig(_StrictModel):
    id: str
    display_name: str
    inbox_title: str = "Exceptions Inbox"
    subject_label: str = "Subject"
    action_label: str = "Proposed action"
    signal_sources: list[SignalSourceConfig] = Field(default_factory=list)
    exception_rules: list[ExceptionRuleConfig]
    sample_signals: list[SampleSignalConfig] = Field(default_factory=list)


class DemoPackDocument(_StrictModel):
    demo_pack: DemoPackConfig


class SourceRequirementConfig(_StrictModel):
    capability: str
    recommended_connectors: list[str] = Field(default_factory=list)


class EntityRequirementConfig(_StrictModel):
    entity_type: str
    required: bool = False


class OperationalPackMatchConfig(_StrictModel):
    any_keywords: list[str] = Field(default_factory=list)
    regex: str | None = None
    fields: JsonMap = Field(default_factory=dict)
    entity_types: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _has_matcher(self) -> OperationalPackMatchConfig:
        if not self.any_keywords and not self.regex and not self.fields and not self.entity_types:
            raise ValueError("operational pack rule match must include keywords, regex, fields, or entity_types")
        if self.regex:
            re.compile(self.regex)
        return self

    @field_validator("entity_types")
    @classmethod
    def _validate_entity_types(cls, value: list[str]) -> list[str]:
        return _clean_unique_text_list(value, "entity_types")


class FindingTemplateConfig(_StrictModel):
    title: str
    summary: str
    severity: Literal["low", "medium", "high"]
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class EvidenceTemplateConfig(_StrictModel):
    why_it_matters: str
    include_excerpt: bool = True
    include_sender: bool = True


class ActionTemplateConfig(_StrictModel):
    type: str
    title: str
    summary: str
    target_label: str = "Project workspace"
    application_action: Literal["record_approved_action"] = "record_approved_action"
    application_path: str = "actions/approved-business-actions.md"
    payload: JsonMap = Field(default_factory=dict)


class AggregateThresholdConfig(_StrictModel):
    threshold_count: int = Field(ge=2)
    window_minutes: int = Field(default=60, ge=1)
    mark_matched_signals_processed: bool = True


class TrendBaselineConfig(_StrictModel):
    current_window_minutes: int = Field(default=60, ge=1)
    baseline_window_minutes: int = Field(default=1440, ge=1)
    minimum_current_count: int = Field(default=2, ge=1)
    increase_factor: float = Field(default=2.0, ge=1.0)
    minimum_delta_count: int = Field(default=1, ge=0)
    mark_current_signals_processed: bool = True


class DedupeSuppressionConfig(_StrictModel):
    window_minutes: int = Field(default=1440, ge=1)
    key_fields: list[str] = Field(default_factory=lambda: ["extra.subject_kind", "extra.subject_label"])
    mark_created_signals_processed: bool = True
    mark_suppressed_signals_processed: bool = True

    @field_validator("key_fields")
    @classmethod
    def _validate_key_fields(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in value:
            normalized = item.strip()
            if not normalized:
                raise ValueError("dedupe key_fields entries must be non-empty")
            if normalized in seen:
                continue
            seen.add(normalized)
            cleaned.append(normalized)
        if not cleaned:
            raise ValueError("dedupe key_fields must include at least one field")
        return cleaned


OperationalPackRuleType = Literal[
    "single_signal_match",
    "structured_field_match",
    "aggregate_threshold",
    "trend_baseline",
    "dedupe_suppression",
    "work_run_trigger",
    "publish_proposal",
]
_SINGLE_SIGNAL_RULE_TYPES: frozenset[str] = frozenset(
    {"single_signal_match", "structured_field_match", "work_run_trigger", "publish_proposal"}
)


class OperationalPackRuleConfig(_StrictModel):
    id: str
    rule_type: OperationalPackRuleType
    match: OperationalPackMatchConfig
    finding_template: FindingTemplateConfig
    evidence_template: EvidenceTemplateConfig
    action_template: ActionTemplateConfig
    aggregate: AggregateThresholdConfig | None = None
    trend: TrendBaselineConfig | None = None
    dedupe: DedupeSuppressionConfig | None = None

    @model_validator(mode="after")
    def _validate_rule_shape(self) -> OperationalPackRuleConfig:
        if self.rule_type == "aggregate_threshold" and self.aggregate is None:
            raise ValueError("aggregate_threshold rules require aggregate config")
        if self.rule_type == "trend_baseline" and self.trend is None:
            raise ValueError("trend_baseline rules require trend config")
        if self.rule_type == "dedupe_suppression" and self.dedupe is None:
            raise ValueError("dedupe_suppression rules require dedupe config")
        if self.rule_type == "publish_proposal":
            if self.action_template.payload.get("requires_review_before_publish") is not True:
                raise ValueError("publish_proposal rules require payload.requires_review_before_publish=true")
            if self.action_template.payload.get("requires_target_binding") is not True:
                raise ValueError("publish_proposal rules require payload.requires_target_binding=true")
        return self


class OperationalPackApprovalDefaults(_StrictModel):
    required_role: str | None = None
    external_write_requires_approval: bool = True


class OperationalPackDashboardConfig(_StrictModel):
    inbox_title: str = "Action Inbox"
    subject_label: str = "Subject"
    action_label: str = "Proposed action"


class OperationalPackConfig(_StrictModel):
    schema_version: Literal["operational_pack.v1"] = OPERATIONAL_PACK_SCHEMA
    id: str
    version: str
    display_name: str
    description: str
    source_requirements: list[SourceRequirementConfig] = Field(default_factory=list)
    entity_requirements: list[EntityRequirementConfig] = Field(default_factory=list)
    rules: list[OperationalPackRuleConfig]
    approval_defaults: OperationalPackApprovalDefaults = Field(default_factory=OperationalPackApprovalDefaults)
    dashboard: OperationalPackDashboardConfig = Field(default_factory=OperationalPackDashboardConfig)
    sample_signals: list[SampleSignalConfig] = Field(default_factory=list)


class OperationalPackDocument(_StrictModel):
    operational_pack: OperationalPackConfig


def load_demo_pack(pack_id: str, packs_root: Path | None = None) -> DemoPackConfig:
    """Load one local YAML pack by id as a legacy demo-compatible view."""
    root = packs_root or _DEFAULT_PACKS_ROOT
    path = root / f"{pack_id}.yaml"
    if not path.exists():
        available = ", ".join(sorted(item.stem for item in root.glob("*.yaml"))) if root.exists() else ""
        raise DemoPackError(f"Demo pack {pack_id!r} not found. Available: {available or '(none)'}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, Mapping):
            raise DemoPackError("pack YAML must be a mapping")
        if "demo_pack" in raw:
            return DemoPackDocument.model_validate(raw).demo_pack
        if "operational_pack" in raw:
            return operational_pack_to_demo_pack(OperationalPackDocument.model_validate(raw).operational_pack)
    except (OSError, ValidationError, yaml.YAMLError) as exc:
        raise DemoPackError(f"Failed to load demo pack {pack_id!r}: {exc}") from exc
    raise DemoPackError(f"Pack {pack_id!r} must contain demo_pack or operational_pack.")


def load_operational_pack(pack_id: str, packs_root: Path | None = None) -> OperationalPackConfig:
    """Load an operational_pack.v1 YAML file, with demo_pack compatibility."""
    root = packs_root or _DEFAULT_PACKS_ROOT
    path = root / f"{pack_id}.yaml"
    if not path.exists():
        available = ", ".join(sorted(item.stem for item in root.glob("*.yaml"))) if root.exists() else ""
        raise DemoPackError(f"Operational pack {pack_id!r} not found. Available: {available or '(none)'}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, Mapping):
            raise DemoPackError("pack YAML must be a mapping")
        if "operational_pack" in raw:
            return OperationalPackDocument.model_validate(raw).operational_pack
        if "demo_pack" in raw:
            demo_pack = DemoPackDocument.model_validate(raw).demo_pack
            return operational_pack_from_demo_pack(demo_pack)
    except DemoPackError:
        raise
    except (OSError, ValidationError, yaml.YAMLError) as exc:
        raise DemoPackError(f"Failed to load operational pack {pack_id!r}: {exc}") from exc
    raise DemoPackError(f"Pack {pack_id!r} must contain operational_pack or demo_pack.")


def list_operational_pack_ids(packs_root: Path | None = None) -> list[str]:
    return list_demo_pack_ids(packs_root=packs_root)


def operational_pack_from_demo_pack(pack: DemoPackConfig) -> OperationalPackConfig:
    """Convert existing demo_pack YAML into the new operational_pack.v1 shape."""
    return OperationalPackConfig(
        id=pack.id,
        version="0.1.0-demo",
        display_name=pack.display_name,
        description=f"Compatibility view for demo pack {pack.display_name}.",
        source_requirements=[
            SourceRequirementConfig(
                capability=f"{source.type}.read",
                recommended_connectors=[],
            )
            for source in pack.signal_sources
        ],
        rules=[
            OperationalPackRuleConfig(
                id=rule.id,
                rule_type="single_signal_match",
                match=OperationalPackMatchConfig(any_keywords=list(rule.match.keywords), regex=rule.match.regex),
                finding_template=FindingTemplateConfig(
                    title=rule.title,
                    summary=rule.summary,
                    severity=rule.severity,
                    confidence=rule.confidence,
                ),
                evidence_template=EvidenceTemplateConfig(
                    why_it_matters=rule.evidence.why_it_matters,
                    include_excerpt=rule.evidence.include_excerpt,
                    include_sender=rule.evidence.include_sender,
                ),
                action_template=ActionTemplateConfig(
                    type=rule.action.type,
                    title=rule.action.title,
                    summary=rule.action.summary,
                    target_label=rule.action.target_label,
                    application_action=rule.action.application_action,
                    application_path=rule.action.application_path,
                    payload=rule.action.payload,
                ),
            )
            for rule in pack.exception_rules
        ],
        dashboard=OperationalPackDashboardConfig(
            inbox_title=pack.inbox_title,
            subject_label=pack.subject_label,
            action_label=pack.action_label,
        ),
        sample_signals=list(pack.sample_signals),
    )


def operational_pack_to_demo_pack(pack: OperationalPackConfig) -> DemoPackConfig:
    """Convert executable operational_pack.v1 single-signal rules to the existing processor shape."""
    return DemoPackConfig(
        id=pack.id,
        display_name=pack.display_name,
        inbox_title=pack.dashboard.inbox_title,
        subject_label=pack.dashboard.subject_label,
        action_label=pack.dashboard.action_label,
        signal_sources=[
            SignalSourceConfig(type=requirement.capability.removesuffix(".read"), label=requirement.capability)
            for requirement in pack.source_requirements
        ],
        exception_rules=[
            ExceptionRuleConfig(
                id=rule.id,
                title=rule.finding_template.title,
                summary=rule.finding_template.summary,
                severity=rule.finding_template.severity,
                confidence=rule.finding_template.confidence,
                match=MatchConfig(keywords=list(rule.match.any_keywords), regex=rule.match.regex),
                evidence=EvidenceConfig(
                    why_it_matters=rule.evidence_template.why_it_matters,
                    include_excerpt=rule.evidence_template.include_excerpt,
                    include_sender=rule.evidence_template.include_sender,
                ),
                action=ActionConfig(
                    type=rule.action_template.type,
                    title=rule.action_template.title,
                    summary=rule.action_template.summary,
                    target_label=rule.action_template.target_label,
                    application_action=rule.action_template.application_action,
                    application_path=rule.action_template.application_path,
                    payload=rule.action_template.payload,
                ),
            )
            for rule in pack.rules
            if rule.rule_type == "single_signal_match"
        ],
        sample_signals=list(pack.sample_signals),
    )


def list_demo_pack_ids(packs_root: Path | None = None) -> list[str]:
    root = packs_root or _DEFAULT_PACKS_ROOT
    if not root.exists():
        return []
    return sorted(path.stem for path in root.glob("*.yaml"))


@dataclass(frozen=True)
class OperationalActionProcessingResult:
    generated_change_ids: tuple[int, ...]
    processed_signal_ids: tuple[int, ...]
    skipped_duplicate_signal_ids: tuple[int, ...]


@dataclass(frozen=True)
class TrendBaselineMatch:
    current_signals: list[dict[str, object]]
    baseline_count: int
    entity_match: ProjectEntityAliasMatch | None = None


@dataclass(frozen=True)
class RuleSignalGroup:
    key: str
    signals: list[dict[str, object]]
    entity_match: ProjectEntityAliasMatch | None = None


@dataclass(frozen=True)
class DedupeSuppressionRecord:
    pack_id: str
    rule_id: str
    key_hash: str
    created_at: datetime


class OperationalActionRuleProcessor:
    """Deterministically convert scoped signal rows into governed action proposals."""

    def __init__(
        self,
        *,
        project_id: str,
        db: ScopedDB | None = None,
        session_factory=None,
        approval_policy: ApprovalPolicy | None = None,
    ) -> None:
        self.project_id = project_id
        self.approval_policy = approval_policy
        self.db = db or ScopedDB(
            AgentScope(project_id=project_id, agent_id=f"operational-action:{project_id}"),
            session_factory,
        )

    async def process_pack(self, pack: DemoPackConfig) -> OperationalActionProcessingResult:
        signals = await self.db.query("signal_queue", processed=False)
        existing_keys = await self._existing_dedupe_keys()
        generated_ids: list[int] = []
        processed_ids: list[int] = []
        duplicate_ids: list[int] = []

        for signal in signals:
            signal_id = _required_int(signal.get("id"), "signal id")
            matched_any = False
            duplicate_for_signal = False
            for rule in pack.exception_rules:
                if not _rule_matches(rule, str(signal.get("raw_content") or "")):
                    continue
                matched_any = True
                dedupe_key = _dedupe_key(pack.id, rule.id, [signal_id])
                if dedupe_key in existing_keys:
                    duplicate_for_signal = True
                    continue
                metadata = build_operational_action_metadata(pack=pack, rule=rule, signal=signal)
                change_id = await self._create_pending_business_action(
                    metadata,
                    approval_policy=self.approval_policy,
                )
                generated_ids.append(change_id)
                existing_keys.add(dedupe_key)
            await self.db.update_one(
                "signal_queue",
                signal_id,
                processed=True,
                processed_at=datetime.now(UTC).replace(tzinfo=None),
            )
            processed_ids.append(signal_id)
            if matched_any and duplicate_for_signal:
                duplicate_ids.append(signal_id)

        return OperationalActionProcessingResult(
            generated_change_ids=tuple(generated_ids),
            processed_signal_ids=tuple(processed_ids),
            skipped_duplicate_signal_ids=tuple(duplicate_ids),
        )

    async def process_operational_pack(
        self,
        pack: OperationalPackConfig,
        *,
        signal_ids: Iterable[int] | None = None,
        mark_signals_processed: bool = True,
    ) -> OperationalActionProcessingResult:
        """Process deterministic operational_pack.v1 rules without model calls."""
        explicit_signal_ids = set(signal_ids) if signal_ids is not None else None
        if explicit_signal_ids is None:
            signals = await self.db.query("signal_queue", processed=False)
        else:
            signals = [
                row
                for row in await self.db.query("signal_queue")
                if _required_int(row.get("id"), "signal id") in explicit_signal_ids
            ]
        all_signals = (
            await self.db.query("signal_queue")
            if any(rule.rule_type == "trend_baseline" for rule in pack.rules)
            else signals
        )
        business_action_rows = await self._existing_business_action_rows()
        existing_keys = _dedupe_keys_from_changes(business_action_rows)
        suppression_records = _dedupe_suppression_records_from_changes(business_action_rows)
        entity_match_signals = all_signals if any(rule.match.entity_types for rule in pack.rules) else signals
        entity_matches_by_signal_id = await self._entity_matches_by_signal_id(entity_match_signals, pack)
        generated_ids: list[int] = []
        processed_ids: set[int] = set()
        duplicate_ids: set[int] = set()
        pending_signal_ids = {_required_int(signal.get("id"), "signal id") for signal in signals}
        pack_approval_policy = self.approval_policy or _approval_policy_from_pack_defaults(pack)

        for rule in pack.rules:
            if rule.rule_type in _SINGLE_SIGNAL_RULE_TYPES:
                for signal in signals:
                    signal_id = _required_int(signal.get("id"), "signal id")
                    entity_matches = entity_matches_by_signal_id.get(signal_id, [])
                    if not _operational_rule_matches(rule, signal, entity_matches=entity_matches):
                        continue
                    dedupe_key = _dedupe_key(pack.id, rule.id, [signal_id])
                    if dedupe_key in existing_keys:
                        duplicate_ids.add(signal_id)
                        processed_ids.add(signal_id)
                        continue
                    metadata = build_operational_action_metadata_from_operational_rule(
                        pack=pack,
                        rule=rule,
                        signals=[signal],
                        entity_match=_first_rule_entity_match(rule, entity_matches),
                    )
                    generated_ids.append(
                        await self._create_pending_business_action(
                            metadata,
                            approval_policy=pack_approval_policy,
                        )
                    )
                    existing_keys.add(dedupe_key)
                    processed_ids.add(signal_id)
            elif rule.rule_type == "dedupe_suppression":
                if rule.dedupe is None:
                    continue
                for signal in signals:
                    signal_id = _required_int(signal.get("id"), "signal id")
                    entity_matches = entity_matches_by_signal_id.get(signal_id, [])
                    if not _operational_rule_matches(rule, signal, entity_matches=entity_matches):
                        continue
                    key_hash = _dedupe_suppression_key_hash(rule, signal)
                    signal_time = _signal_created_at(signal)
                    cutoff = signal_time - timedelta(minutes=rule.dedupe.window_minutes)
                    if _has_recent_suppression(
                        suppression_records,
                        pack_id=pack.id,
                        rule_id=rule.id,
                        key_hash=key_hash,
                        cutoff=cutoff,
                    ):
                        duplicate_ids.add(signal_id)
                        if rule.dedupe.mark_suppressed_signals_processed:
                            processed_ids.add(signal_id)
                        continue
                    metadata = build_operational_action_metadata_from_operational_rule(
                        pack=pack,
                        rule=rule,
                        signals=[signal],
                        entity_match=_first_rule_entity_match(rule, entity_matches),
                        computed_payload={
                            "dedupe_suppression": {
                                "key_hash": key_hash,
                                "window_minutes": rule.dedupe.window_minutes,
                                "key_fields": list(rule.dedupe.key_fields),
                            }
                        },
                    )
                    generated_ids.append(
                        await self._create_pending_business_action(
                            metadata,
                            approval_policy=pack_approval_policy,
                        )
                    )
                    suppression_records.append(
                        DedupeSuppressionRecord(
                            pack_id=pack.id,
                            rule_id=rule.id,
                            key_hash=key_hash,
                            created_at=signal_time,
                        )
                    )
                    if rule.dedupe.mark_created_signals_processed:
                        processed_ids.add(signal_id)
            elif rule.rule_type == "aggregate_threshold":
                for match_group in _aggregate_window_match_groups(
                    rule,
                    signals,
                    entity_matches_by_signal_id=entity_matches_by_signal_id,
                ):
                    matched_signals = match_group.signals
                    if len(matched_signals) < _aggregate_threshold_count(rule):
                        continue
                    signal_ids = [_required_int(signal.get("id"), "signal id") for signal in matched_signals]
                    dedupe_key = _dedupe_key(pack.id, rule.id, signal_ids)
                    if dedupe_key in existing_keys:
                        duplicate_ids.update(signal_ids)
                        processed_ids.update(signal_ids)
                        continue
                    metadata = build_operational_action_metadata_from_operational_rule(
                        pack=pack,
                        rule=rule,
                        signals=matched_signals,
                        entity_match=match_group.entity_match,
                    )
                    generated_ids.append(
                        await self._create_pending_business_action(
                            metadata,
                            approval_policy=pack_approval_policy,
                        )
                    )
                    existing_keys.add(dedupe_key)
                    if rule.aggregate and rule.aggregate.mark_matched_signals_processed:
                        processed_ids.update(signal_ids)
            elif rule.rule_type == "trend_baseline":
                for trend_match in _trend_baseline_matches(
                    rule,
                    all_signals=all_signals,
                    pending_signals=signals,
                    entity_matches_by_signal_id=entity_matches_by_signal_id,
                ):
                    signal_ids = [
                        _required_int(signal.get("id"), "signal id") for signal in trend_match.current_signals
                    ]
                    pending_current_ids = [signal_id for signal_id in signal_ids if signal_id in pending_signal_ids]
                    dedupe_key = _dedupe_key(pack.id, rule.id, signal_ids)
                    if dedupe_key in existing_keys:
                        duplicate_ids.update(pending_current_ids)
                        processed_ids.update(pending_current_ids)
                        continue
                    metadata = build_operational_action_metadata_from_operational_rule(
                        pack=pack,
                        rule=rule,
                        signals=trend_match.current_signals,
                        entity_match=trend_match.entity_match,
                        computed_payload={
                            "trend_baseline": {
                                "current_count": len(trend_match.current_signals),
                                "baseline_count": trend_match.baseline_count,
                                "current_window_minutes": rule.trend.current_window_minutes if rule.trend else None,
                                "baseline_window_minutes": rule.trend.baseline_window_minutes if rule.trend else None,
                                "increase_factor": rule.trend.increase_factor if rule.trend else None,
                                "minimum_delta_count": rule.trend.minimum_delta_count if rule.trend else None,
                            }
                        },
                    )
                    generated_ids.append(
                        await self._create_pending_business_action(
                            metadata,
                            approval_policy=pack_approval_policy,
                        )
                    )
                    existing_keys.add(dedupe_key)
                    if rule.trend and rule.trend.mark_current_signals_processed:
                        processed_ids.update(pending_current_ids)
            else:
                continue

        if mark_signals_processed:
            for signal_id in sorted(processed_ids):
                await self.db.update_one(
                    "signal_queue",
                    signal_id,
                    processed=True,
                    processed_at=datetime.now(UTC).replace(tzinfo=None),
                )

        return OperationalActionProcessingResult(
            generated_change_ids=tuple(generated_ids),
            processed_signal_ids=tuple(sorted(processed_ids)),
            skipped_duplicate_signal_ids=tuple(sorted(duplicate_ids)),
        )

    async def _create_pending_business_action(
        self,
        metadata: OperationalActionMetadata,
        *,
        approval_policy: ApprovalPolicy | None,
    ) -> int:
        change = await self.db.insert(
            "agent_changes",
            agent_id=f"keeper:{self.project_id}",
            change_type="business_action",
            description=metadata.finding.title,
            diff_content=None,
            proposal_risk_level=metadata.finding.severity,
            proposal_auto_apply=False,
            proposal_application_safe=True,
            proposal_metadata=metadata.to_json_map(),
            triggered_by="keeper",
            status="pending",
        )
        change_id = _required_int(change.get("id"), "change id")
        from hive.governance.operational_store import OperationalActionStore

        await OperationalActionStore(self.db).materialize_from_change(
            change_id=change_id,
            metadata=metadata.to_json_map(),
            status="pending",
            approval_policy=approval_policy,
        )
        return change_id

    async def _existing_dedupe_keys(self) -> set[str]:
        rows = await self._existing_business_action_rows()
        return _dedupe_keys_from_changes(rows)

    async def _existing_business_action_rows(self) -> list[dict[str, object]]:
        return await self.db.query("agent_changes", change_type="business_action")

    async def _entity_matches_by_signal_id(
        self,
        signals: Iterable[Mapping[str, object]],
        pack: OperationalPackConfig,
    ) -> dict[int, list[ProjectEntityAliasMatch]]:
        if not any(rule.match.entity_types for rule in pack.rules):
            return {}
        registry = ProjectEntityRegistry(self.db)
        matches_by_signal_id: dict[int, list[ProjectEntityAliasMatch]] = {}
        for signal in signals:
            signal_id = _required_int(signal.get("id"), "signal id")
            matches_by_signal_id[signal_id] = await registry.match_aliases(str(signal.get("raw_content") or ""))
        return matches_by_signal_id


def _dedupe_keys_from_changes(rows: Iterable[Mapping[str, object]]) -> set[str]:
    keys: set[str] = set()
    for row in rows:
        metadata = row.get("proposal_metadata")
        parsed = parse_operational_action_metadata(metadata)
        if not parsed.is_valid or parsed.metadata is None:
            continue
        pack_id = _metadata_text(metadata, "demo_pack_id") or _metadata_text(metadata, "operational_pack_id")
        rule_id = parsed.metadata.finding.type
        signal_ids = parsed.metadata.evidence_packet.source_signal_ids
        if pack_id:
            keys.add(_dedupe_key(pack_id, rule_id, signal_ids))
    return keys


def _approval_policy_from_pack_defaults(pack: OperationalPackConfig) -> ApprovalPolicy:
    return ApprovalPolicy(
        approval_required=True,
        required_role=pack.approval_defaults.required_role or "pm",
        external_write_requires_approval=pack.approval_defaults.external_write_requires_approval,
    )


def build_operational_action_metadata(
    *,
    pack: DemoPackConfig,
    rule: ExceptionRuleConfig,
    signal: Mapping[str, object],
) -> OperationalActionMetadata:
    signal_id = _required_int(signal.get("id"), "signal id")
    raw_content = str(signal.get("raw_content") or "").strip()
    if not raw_content:
        raise OperationalActionSchemaError("signal raw_content must be non-empty")
    extra = signal.get("extra") if isinstance(signal.get("extra"), Mapping) else {}
    subject_label = str(extra.get("subject_label") or pack.display_name).strip()
    subject_kind = str(extra.get("subject_kind") or "generic").strip()
    sender = str(signal.get("sender_name") or "").strip() or None
    created_at = signal.get("created_at")
    timestamp = created_at.isoformat() if isinstance(created_at, datetime) else None
    source_label = _source_label(pack, str(signal.get("signal_type") or ""))
    metadata = OperationalActionMetadata(
        finding=OperationalFinding(
            type=rule.id,
            title=rule.title,
            summary=rule.summary,
            severity=rule.severity,
            confidence=rule.confidence,
            subject=OperationalSubject(kind=subject_kind, label=subject_label),
        ),
        evidence_packet=EvidencePacket(
            source_signal_ids=[signal_id],
            refs=[EvidenceRef(ref_type="signal", ref_id=str(signal_id), label=source_label)],
            excerpts=[
                EvidenceExcerpt(
                    text=_excerpt(raw_content),
                    sender=sender if rule.evidence.include_sender else None,
                    timestamp=timestamp,
                )
            ] if rule.evidence.include_excerpt else [],
            why_it_matters=rule.evidence.why_it_matters,
        ),
        proposed_action=ProposedAction(
            type=rule.action.type,
            title=rule.action.title,
            summary=rule.action.summary,
            target=ProposedActionTarget(system="openhive", label=rule.action.target_label),
            payload={**rule.action.payload, "demo_pack_id": pack.id},
            requires_approval=True,
        ),
        display=OperationalDisplay(
            inbox_title=pack.inbox_title,
            subject_label=pack.subject_label,
            action_label=pack.action_label,
        ),
        application=OperationalApplication(
            type="business_action",
            action=rule.action.application_action,
            path=rule.action.application_path,
            mode="append",
        ),
    )
    return metadata


def build_operational_action_metadata_from_operational_rule(
    *,
    pack: OperationalPackConfig,
    rule: OperationalPackRuleConfig,
    signals: list[Mapping[str, object]],
    entity_match: ProjectEntityAliasMatch | None = None,
    computed_payload: JsonMap | None = None,
) -> OperationalActionMetadata:
    if not signals:
        raise OperationalActionSchemaError("operational rule metadata requires at least one signal")
    signal_ids = [_required_int(signal.get("id"), "signal id") for signal in signals]
    first_signal = signals[0]
    raw_content = str(first_signal.get("raw_content") or "").strip()
    if not raw_content:
        raise OperationalActionSchemaError("signal raw_content must be non-empty")
    extra = first_signal.get("extra") if isinstance(first_signal.get("extra"), Mapping) else {}
    subject_label = (
        entity_match.display_name
        if entity_match is not None
        else str(extra.get("subject_label") or pack.display_name).strip()
    )
    subject_kind = (
        entity_match.entity_type
        if entity_match is not None
        else str(extra.get("subject_kind") or "generic").strip()
    )
    timestamp = _signal_timestamp(first_signal)
    excerpts = [
        EvidenceExcerpt(
            text=_excerpt(str(signal.get("raw_content") or "")),
            sender=str(signal.get("sender_name") or "").strip() or None,
            timestamp=_signal_timestamp(signal),
        )
        for signal in signals
        if rule.evidence_template.include_excerpt and str(signal.get("raw_content") or "").strip()
    ]
    if not rule.evidence_template.include_sender:
        excerpts = [
            excerpt.model_copy(update={"sender": None})
            for excerpt in excerpts
        ]
    metadata = OperationalActionMetadata(
        finding=OperationalFinding(
            type=rule.id,
            title=rule.finding_template.title,
            summary=rule.finding_template.summary,
            severity=rule.finding_template.severity,
            confidence=rule.finding_template.confidence,
            subject=OperationalSubject(kind=subject_kind, label=subject_label),
        ),
        evidence_packet=EvidencePacket(
            source_signal_ids=signal_ids,
            refs=[
                EvidenceRef(ref_type="signal", ref_id=str(signal_id), label="Signal")
                for signal_id in signal_ids
            ],
            excerpts=excerpts,
            why_it_matters=rule.evidence_template.why_it_matters,
        ),
        proposed_action=ProposedAction(
            type=rule.action_template.type,
            title=rule.action_template.title,
            summary=rule.action_template.summary,
            target=ProposedActionTarget(system="openhive", label=rule.action_template.target_label),
            payload={
                **rule.action_template.payload,
                **(computed_payload or {}),
                **_entity_ref_payload(entity_match),
                "operational_pack_id": pack.id,
                "operational_pack_version": pack.version,
            },
            requires_approval=True,
        ),
        display=OperationalDisplay(
            inbox_title=pack.dashboard.inbox_title,
            subject_label=pack.dashboard.subject_label,
            action_label=pack.dashboard.action_label,
        ),
        application=OperationalApplication(
            type="business_action",
            action=rule.action_template.application_action,
            path=rule.action_template.application_path,
            mode="append",
        ),
    )
    if timestamp is None:
        return metadata
    return metadata


def _rule_matches(rule: ExceptionRuleConfig, text: str) -> bool:
    normalized = text.casefold()
    for keyword in rule.match.keywords:
        if keyword.casefold() in normalized:
            return True
    if rule.match.regex and re.search(rule.match.regex, text, flags=re.IGNORECASE):
        return True
    return False


def _operational_rule_matches(
    rule: OperationalPackRuleConfig,
    signal: Mapping[str, object],
    *,
    entity_matches: Iterable[ProjectEntityAliasMatch] = (),
) -> bool:
    has_entity_matcher = bool(rule.match.entity_types)
    if has_entity_matcher and _first_rule_entity_match(rule, entity_matches) is None:
        return False
    has_non_entity_matcher = bool(rule.match.any_keywords or rule.match.regex or rule.match.fields)
    if has_entity_matcher and not has_non_entity_matcher:
        return True
    text = str(signal.get("raw_content") or "")
    normalized = text.casefold()
    for keyword in rule.match.any_keywords:
        if keyword.casefold() in normalized:
            return True
    if rule.match.regex and re.search(rule.match.regex, text, flags=re.IGNORECASE):
        return True
    return _fields_match(rule.match.fields, signal)


def _first_rule_entity_match(
    rule: OperationalPackRuleConfig,
    entity_matches: Iterable[ProjectEntityAliasMatch],
) -> ProjectEntityAliasMatch | None:
    allowed_types = set(rule.match.entity_types)
    if not allowed_types:
        return None
    for match in entity_matches:
        if match.entity_type in allowed_types:
            return match
    return None


def _aggregate_window_match_groups(
    rule: OperationalPackRuleConfig,
    signals: list[dict[str, object]],
    *,
    entity_matches_by_signal_id: Mapping[int, list[ProjectEntityAliasMatch]],
) -> list[RuleSignalGroup]:
    matched_groups = _rule_matching_signal_groups(
        rule,
        signals,
        entity_matches_by_signal_id=entity_matches_by_signal_id,
    )
    if not matched_groups or rule.aggregate is None:
        return []
    windowed_groups: list[RuleSignalGroup] = []
    for group in matched_groups:
        anchor = max(_signal_created_at(signal) for signal in group.signals)
        start = anchor - timedelta(minutes=rule.aggregate.window_minutes)
        windowed = [signal for signal in group.signals if _signal_created_at(signal) >= start]
        if windowed:
            windowed_groups.append(
                RuleSignalGroup(
                    key=group.key,
                    signals=sorted(windowed, key=lambda signal: _required_int(signal.get("id"), "signal id")),
                    entity_match=group.entity_match,
                )
            )
    return windowed_groups


def _aggregate_threshold_count(rule: OperationalPackRuleConfig) -> int:
    if rule.aggregate is None:
        return 0
    return rule.aggregate.threshold_count


def _trend_baseline_matches(
    rule: OperationalPackRuleConfig,
    *,
    all_signals: list[dict[str, object]],
    pending_signals: list[dict[str, object]],
    entity_matches_by_signal_id: Mapping[int, list[ProjectEntityAliasMatch]],
) -> list[TrendBaselineMatch]:
    if rule.trend is None:
        return []
    pending_groups = _rule_matching_signal_groups(
        rule,
        pending_signals,
        entity_matches_by_signal_id=entity_matches_by_signal_id,
    )
    if not pending_groups:
        return []
    all_groups = {
        group.key: group
        for group in _rule_matching_signal_groups(
            rule,
            all_signals,
            entity_matches_by_signal_id=entity_matches_by_signal_id,
        )
    }
    matches: list[TrendBaselineMatch] = []
    for pending_group in pending_groups:
        anchor = max(_signal_created_at(signal) for signal in pending_group.signals)
        current_start = anchor - timedelta(minutes=rule.trend.current_window_minutes)
        baseline_start = current_start - timedelta(minutes=rule.trend.baseline_window_minutes)
        matched = all_groups[pending_group.key].signals
        current_signals = [
            signal
            for signal in matched
            if current_start <= _signal_created_at(signal) <= anchor
        ]
        baseline_count = sum(
            1
            for signal in matched
            if baseline_start <= _signal_created_at(signal) < current_start
        )
        current_count = len(current_signals)
        if current_count < rule.trend.minimum_current_count:
            continue
        required_current_count = (baseline_count * rule.trend.increase_factor) + rule.trend.minimum_delta_count
        if current_count < required_current_count:
            continue
        matches.append(
            TrendBaselineMatch(
                current_signals=sorted(
                    current_signals,
                    key=lambda signal: _required_int(signal.get("id"), "signal id"),
                ),
                baseline_count=baseline_count,
                entity_match=pending_group.entity_match,
            )
        )
    return matches


def _rule_matching_signal_groups(
    rule: OperationalPackRuleConfig,
    signals: list[dict[str, object]],
    *,
    entity_matches_by_signal_id: Mapping[int, list[ProjectEntityAliasMatch]],
) -> list[RuleSignalGroup]:
    grouped: dict[str, RuleSignalGroup] = {}
    for signal in signals:
        signal_id = _required_int(signal.get("id"), "signal id")
        entity_matches = entity_matches_by_signal_id.get(signal_id, [])
        if not _operational_rule_matches(rule, signal, entity_matches=entity_matches):
            continue
        entity_match = _first_rule_entity_match(rule, entity_matches)
        group_key = entity_match.entity_id if entity_match is not None else "__all__"
        existing = grouped.get(group_key)
        if existing is None:
            grouped[group_key] = RuleSignalGroup(
                key=group_key,
                signals=[signal],
                entity_match=entity_match,
            )
        else:
            existing.signals.append(signal)
    return sorted(
        grouped.values(),
        key=lambda group: min(_required_int(signal.get("id"), "signal id") for signal in group.signals),
    )


def _fields_match(fields: Mapping[str, object], signal: Mapping[str, object]) -> bool:
    for key, expected in fields.items():
        actual = _nested_signal_value(signal, key)
        if not _field_value_matches(actual, expected):
            return False
    return bool(fields)


def _field_value_matches(actual: object, expected: object) -> bool:
    if isinstance(actual, list):
        if isinstance(expected, list):
            return all(item in actual for item in expected)
        return expected in actual
    if isinstance(expected, list):
        return actual in expected
    return actual == expected


def _nested_signal_value(signal: Mapping[str, object], dotted_key: str) -> object:
    value: object = signal
    for part in dotted_key.split("."):
        if not isinstance(value, Mapping):
            return None
        value = value.get(part)
    return value


def _entity_ref_payload(entity_match: ProjectEntityAliasMatch | None) -> JsonMap:
    if entity_match is None:
        return {}
    return {
        "entity_ref": {
            "entity_id": entity_match.entity_id,
            "entity_type": entity_match.entity_type,
            "entity_key": entity_match.entity_key,
            "display_name": entity_match.display_name,
            "matched_alias": entity_match.alias,
        }
    }


def _clean_unique_text_list(value: list[str], field_name: str) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in value:
        normalized = item.strip()
        if not normalized:
            raise ValueError(f"{field_name} entries must be non-empty")
        if normalized in seen:
            continue
        seen.add(normalized)
        cleaned.append(normalized)
    return cleaned


def _signal_created_at(signal: Mapping[str, object]) -> datetime:
    created_at = signal.get("created_at")
    if isinstance(created_at, datetime):
        if created_at.tzinfo is None:
            return created_at.replace(tzinfo=UTC)
        return created_at.astimezone(UTC)
    return datetime.now(UTC)


def _signal_timestamp(signal: Mapping[str, object]) -> str | None:
    created_at = signal.get("created_at")
    return created_at.isoformat() if isinstance(created_at, datetime) else None


def _source_label(pack: DemoPackConfig, signal_type: str) -> str:
    for source in pack.signal_sources:
        if source.type == signal_type:
            return source.label
    if pack.signal_sources:
        return pack.signal_sources[0].label
    return "Signal"


def _excerpt(text: str, limit: int = 500) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1].rstrip() + "..."


def _dedupe_key(pack_id: str, rule_id: str, signal_ids: Iterable[int | str]) -> str:
    joined_ids = ",".join(str(item) for item in sorted(signal_ids, key=lambda value: str(value)))
    return f"{pack_id}:{rule_id}:{joined_ids}"


def _dedupe_suppression_records_from_changes(
    rows: Iterable[Mapping[str, object]],
) -> list[DedupeSuppressionRecord]:
    records: list[DedupeSuppressionRecord] = []
    for row in rows:
        metadata = row.get("proposal_metadata")
        parsed = parse_operational_action_metadata(metadata)
        if not parsed.is_valid or parsed.metadata is None:
            continue
        pack_id = _metadata_text(metadata, "operational_pack_id") or _metadata_text(metadata, "demo_pack_id")
        created_at = _change_created_at(row)
        payload = _proposal_payload(metadata)
        suppression = payload.get("dedupe_suppression")
        if not isinstance(pack_id, str) or created_at is None or not isinstance(suppression, Mapping):
            continue
        key_hash = suppression.get("key_hash")
        if isinstance(key_hash, str) and key_hash:
            records.append(
                DedupeSuppressionRecord(
                    pack_id=pack_id,
                    rule_id=parsed.metadata.finding.type,
                    key_hash=key_hash,
                    created_at=created_at,
                )
            )
    return records


def _dedupe_suppression_key_hash(rule: OperationalPackRuleConfig, signal: Mapping[str, object]) -> str:
    fields = rule.dedupe.key_fields if rule.dedupe else ["extra.subject_kind", "extra.subject_label"]
    parts = [
        f"{field}={_stable_key_value(_nested_signal_value(signal, field))}"
        for field in fields
    ]
    return sha256("\n".join(parts).encode("utf-8")).hexdigest()[:24]


def _has_recent_suppression(
    records: Iterable[DedupeSuppressionRecord],
    *,
    pack_id: str,
    rule_id: str,
    key_hash: str,
    cutoff: datetime,
) -> bool:
    return any(
        record.pack_id == pack_id
        and record.rule_id == rule_id
        and record.key_hash == key_hash
        and record.created_at >= cutoff
        for record in records
    )


def _stable_key_value(value: object) -> str:
    return json.dumps(value, sort_keys=True, default=str, separators=(",", ":"))


def _proposal_payload(metadata: object) -> Mapping[str, object]:
    if not isinstance(metadata, Mapping):
        return {}
    proposed_action = metadata.get("proposed_action")
    if not isinstance(proposed_action, Mapping):
        return {}
    payload = proposed_action.get("payload")
    if not isinstance(payload, Mapping):
        return {}
    return payload


def _change_created_at(row: Mapping[str, object]) -> datetime | None:
    created_at = row.get("created_at")
    if not isinstance(created_at, datetime):
        return None
    if created_at.tzinfo is None:
        return created_at.replace(tzinfo=UTC)
    return created_at.astimezone(UTC)


def _metadata_text(metadata: object, key: str) -> str | None:
    if not isinstance(metadata, Mapping):
        return None
    proposed_action = metadata.get("proposed_action")
    if not isinstance(proposed_action, Mapping):
        return None
    payload = proposed_action.get("payload")
    if not isinstance(payload, Mapping):
        return None
    value = payload.get(key)
    return value if isinstance(value, str) and value else None


def _required_int(value: object, label: str) -> int:
    if isinstance(value, bool):
        raise OperationalActionSchemaError(f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    raise OperationalActionSchemaError(f"{label} must be an integer")


async def seed_pack_sample_signals(*, project_id: str, pack: DemoPackConfig, db: ScopedDB) -> tuple[int, ...]:
    """Ensure sample signals from a pack exist using scoped DB access.

    Reusing exact fixture rows keeps repeated demo setup commands from creating
    duplicate pending actions for the same sample evidence.
    """
    signal_ids: list[int] = []
    for sample in pack.sample_signals:
        existing_rows = await db.query(
            "signal_queue",
            group_id=sample.group_id,
            raw_content=sample.raw_content,
        )
        if existing_rows:
            signal_ids.append(_required_int(existing_rows[0].get("id"), "signal id"))
            continue
        extra: dict[str, JsonValue] = {
            **sample.extra,
            "subject_label": sample.subject_label,
            "subject_kind": sample.subject_kind,
            "demo_pack_id": pack.id,
        }
        row = await db.insert(
            "signal_queue",
            group_id=sample.group_id,
            agent_id=f"scout:{project_id}:{sample.group_id}",
            sender_id=sample.sender_id,
            sender_name=sample.sender_name,
            raw_content=sample.raw_content,
            signal_type=sample.signal_type,
            severity=sample.severity,
            extra=extra,
            processed=False,
        )
        signal_ids.append(_required_int(row.get("id"), "signal id"))
    return tuple(signal_ids)
