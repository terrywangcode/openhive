"""Capability registry models and stable built-in capability IDs."""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class CapabilityKind(StrEnum):
    """High-level capability families used for governance and discovery."""

    DATA = "data"
    WEB = "web"
    COMMUNICATION = "communication"
    SIGNAL = "signal"
    PROJECT_MANAGEMENT = "project_management"
    WORKSPACE = "workspace"
    GOVERNANCE = "governance"
    PLATFORM = "platform"


class CapabilityScope(StrEnum):
    """Smallest scope a capability normally applies to."""

    AGENT = "agent"
    PROJECT = "project"
    WORKSPACE_TASK = "workspace_task"
    PLATFORM = "platform"


class CapabilitySpec(BaseModel):
    """Stable capability metadata intended for future policy and API exposure."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(
        min_length=3,
        max_length=80,
        pattern=r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$",
    )
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=500)
    kind: CapabilityKind
    scope: CapabilityScope
    stable: bool = True
    tags: tuple[str, ...] = Field(default_factory=tuple)


class CapabilityRegistry:
    """In-memory registry for named capability specs."""

    def __init__(self, specs: Iterable[CapabilitySpec] | None = None) -> None:
        self._specs: dict[str, CapabilitySpec] = {}
        for spec in specs or ():
            self.register(spec)

    def register(self, spec: CapabilitySpec) -> CapabilitySpec:
        existing = self._specs.get(spec.id)
        if existing is not None and existing != spec:
            raise ValueError(f"Capability {spec.id!r} is already registered with different metadata.")
        self._specs[spec.id] = spec
        return spec

    def register_many(self, specs: Iterable[CapabilitySpec]) -> tuple[CapabilitySpec, ...]:
        return tuple(self.register(spec) for spec in specs)

    def get(self, capability_id: str) -> CapabilitySpec | None:
        return self._specs.get(capability_id)

    def resolve(self, capability_id: str) -> CapabilitySpec:
        spec = self.get(capability_id)
        if spec is None:
            raise KeyError(f"Unknown capability: {capability_id}")
        return spec

    def resolve_many(self, capability_ids: Iterable[str]) -> tuple[CapabilitySpec, ...]:
        return tuple(self.resolve(capability_id) for capability_id in capability_ids)

    def list(self, *, kind: CapabilityKind | None = None) -> tuple[CapabilitySpec, ...]:
        specs = sorted(self._specs.values(), key=lambda item: item.id)
        if kind is None:
            return tuple(specs)
        return tuple(spec for spec in specs if spec.kind == kind)

    def ids(self) -> tuple[str, ...]:
        return tuple(spec.id for spec in self.list())


BUILTIN_CAPABILITIES: tuple[CapabilitySpec, ...] = (
    CapabilitySpec(
        id="web.browser.page.interact",
        title="Interact with governed browser pages",
        description="Perform bounded governed interactions against browser pages through typed browser tools.",
        kind=CapabilityKind.WEB,
        scope=CapabilityScope.AGENT,
        tags=("browser", "interact"),
    ),
    CapabilitySpec(
        id="web.browser.page.read",
        title="Read governed browser pages",
        description="Inspect browser-visible page state through structured snapshots and wait conditions.",
        kind=CapabilityKind.WEB,
        scope=CapabilityScope.AGENT,
        tags=("browser", "read_only"),
    ),
    CapabilitySpec(
        id="web.browser.session.manage",
        title="Manage governed browser sessions",
        description="Open and close bounded browser sessions for governed deterministic browser workflows.",
        kind=CapabilityKind.WEB,
        scope=CapabilityScope.AGENT,
        tags=("browser", "session"),
    ),
    CapabilitySpec(
        id="web.search.live",
        title="Run governed live web searches",
        description="Query a governed live-search provider and return normalized source-backed search results.",
        kind=CapabilityKind.WEB,
        scope=CapabilityScope.AGENT,
        tags=("search", "live"),
    ),
    CapabilitySpec(
        id="communication.message.send",
        title="Send channel messages",
        description="Deliver outbound messages to channel users or groups through structured adapters.",
        kind=CapabilityKind.COMMUNICATION,
        scope=CapabilityScope.AGENT,
        tags=("messaging", "channel"),
    ),
    CapabilitySpec(
        id="communication.pm.notify",
        title="Notify project PMs",
        description="Send structured project-manager notifications that preserve PM transparency.",
        kind=CapabilityKind.COMMUNICATION,
        scope=CapabilityScope.PROJECT,
        tags=("messaging", "pm"),
    ),
    CapabilitySpec(
        id="core.data.query",
        title="Query scoped data",
        description="Read project-scoped data sources through governed query tools.",
        kind=CapabilityKind.DATA,
        scope=CapabilityScope.PROJECT,
        tags=("query", "read_only"),
    ),
    CapabilitySpec(
        id="core.memory.recall",
        title="Recall scoped memory",
        description="Retrieve relevant scoped memory and persisted context for the active agent.",
        kind=CapabilityKind.DATA,
        scope=CapabilityScope.AGENT,
        tags=("memory", "context"),
    ),
    CapabilitySpec(
        id="signal.queue.write",
        title="Write project signals",
        description="Record governed project signals for downstream analysis and review flows.",
        kind=CapabilityKind.SIGNAL,
        scope=CapabilityScope.PROJECT,
        tags=("signal", "write"),
    ),
    CapabilitySpec(
        id="governance.change.propose",
        title="Propose governed changes",
        description="Analyze governed inputs and persist reviewable change proposals for later PM action.",
        kind=CapabilityKind.GOVERNANCE,
        scope=CapabilityScope.PROJECT,
        tags=("proposal", "review"),
    ),
    CapabilitySpec(
        id="governance.change.review",
        title="Review and approve changes",
        description="Approve or reject governed change proposals and dev-task patches.",
        kind=CapabilityKind.GOVERNANCE,
        scope=CapabilityScope.PROJECT,
        tags=("approval", "review"),
    ),
    CapabilitySpec(
        id="platform.agent.restart",
        title="Restart governed agents",
        description="Restart managed agents through platform-level control flows.",
        kind=CapabilityKind.PLATFORM,
        scope=CapabilityScope.PLATFORM,
        tags=("operations", "restart"),
    ),
    CapabilitySpec(
        id="platform.health.read",
        title="Read platform health",
        description="Inspect platform health state, anomalies, and readiness indicators.",
        kind=CapabilityKind.PLATFORM,
        scope=CapabilityScope.PLATFORM,
        tags=("health", "observability"),
    ),
    CapabilitySpec(
        id="platform.metrics.read",
        title="Read platform metrics",
        description="Read platform-level metrics and rollups for operator visibility.",
        kind=CapabilityKind.PLATFORM,
        scope=CapabilityScope.PLATFORM,
        tags=("metrics", "observability"),
    ),
    CapabilitySpec(
        id="project.config.manage",
        title="Manage project configuration",
        description="Apply governed project configuration updates through structured mutation paths.",
        kind=CapabilityKind.PROJECT_MANAGEMENT,
        scope=CapabilityScope.PROJECT,
        tags=("config", "write"),
    ),
    CapabilitySpec(
        id="project.pipeline.deploy",
        title="Deploy project pipelines",
        description="Deploy or update governed project data pipelines and pipeline workflows.",
        kind=CapabilityKind.PROJECT_MANAGEMENT,
        scope=CapabilityScope.PROJECT,
        tags=("pipeline", "deploy"),
    ),
    CapabilitySpec(
        id="project.scout.manage",
        title="Manage scouts",
        description="Create and configure scout agents for project group monitoring.",
        kind=CapabilityKind.PROJECT_MANAGEMENT,
        scope=CapabilityScope.PROJECT,
        tags=("agents", "scout"),
    ),
    CapabilitySpec(
        id="project.skill.manage",
        title="Manage installed skills",
        description="Install or update project skill assignments and related runtime behavior.",
        kind=CapabilityKind.PROJECT_MANAGEMENT,
        scope=CapabilityScope.PROJECT,
        tags=("skills", "extensions"),
    ),
    CapabilitySpec(
        id="workspace.command.exec",
        title="Execute governed workspace commands",
        description="Run argv-based commands within governed workspace tasks and sandbox profiles.",
        kind=CapabilityKind.WORKSPACE,
        scope=CapabilityScope.WORKSPACE_TASK,
        tags=("workspace", "command"),
    ),
    CapabilitySpec(
        id="workspace.file.read",
        title="Read governed workspace files",
        description="Inspect governed workspace files through bounded read, list, and search primitives.",
        kind=CapabilityKind.WORKSPACE,
        scope=CapabilityScope.WORKSPACE_TASK,
        tags=("workspace", "read_only"),
    ),
    CapabilitySpec(
        id="workspace.file.write",
        title="Write governed workspace files",
        description="Create or patch governed workspace files inside approved writable roots.",
        kind=CapabilityKind.WORKSPACE,
        scope=CapabilityScope.WORKSPACE_TASK,
        tags=("workspace", "write"),
    ),
    CapabilitySpec(
        id="workspace.task.manage",
        title="Manage governed workspace tasks",
        description="Create, inspect, and collect artifacts from governed workspace tasks.",
        kind=CapabilityKind.WORKSPACE,
        scope=CapabilityScope.WORKSPACE_TASK,
        tags=("workspace", "task"),
    ),
)

BUILTIN_CAPABILITY_REGISTRY = CapabilityRegistry(BUILTIN_CAPABILITIES)
