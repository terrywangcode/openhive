"""Policy helpers for local marketplace install, enablement, and assignment."""

from __future__ import annotations

from hive.capabilities.bundles import CapabilityBundleSpec
from hive.capabilities.registry import BUILTIN_CAPABILITY_REGISTRY
from hive.extensions.catalog import InstalledExtensionRecord, InstallState, MarketplaceSourceType
from hive.extensions.models import (
    ExtensionManifest,
    ExtensionManifestModel,
    ExtensionRuntime,
    TrustTier,
)
from hive.policy import PolicyDecision


def extension_installation_decision(
    manifest: ExtensionManifest | ExtensionManifestModel,
    *,
    source_type: MarketplaceSourceType,
) -> PolicyDecision:
    """Return a structured policy decision for installing one extension."""
    extension = manifest.extension if hasattr(manifest, "extension") else manifest

    unknown_capabilities = [
        capability_id
        for capability_id in extension.capabilities_required
        if BUILTIN_CAPABILITY_REGISTRY.get(capability_id) is None
    ]
    if unknown_capabilities:
        return PolicyDecision.deny(
            reason=(
                "Extension installation is blocked until all required capabilities are known: "
                f"{unknown_capabilities}"
            ),
            rule_id="extension.install.unknown_capability",
        )

    if extension.runtime == ExtensionRuntime.REMOTE_PLUGIN:
        return PolicyDecision.deny(
            reason=(
                f"Extension {extension.extension_id!r} cannot be installed from the local marketplace "
                "because remote_plugin runtime packages need a reviewed publish or sync path first."
            ),
            rule_id="extension.install.runtime_unsupported",
        )

    if (
        source_type == MarketplaceSourceType.LOCAL_UPLOAD
        and extension.trust_tier in {TrustTier.PRIVATE_UNREVIEWED, TrustTier.EXPERIMENTAL}
    ):
        return PolicyDecision.require_approval(
            reason=(
                f"Extension {extension.extension_id!r} from a local upload requires review before install "
                f"because its trust tier is {extension.trust_tier.value!r}."
            ),
            rule_id="extension.install.upload_review",
        )

    return PolicyDecision.allow_decision(
        reason=f"Extension {extension.extension_id!r} is installable under the current local policy.",
        rule_id="extension.install.allowed",
    )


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


def extension_assignment_decision(
    manifest: ExtensionManifest | ExtensionManifestModel,
    *,
    record: InstalledExtensionRecord,
    requested_version: str,
    assignment_type: str,
) -> PolicyDecision:
    """Return a structured policy decision for one extension assignment action."""
    extension = manifest.extension if hasattr(manifest, "extension") else manifest

    if record.install_state != InstallState.INSTALLED:
        return PolicyDecision.deny(
            reason=(
                f"Extension {extension.extension_id!r} must be installed before "
                f"{assignment_type} assignment."
            ),
            rule_id="extension.assignment.install_state",
        )
    if record.version != requested_version:
        return PolicyDecision.deny(
            reason=(
                f"Extension {extension.extension_id!r} must be assigned at the installed version "
                f"{record.version!r}, not {requested_version!r}."
            ),
            rule_id="extension.assignment.version_mismatch",
        )
    if not record.enabled:
        return PolicyDecision.deny(
            reason=(
                f"Extension {extension.extension_id!r} must be enabled before "
                f"{assignment_type} assignment."
            ),
            rule_id="extension.assignment.not_enabled",
        )
    return PolicyDecision.allow_decision(
        reason=(
            f"Extension {extension.extension_id!r} is assignable to the requested "
            f"{assignment_type} target."
        ),
        rule_id="extension.assignment.allowed",
    )


def capability_bundle_assignment_decision(
    bundle: CapabilityBundleSpec,
    *,
    enabled_extension_ids: set[str],
) -> PolicyDecision:
    """Return a structured policy decision for one capability bundle assignment action."""
    if bundle.suggested_extension_ids and not any(
        extension_id in enabled_extension_ids for extension_id in bundle.suggested_extension_ids
    ):
        return PolicyDecision.deny(
            reason=(
                f"Capability bundle {bundle.bundle_id!r} needs at least one enabled suggested extension "
                f"before assignment: {list(bundle.suggested_extension_ids)}"
            ),
            rule_id="capability_bundle.assignment.missing_enabled_extension",
        )
    return PolicyDecision.allow_decision(
        reason=f"Capability bundle {bundle.bundle_id!r} is assignable under the current local policy.",
        rule_id="capability_bundle.assignment.allowed",
    )
