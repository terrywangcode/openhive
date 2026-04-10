"""Policy helpers for extension enablement decisions."""

from __future__ import annotations

from hive.capabilities.registry import BUILTIN_CAPABILITY_REGISTRY
from hive.extensions.models import ExtensionManifest, ExtensionManifestModel, TrustTier
from hive.policy import PolicyDecision


def extension_enablement_decision(
    manifest: ExtensionManifest | ExtensionManifestModel,
) -> PolicyDecision:
    """Return a structured policy decision for enabling one extension."""
    extension = manifest.extension if hasattr(manifest, "extension") else manifest

    unknown_capabilities = [
        capability_id
        for capability_id in extension.capabilities_required
        if BUILTIN_CAPABILITY_REGISTRY.get(capability_id) is None
    ]
    if unknown_capabilities:
        return PolicyDecision.deny(
            reason=(
                "Extension enablement is blocked until all required capabilities are known: "
                f"{unknown_capabilities}"
            ),
            rule_id="extension.unknown_capability",
        )

    if extension.trust_tier in {TrustTier.PRIVATE_UNREVIEWED, TrustTier.EXPERIMENTAL}:
        return PolicyDecision.require_approval(
            reason=(
                f"Extension {extension.extension_id!r} requires approval because its trust tier is "
                f"{extension.trust_tier.value!r}."
            ),
            rule_id="extension.trust_tier_review",
        )

    restrictions: dict[str, object] = {}
    if extension.network_mode_hint != "none":
        restrictions["network_mode_hint"] = extension.network_mode_hint
    if extension.required_secret_classes:
        restrictions["required_secret_classes"] = list(extension.required_secret_classes)

    if restrictions:
        return PolicyDecision.allow_with_restrictions(
            reason=(
                f"Extension {extension.extension_id!r} is enableable with the declared runtime "
                "restrictions preserved."
            ),
            restrictions=restrictions,
            rule_id="extension.restricted_enablement",
        )

    return PolicyDecision.allow_decision(
        reason=f"Extension {extension.extension_id!r} is enableable under the current trust policy.",
        rule_id="extension.enablement_allowed",
    )
