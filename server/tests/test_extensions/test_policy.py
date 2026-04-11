"""Tests for structured extension enablement policy decisions."""

from __future__ import annotations

from datetime import datetime

from hive.capabilities.bundles import BUILTIN_CAPABILITY_BUNDLE_REGISTRY
from hive.extensions.catalog import InstalledExtensionRecord, InstallState, MarketplaceSourceType
from hive.extensions.models import PluginManifest
from hive.extensions.policy import (
    capability_bundle_assignment_decision,
    extension_assignment_decision,
    extension_enablement_decision,
    extension_installation_decision,
)
from hive.policy import PolicyEffect


def _plugin_payload() -> dict[str, object]:
    return {
        "extension": {
            "extension_id": "plugin.example.delivery",
            "extension_type": "plugin",
            "version": "1.0.0",
            "publisher": "openhive",
            "display_name": "Example plugin",
            "description": "Example extension manifest.",
            "runtime": "builtin",
            "abi_version": 1,
            "trust_tier": "verified_public",
            "capabilities_provided": ["communication.message.send"],
            "capabilities_required": [],
            "recipe_ids": [],
            "supported_channel_providers": [],
            "default_enabled": False,
            "required_secret_classes": [],
            "network_mode_hint": "none",
            "dependencies": [],
        }
    }


def test_extension_enablement_allows_known_verified_extension() -> None:
    manifest = PluginManifest.model_validate(_plugin_payload())

    decision = extension_enablement_decision(manifest)

    assert decision.effect == PolicyEffect.ALLOW
    assert decision.allow is True


def test_extension_enablement_requires_restrictions_when_network_or_secrets_declared() -> None:
    payload = _plugin_payload()
    payload["extension"]["network_mode_hint"] = "allowlisted"
    payload["extension"]["required_secret_classes"] = ["feishu.bot_token"]
    manifest = PluginManifest.model_validate(payload)

    decision = extension_enablement_decision(manifest)

    assert decision.effect == PolicyEffect.ALLOW_WITH_RESTRICTIONS
    assert decision.restrictions["network_mode_hint"] == "allowlisted"
    assert decision.restrictions["required_secret_classes"] == ["feishu.bot_token"]


def test_extension_enablement_requires_approval_for_unreviewed_or_experimental() -> None:
    payload = _plugin_payload()
    payload["extension"]["trust_tier"] = "private_unreviewed"
    manifest = PluginManifest.model_validate(payload)

    decision = extension_enablement_decision(manifest)

    assert decision.effect == PolicyEffect.REQUIRE_APPROVAL
    assert decision.requires_approval is True


def test_extension_enablement_denies_unknown_required_capability() -> None:
    payload = _plugin_payload()
    payload["extension"]["capabilities_required"] = ["workspace.unknown.capability"]
    manifest = PluginManifest.model_validate(payload)

    decision = extension_enablement_decision(manifest)

    assert decision.effect == PolicyEffect.DENY
    assert "unknown" in decision.reason.lower()


def test_extension_installation_denies_remote_plugin_runtime() -> None:
    payload = _plugin_payload()
    payload["extension"]["runtime"] = "remote_plugin"
    manifest = PluginManifest.model_validate(payload)

    decision = extension_installation_decision(
        manifest,
        source_type=MarketplaceSourceType.BUILT_IN,
    )

    assert decision.effect == PolicyEffect.DENY
    assert decision.rule_id == "extension.install.runtime_unsupported"


def test_extension_assignment_denies_disabled_extension() -> None:
    manifest = PluginManifest.model_validate(_plugin_payload())
    record = InstalledExtensionRecord(
        extension_id="plugin.example.delivery",
        version="1.0.0",
        installed_from_source_id="builtin",
        installed_from_source_type=MarketplaceSourceType.BUILT_IN,
        install_state=InstallState.INSTALLED,
        enabled=False,
        installed_at=datetime(2026, 4, 11, 12, 0, 0),
        installed_by="ou_admin",
        local_runtime_ref=None,
        error=None,
    )

    decision = extension_assignment_decision(
        manifest,
        record=record,
        requested_version="1.0.0",
        assignment_type="project",
    )

    assert decision.effect == PolicyEffect.DENY
    assert decision.rule_id == "extension.assignment.not_enabled"


def test_capability_bundle_assignment_denies_when_suggested_extension_missing() -> None:
    bundle = BUILTIN_CAPABILITY_BUNDLE_REGISTRY.resolve("bundle.trend_monitor")

    decision = capability_bundle_assignment_decision(
        bundle,
        enabled_extension_ids=set(),
    )

    assert decision.effect == PolicyEffect.DENY
    assert decision.rule_id == "capability_bundle.assignment.missing_enabled_extension"


def test_capability_bundle_assignment_allows_excel_analysis_when_bundle_extension_is_enabled() -> None:
    bundle = BUILTIN_CAPABILITY_BUNDLE_REGISTRY.resolve("bundle.excel_analysis")

    decision = capability_bundle_assignment_decision(
        bundle,
        enabled_extension_ids={"bundle.excel.analysis"},
    )

    assert decision.effect == PolicyEffect.ALLOW
    assert decision.allow is True


def test_capability_bundle_assignment_allows_prompt_eval_when_skill_pack_is_enabled() -> None:
    bundle = BUILTIN_CAPABILITY_BUNDLE_REGISTRY.resolve("bundle.prompt.eval")

    decision = capability_bundle_assignment_decision(
        bundle,
        enabled_extension_ids={"skill_pack.prompt.eval"},
    )

    assert decision.effect == PolicyEffect.ALLOW
    assert decision.allow is True
