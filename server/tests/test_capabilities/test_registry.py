"""Tests for the capability registry and built-in capability models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from hive.capabilities import (
    BUILTIN_CAPABILITY_REGISTRY,
    CapabilityKind,
    CapabilityRegistry,
    CapabilityScope,
    CapabilitySpec,
)


def test_capability_spec_requires_stable_identifier_format() -> None:
    with pytest.raises(ValidationError):
        CapabilitySpec(
            id="Bad Capability",
            title="Bad capability",
            description="Should fail validation because IDs must be stable.",
            kind=CapabilityKind.DATA,
            scope=CapabilityScope.AGENT,
        )


def test_registry_registers_and_resolves_named_capabilities() -> None:
    registry = CapabilityRegistry()
    spec = CapabilitySpec(
        id="custom.reports.export",
        title="Export reports",
        description="Export governed reports.",
        kind=CapabilityKind.DATA,
        scope=CapabilityScope.PROJECT,
        tags=("reports",),
    )

    registry.register(spec)

    assert registry.resolve("custom.reports.export") == spec
    assert registry.resolve_many(["custom.reports.export"]) == (spec,)
    assert registry.ids() == ("custom.reports.export",)


def test_registry_rejects_conflicting_duplicate_ids() -> None:
    registry = CapabilityRegistry()
    first = CapabilitySpec(
        id="project.skill.manage",
        title="Manage skills",
        description="Original description.",
        kind=CapabilityKind.PROJECT_MANAGEMENT,
        scope=CapabilityScope.PROJECT,
    )
    second = CapabilitySpec(
        id="project.skill.manage",
        title="Manage skills",
        description="Changed description.",
        kind=CapabilityKind.PROJECT_MANAGEMENT,
        scope=CapabilityScope.PROJECT,
    )

    registry.register(first)

    with pytest.raises(ValueError, match="already registered"):
        registry.register(second)


def test_builtin_registry_contains_expected_core_capabilities() -> None:
    ids = BUILTIN_CAPABILITY_REGISTRY.ids()

    assert "web.browser.session.manage" in ids
    assert "web.browser.page.read" in ids
    assert "web.browser.page.interact" in ids
    assert "web.search.live" in ids
    assert "core.data.query" in ids
    assert "communication.pm.notify" in ids
    assert "workspace.task.manage" in ids
    assert "workspace.file.read" in ids
    assert "workspace.file.write" in ids
    assert "workspace.command.exec" in ids


def test_builtin_registry_can_filter_by_kind() -> None:
    workspace_specs = BUILTIN_CAPABILITY_REGISTRY.list(kind=CapabilityKind.WORKSPACE)

    assert {spec.id for spec in workspace_specs} == {
        "workspace.command.exec",
        "workspace.file.read",
        "workspace.file.write",
        "workspace.task.manage",
    }


def test_builtin_registry_can_filter_browser_capabilities() -> None:
    web_specs = BUILTIN_CAPABILITY_REGISTRY.list(kind=CapabilityKind.WEB)

    assert {spec.id for spec in web_specs} == {
        "web.browser.page.interact",
        "web.browser.page.read",
        "web.browser.session.manage",
        "web.search.live",
    }
