"""Named capability bundle registry for operator-facing assignments."""

from __future__ import annotations

from collections.abc import Iterable
from typing import cast

from pydantic import BaseModel, ConfigDict, Field, field_validator

from hive.capabilities.registry import BUILTIN_CAPABILITY_REGISTRY, CapabilityRegistry


def _unique_tuple(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        items = (value,)
    else:
        if not isinstance(value, Iterable):
            raise TypeError("Expected an iterable of strings.")
        items = tuple(str(item).strip() for item in cast(Iterable[object], value))

    filtered = tuple(item for item in items if item)
    if len(filtered) != len(set(filtered)):
        raise ValueError("duplicate entries are not allowed.")
    return filtered


class CapabilityBundleSpec(BaseModel):
    """Stable metadata for one named capability bundle."""

    model_config = ConfigDict(frozen=True)

    bundle_id: str = Field(
        min_length=3,
        max_length=120,
        pattern=r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$",
    )
    display_name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=500)
    capability_ids: tuple[str, ...] = Field(default_factory=tuple, min_length=1)
    suggested_extension_ids: tuple[str, ...] = Field(default_factory=tuple)

    @field_validator("capability_ids", "suggested_extension_ids", mode="before")
    @classmethod
    def _validate_unique_entries(cls, value: object) -> tuple[str, ...]:
        return _unique_tuple(value)


class CapabilityBundleRegistry:
    """In-memory registry for named capability bundles."""

    def __init__(
        self,
        specs: Iterable[CapabilityBundleSpec] | None = None,
        *,
        capability_registry: CapabilityRegistry = BUILTIN_CAPABILITY_REGISTRY,
    ) -> None:
        self._capability_registry = capability_registry
        self._specs: dict[str, CapabilityBundleSpec] = {}
        for spec in specs or ():
            self.register(spec)

    def register(self, spec: CapabilityBundleSpec) -> CapabilityBundleSpec:
        self._capability_registry.resolve_many(spec.capability_ids)
        existing = self._specs.get(spec.bundle_id)
        if existing is not None and existing != spec:
            raise ValueError(f"Capability bundle {spec.bundle_id!r} is already registered.")
        self._specs[spec.bundle_id] = spec
        return spec

    def get(self, bundle_id: str) -> CapabilityBundleSpec | None:
        return self._specs.get(bundle_id)

    def resolve(self, bundle_id: str) -> CapabilityBundleSpec:
        spec = self.get(bundle_id)
        if spec is None:
            raise KeyError(f"Unknown capability bundle: {bundle_id}")
        return spec

    def list(self) -> tuple[CapabilityBundleSpec, ...]:
        return tuple(sorted(self._specs.values(), key=lambda item: item.bundle_id))

    def ids(self) -> tuple[str, ...]:
        return tuple(spec.bundle_id for spec in self.list())


BUILTIN_CAPABILITY_BUNDLES: tuple[CapabilityBundleSpec, ...] = (
    CapabilityBundleSpec(
        bundle_id="bundle.web.browser",
        display_name="Governed Browser",
        description=(
            "Open governed browser sessions, inspect rendered pages, and perform bounded interactions "
            "through the first-class browser tool surface."
        ),
        capability_ids=(
            "web.browser.session.manage",
            "web.browser.page.read",
            "web.browser.page.interact",
        ),
        suggested_extension_ids=("plugin.governed.browser",),
    ),
    CapabilityBundleSpec(
        bundle_id="bundle.live.search",
        display_name="Live Search",
        description=(
            "Run governed source-backed live web searches through the first-class search tool surface."
        ),
        capability_ids=("web.search.live",),
        suggested_extension_ids=("plugin.live.search",),
    ),
    CapabilityBundleSpec(
        bundle_id="bundle.document_reader",
        display_name="Document Reader",
        description="Read and summarize local PDF, DOCX, and XLSX files through governed starter skills.",
        capability_ids=("workspace.file.read",),
        suggested_extension_ids=("bundle.document.assistant", "skill_pack.document.reader"),
    ),
    CapabilityBundleSpec(
        bundle_id="bundle.presentation_authoring",
        display_name="Presentation Authoring",
        description=(
            "Create reviewable presentation deliverables through Keeper-invoked governed sandbox tasks "
            "instead of direct in-process file writes."
        ),
        capability_ids=(
            "workspace.task.manage",
            "workspace.file.read",
            "workspace.file.write",
            "workspace.command.exec",
        ),
        suggested_extension_ids=(
            "bundle.presentation.authoring",
            "plugin.presentation.authoring",
            "blueprint.presentation.authoring",
        ),
    ),
    CapabilityBundleSpec(
        bundle_id="bundle.excel_analysis",
        display_name="Excel Analysis",
        description=(
            "Run governed spreadsheet analysis tasks that inspect tabular inputs and produce preview artifacts."
        ),
        capability_ids=(
            "core.data.query",
            "workspace.command.exec",
            "workspace.file.read",
            "workspace.file.write",
            "workspace.task.manage",
        ),
        suggested_extension_ids=("bundle.excel.analysis", "skill_pack.excel.analysis"),
    ),
    CapabilityBundleSpec(
        bundle_id="bundle.platform.operations",
        display_name="Platform Operations",
        description="Read platform health and take bounded remediation actions during operator sweeps.",
        capability_ids=(
            "communication.pm.notify",
            "platform.agent.restart",
            "platform.health.read",
            "platform.metrics.read",
        ),
        suggested_extension_ids=(),
    ),
    CapabilityBundleSpec(
        bundle_id="bundle.prompt.eval",
        display_name="Prompt Eval",
        description="Run governed prompt-eval workflows that read and patch workspace state under review.",
        capability_ids=(
            "core.data.query",
            "governance.change.review",
            "workspace.command.exec",
            "workspace.file.read",
            "workspace.file.write",
            "workspace.task.manage",
        ),
        suggested_extension_ids=("bundle.prompt.eval", "skill_pack.prompt.eval"),
    ),
)

BUILTIN_CAPABILITY_BUNDLE_REGISTRY = CapabilityBundleRegistry(BUILTIN_CAPABILITY_BUNDLES)
