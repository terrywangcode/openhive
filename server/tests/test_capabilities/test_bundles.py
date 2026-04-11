"""Tests for named capability bundle registry models."""

from __future__ import annotations

import pytest

from hive.capabilities import (
    BUILTIN_CAPABILITY_BUNDLE_REGISTRY,
    CapabilityBundleRegistry,
    CapabilityBundleSpec,
)


def test_capability_bundle_spec_rejects_duplicate_capability_ids() -> None:
    with pytest.raises(ValueError, match="duplicate"):
        CapabilityBundleSpec(
            bundle_id="bundle.invalid",
            display_name="Invalid Bundle",
            description="Contains duplicate capability references.",
            capability_ids=("core.data.query", "core.data.query"),
        )


def test_bundle_registry_rejects_unknown_capability_ids() -> None:
    registry = CapabilityBundleRegistry()
    spec = CapabilityBundleSpec(
        bundle_id="bundle.unknown",
        display_name="Unknown Capability Bundle",
        description="Should fail because one capability does not exist.",
        capability_ids=("core.data.query", "capability.unknown"),
    )

    with pytest.raises(KeyError, match="Unknown capability"):
        registry.register(spec)


def test_builtin_bundle_registry_contains_expected_named_bundles() -> None:
    ids = BUILTIN_CAPABILITY_BUNDLE_REGISTRY.ids()

    assert "bundle.excel_analysis" in ids
    assert "bundle.trend_monitor" in ids
    assert "bundle.prompt.eval" in ids
    assert "bundle.platform.operations" in ids

    excel_analysis = BUILTIN_CAPABILITY_BUNDLE_REGISTRY.resolve("bundle.excel_analysis")
    assert "workspace.task.manage" in excel_analysis.capability_ids
    assert "bundle.excel.analysis" in excel_analysis.suggested_extension_ids

    trend_monitor = BUILTIN_CAPABILITY_BUNDLE_REGISTRY.resolve("bundle.trend_monitor")
    assert "project.scout.manage" in trend_monitor.capability_ids
