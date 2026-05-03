"""Generic operational-action proposal metadata and demo pack processing.

The models in this module describe the scenario-agnostic loop:
Signal -> Finding -> Evidence Packet -> Proposed Action -> Approval -> Audit.
Business-specific labels, keywords, and sample data belong in pack YAML files,
not in this runtime module.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

import yaml
from packages.shared.api_types import JsonMap, JsonValue
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from hive.agent.scope import AgentScope
from hive.db.scoped import ScopedDB
from hive.governance.operational_policy import ApprovalPolicy

OPERATIONAL_ACTION_SCHEMA = "operational_action.v1"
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


def load_demo_pack(pack_id: str, packs_root: Path | None = None) -> DemoPackConfig:
    """Load one local YAML demo pack by id."""
    root = packs_root or _DEFAULT_PACKS_ROOT
    path = root / f"{pack_id}.yaml"
    if not path.exists():
        available = ", ".join(sorted(item.stem for item in root.glob("*.yaml"))) if root.exists() else ""
        raise DemoPackError(f"Demo pack {pack_id!r} not found. Available: {available or '(none)'}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return DemoPackDocument.model_validate(raw).demo_pack
    except (OSError, ValidationError, yaml.YAMLError) as exc:
        raise DemoPackError(f"Failed to load demo pack {pack_id!r}: {exc}") from exc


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

    async def _existing_dedupe_keys(self) -> set[str]:
        rows = await self.db.query("agent_changes", change_type="business_action")
        keys: set[str] = set()
        for row in rows:
            metadata = row.get("proposal_metadata")
            parsed = parse_operational_action_metadata(metadata)
            if not parsed.is_valid or parsed.metadata is None:
                continue
            pack_id = _metadata_text(metadata, "demo_pack_id")
            rule_id = parsed.metadata.finding.type
            signal_ids = parsed.metadata.evidence_packet.source_signal_ids
            if pack_id:
                keys.add(_dedupe_key(pack_id, rule_id, signal_ids))
        return keys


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


def _rule_matches(rule: ExceptionRuleConfig, text: str) -> bool:
    normalized = text.casefold()
    for keyword in rule.match.keywords:
        if keyword.casefold() in normalized:
            return True
    if rule.match.regex and re.search(rule.match.regex, text, flags=re.IGNORECASE):
        return True
    return False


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
