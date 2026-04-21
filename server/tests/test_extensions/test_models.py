"""Tests for extension manifest models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from hive.extensions.models import (
    BlueprintManifest,
    BundleManifest,
    ExtensionType,
    PluginManifest,
    SkillPackManifest,
    parse_extension_manifest,
)


def _extension_payload(*, extension_type: str, extension_id: str) -> dict[str, object]:
    return {
        "extension": {
            "extension_id": extension_id,
            "extension_type": extension_type,
            "version": "1.2.3",
            "publisher": "openhive",
            "display_name": "Example extension",
            "description": "Example manifest used in tests.",
            "runtime": "builtin",
            "abi_version": 1,
            "trust_tier": "first_party",
            "capabilities_provided": [],
            "capabilities_required": ["core.data.query"],
            "recipe_ids": [],
            "supported_channel_providers": ["feishu"],
            "default_enabled": False,
            "required_secret_classes": [],
            "network_mode_hint": "none",
            "dependencies": [],
        }
    }


def test_plugin_manifest_example_validates() -> None:
    manifest = PluginManifest.model_validate(
        _extension_payload(
            extension_type="plugin",
            extension_id="plugin.feishu.delivery",
        )
    )

    assert manifest.extension.extension_type == ExtensionType.PLUGIN
    assert manifest.extension.supported_channel_providers == ("feishu",)


def test_skill_pack_manifest_example_validates() -> None:
    manifest = SkillPackManifest.model_validate(
        {
            **_extension_payload(
                extension_type="skill_pack",
                extension_id="skill_pack.workflow.review",
            ),
            "skill_names": ["workflow-review", "alert-writer"],
            "recommended_capability_bundles": ["bundle.prompt.eval"],
            "evolution_allowed": True,
        }
    )

    assert manifest.skill_names == ("workflow-review", "alert-writer")
    assert manifest.evolution_allowed is True


def test_bundle_manifest_example_validates() -> None:
    manifest = BundleManifest.model_validate(
        {
            **_extension_payload(
                extension_type="bundle",
                extension_id="bundle.workflow.review",
            ),
            "included_extensions": [
                "plugin.feishu.delivery",
                "skill_pack.workflow.review",
            ],
            "default_capability_bundle_ids": ["bundle.prompt.eval"],
            "default_recipe_ids": ["recipe.prompt_eval"],
            "dashboard_presets": ["preset.prompt-eval"],
        }
    )

    assert manifest.included_extensions == (
        "plugin.feishu.delivery",
        "skill_pack.workflow.review",
    )


def test_blueprint_manifest_example_validates() -> None:
    manifest = BlueprintManifest.model_validate(
        {
            **_extension_payload(
                extension_type="blueprint",
                extension_id="blueprint.prompt.eval",
            ),
            "archetype": "analyst",
            "interaction_modes": ["workflow", "scheduled"],
            "trust_model": "schedule_bound",
            "default_bundle_ids": ["bundle.prompt.eval"],
            "default_extension_ids": ["skill_pack.prompt.eval"],
            "default_channel_provider_ids": ["feishu"],
        }
    )

    assert manifest.archetype == "analyst"
    assert manifest.trust_model == "schedule_bound"


def test_parse_extension_manifest_dispatches_by_extension_type() -> None:
    manifest = parse_extension_manifest(
        {
            **_extension_payload(
                extension_type="skill_pack",
                extension_id="skill_pack.workflow.review",
            ),
            "skill_names": ["workflow-review"],
        }
    )

    assert isinstance(manifest, SkillPackManifest)


def test_specialized_manifest_rejects_mismatched_extension_type() -> None:
    with pytest.raises(ValidationError, match="extension_type"):
        BundleManifest.model_validate(
            {
                **_extension_payload(
                    extension_type="plugin",
                    extension_id="plugin.bad.bundle",
                ),
                "included_extensions": ["plugin.other"],
            }
        )


def test_extension_manifest_rejects_duplicate_list_entries() -> None:
    with pytest.raises(ValidationError, match="duplicate"):
        SkillPackManifest.model_validate(
            {
                **_extension_payload(
                    extension_type="skill_pack",
                    extension_id="skill_pack.duplicate",
                ),
                "skill_names": ["analytics-summary", "analytics-summary"],
            }
        )
