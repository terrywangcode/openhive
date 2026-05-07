"""Pack-scoped deterministic operational signal loop service."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from hive.agent.scope import AgentScope
from hive.config import ConfigError, load_project_config
from hive.db.scoped import ScopedDB
from hive.errors import NotFoundError
from hive.governance.operational_actions import OperationalActionRuleProcessor, load_operational_pack
from hive.governance.operational_packs import OperationalPackInstallationStore
from hive.governance.operational_policy import ApprovalPolicy, approval_policy_from_project_config
from hive.security.memory_sanitizer import MemorySanitizer

_SANITIZER = MemorySanitizer()


@dataclass(frozen=True)
class OperationalLoopPackRunResult:
    """Result for one signal/pack loop attempt."""

    signal_id: int
    pack_id: str
    status: str
    ledger_id: int | None = None
    change_id: int | None = None
    proposal_id: int | None = None
    error_detail: str | None = None


@dataclass(frozen=True)
class OperationalLoopProcessingResult:
    """Aggregate result for deterministic operational loop processing."""

    processed_signal_ids: tuple[int, ...]
    source_only_signal_ids: tuple[int, ...]
    pack_runs: tuple[OperationalLoopPackRunResult, ...]


class OperationalActionLoopService:
    """Convert scoped source signals into pack-scoped governed proposals.

    The service is deliberately LLM-free and keeps pack eligibility separate
    from the legacy global ``signal_queue.processed`` flag.
    """

    def __init__(
        self,
        *,
        project_id: str,
        db: ScopedDB | None = None,
        session_factory=None,
        enabled_pack_ids: Iterable[str] | None = None,
        packs_root: Path | None = None,
        approval_policy: ApprovalPolicy | None = None,
    ) -> None:
        self.project_id = project_id
        self.db = db or ScopedDB(
            AgentScope(project_id=project_id, agent_id=f"operational-loop:{project_id}"),
            session_factory,
        )
        self.enabled_pack_ids = set(enabled_pack_ids) if enabled_pack_ids is not None else None
        self.packs_root = packs_root
        self.approval_policy = approval_policy

    async def process_signal(self, signal_id: int) -> OperationalLoopProcessingResult:
        signal = await self.db.get_by_id("signal_queue", signal_id)
        if signal is None:
            raise NotFoundError(f"Signal {signal_id!r} not found for project {self.project_id!r}.")
        return await self._process_signals([signal])

    async def process_source_event(self, source_event_id: int) -> OperationalLoopProcessingResult:
        source_event = await self.db.get_by_id("normalized_source_events", source_event_id)
        if source_event is None:
            raise NotFoundError(f"Source event {source_event_id!r} not found for project {self.project_id!r}.")
        signal_id = _optional_int(source_event.get("signal_id"))
        if signal_id is None:
            return OperationalLoopProcessingResult(
                processed_signal_ids=(),
                source_only_signal_ids=(),
                pack_runs=(),
            )
        return await self.process_signal(signal_id)

    async def process_pending(self, *, limit: int = 100) -> OperationalLoopProcessingResult:
        signals = await self.db.query("signal_queue")
        bounded = sorted(signals, key=lambda row: _optional_int(row.get("id")) or 0)[:limit]
        return await self._process_signals(bounded)

    async def _process_signals(
        self,
        signals: list[Mapping[str, object]],
    ) -> OperationalLoopProcessingResult:
        enabled_pack_ids = await self._enabled_pack_ids()
        processed_signal_ids: set[int] = set()
        source_only_signal_ids: set[int] = set()
        pack_runs: list[OperationalLoopPackRunResult] = []

        for signal in signals:
            signal_id = _required_int(signal.get("id"), "signal id")
            source_event = await self._source_event_for_signal(signal_id)
            source_binding_id = _source_binding_id(signal, source_event)
            if source_binding_id is None:
                source_only_signal_ids.add(signal_id)
                continue
            source_binding = await self.db.get_by_id("source_bindings", source_binding_id)
            if source_binding is None or source_binding.get("enabled") is False:
                source_only_signal_ids.add(signal_id)
                continue
            binding_pack_ids = _string_set(source_binding.get("pack_ids"))
            eligible_pack_ids = sorted(binding_pack_ids & enabled_pack_ids)
            if not eligible_pack_ids:
                source_only_signal_ids.add(signal_id)
                continue

            for pack_id in eligible_pack_ids:
                run = await self._process_signal_for_pack(
                    signal=signal,
                    source_event=source_event,
                    source_binding_id=source_binding_id,
                    pack_id=pack_id,
                )
                pack_runs.append(run)
                processed_signal_ids.add(signal_id)

            await self._mark_signal_processed(signal_id)

        return OperationalLoopProcessingResult(
            processed_signal_ids=tuple(sorted(processed_signal_ids)),
            source_only_signal_ids=tuple(sorted(source_only_signal_ids)),
            pack_runs=tuple(pack_runs),
        )

    async def _process_signal_for_pack(
        self,
        *,
        signal: Mapping[str, object],
        source_event: Mapping[str, object] | None,
        source_binding_id: str,
        pack_id: str,
    ) -> OperationalLoopPackRunResult:
        signal_id = _required_int(signal.get("id"), "signal id")
        source_event_id = _optional_int(source_event.get("id")) if source_event is not None else None
        ledger_key = _ledger_key(signal_id=signal_id, pack_id=pack_id)
        existing = await self.db.query("operational_signal_pack_runs", ledger_key=ledger_key)
        if existing:
            row = existing[0]
            return OperationalLoopPackRunResult(
                signal_id=signal_id,
                pack_id=pack_id,
                status=str(row.get("status") or "duplicate"),
                ledger_id=_optional_int(row.get("id")),
                change_id=_optional_int(row.get("change_id")),
                proposal_id=_optional_int(row.get("proposal_id")),
                error_detail=_optional_str(row.get("error_detail")),
            )

        try:
            pack = load_operational_pack(pack_id, packs_root=self.packs_root)
            result = await OperationalActionRuleProcessor(
                project_id=self.project_id,
                db=self.db,
                approval_policy=self._approval_policy_for_pack(pack),
            ).process_operational_pack(
                pack,
                signal_ids=[signal_id],
                mark_signals_processed=False,
            )
            change_id = result.generated_change_ids[0] if result.generated_change_ids else None
            proposal_id = await self._proposal_id_for_change(change_id) if change_id is not None else None
            status = _pack_run_status(
                signal_id=signal_id,
                generated_change_ids=result.generated_change_ids,
                duplicate_signal_ids=result.skipped_duplicate_signal_ids,
            )
            ledger = await self._create_ledger_row(
                signal_id=signal_id,
                source_event_id=source_event_id,
                source_binding_id=source_binding_id,
                pack_id=pack_id,
                status=status,
                ledger_key=ledger_key,
                proposal_id=proposal_id,
                change_id=change_id,
                extra={"processed_signal_ids": list(result.processed_signal_ids)},
            )
            return OperationalLoopPackRunResult(
                signal_id=signal_id,
                pack_id=pack_id,
                status=status,
                ledger_id=_optional_int(ledger.get("id")),
                change_id=change_id,
                proposal_id=proposal_id,
            )
        except Exception as exc:
            error_detail = _sanitize_error_detail(str(exc))
            ledger = await self._create_ledger_row(
                signal_id=signal_id,
                source_event_id=source_event_id,
                source_binding_id=source_binding_id,
                pack_id=pack_id,
                status="failed",
                ledger_key=ledger_key,
                error_detail=error_detail,
                extra={"error_type": exc.__class__.__name__},
            )
            return OperationalLoopPackRunResult(
                signal_id=signal_id,
                pack_id=pack_id,
                status="failed",
                ledger_id=_optional_int(ledger.get("id")),
                error_detail=error_detail,
            )

    async def _enabled_pack_ids(self) -> set[str]:
        if self.enabled_pack_ids is not None:
            return set(self.enabled_pack_ids)
        installed_rows = await OperationalPackInstallationStore(self.db).list_installations()
        if installed_rows:
            return {
                str(row.get("pack_id")).strip()
                for row in installed_rows
                if row.get("enabled") is True
                and isinstance(row.get("pack_id"), str)
                and str(row.get("pack_id")).strip()
            }
        try:
            config = load_project_config(self.project_id)
        except (ConfigError, NotFoundError, OSError):
            return set()
        operational_actions = config.get("operational_actions")
        if not isinstance(operational_actions, Mapping):
            return set()
        packs = operational_actions.get("packs")
        if isinstance(packs, Mapping):
            return {
                pack_id
                for pack_id, entry in packs.items()
                if isinstance(pack_id, str) and isinstance(entry, Mapping) and entry.get("enabled") is True
            }
        if isinstance(packs, list):
            return {item for item in packs if isinstance(item, str)}
        return set()

    def _approval_policy_for_pack(self, pack) -> ApprovalPolicy:
        if self.approval_policy is not None:
            return self.approval_policy
        try:
            project_policy = approval_policy_from_project_config(load_project_config(self.project_id))
        except (ConfigError, NotFoundError, OSError):
            project_policy = None
        if project_policy is not None:
            return project_policy
        return ApprovalPolicy(
            approval_required=True,
            required_role=pack.approval_defaults.required_role or "pm",
            external_write_requires_approval=pack.approval_defaults.external_write_requires_approval,
        )

    async def _source_event_for_signal(self, signal_id: int) -> Mapping[str, object] | None:
        rows = await self.db.query("normalized_source_events", signal_id=signal_id)
        return rows[0] if rows else None

    async def _proposal_id_for_change(self, change_id: int | None) -> int | None:
        if change_id is None:
            return None
        rows = await self.db.query("operational_action_proposals", change_id=change_id)
        if not rows:
            return None
        return _optional_int(rows[0].get("id"))

    async def _create_ledger_row(
        self,
        *,
        signal_id: int,
        source_event_id: int | None,
        source_binding_id: str,
        pack_id: str,
        status: str,
        ledger_key: str,
        proposal_id: int | None = None,
        change_id: int | None = None,
        error_detail: str | None = None,
        extra: Mapping[str, object] | None = None,
    ) -> dict[str, object]:
        return await self.db.insert(
            "operational_signal_pack_runs",
            signal_id=signal_id,
            source_event_id=source_event_id,
            source_binding_id=source_binding_id,
            pack_id=pack_id,
            rule_id=None,
            status=status,
            ledger_key=ledger_key,
            dedupe_key=ledger_key,
            proposal_id=proposal_id,
            change_id=change_id,
            error_detail=error_detail,
            extra=dict(extra or {}),
        )

    async def _mark_signal_processed(self, signal_id: int) -> None:
        await self.db.update_one(
            "signal_queue",
            signal_id,
            processed=True,
            processed_at=datetime.now(UTC).replace(tzinfo=None),
        )


def _source_binding_id(
    signal: Mapping[str, object],
    source_event: Mapping[str, object] | None,
) -> str | None:
    if source_event is not None:
        source_event_binding_id = _optional_str(source_event.get("source_binding_id"))
        if source_event_binding_id is not None:
            return source_event_binding_id
    extra = signal.get("extra")
    if isinstance(extra, Mapping):
        return _optional_str(extra.get("source_binding_id"))
    return None


def _pack_run_status(
    *,
    signal_id: int,
    generated_change_ids: tuple[int, ...],
    duplicate_signal_ids: tuple[int, ...],
) -> str:
    if generated_change_ids:
        return "matched"
    if signal_id in set(duplicate_signal_ids):
        return "duplicate"
    return "no_match"


def _ledger_key(*, signal_id: int, pack_id: str) -> str:
    return f"signal:{signal_id}:pack:{pack_id}"


def _string_set(value: object) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {item.strip() for item in value if isinstance(item, str) and item.strip()}


def _sanitize_error_detail(value: str) -> str:
    return _SANITIZER.sanitize(value)[:1000]


def _required_int(value: object, label: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    raise ValueError(f"{label} must be an integer")


def _optional_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _optional_str(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None
