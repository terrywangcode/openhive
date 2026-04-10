"""Tests for structured extension enablement policy decisions."""

from __future__ import annotations

from hive.extensions.models import PluginManifest
from hive.extensions.policy import extension_enablement_decision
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
