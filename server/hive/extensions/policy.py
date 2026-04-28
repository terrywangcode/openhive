"""Policy helpers for local marketplace install, enablement, and assignment."""

from __future__ import annotations

from dataclasses import dataclass

from hive.capabilities.bundles import CapabilityBundleSpec
from hive.capabilities.registry import BUILTIN_CAPABILITY_REGISTRY
from hive.extensions.catalog import InstalledExtensionRecord, InstallState, MarketplaceSourceType
from hive.extensions.models import (
    ExtensionManifest,
    ExtensionManifestModel,
    ExtensionRuntime,
    TrustTier,
    unwrap_extension_manifest,
)
from hive.policy import PolicyDecision


@dataclass(frozen=True)
class PlatformExtensionEntitlementRights:
    """PM-facing rights for one platform-entitled extension."""

    can_assign: bool = True
    can_edit_local_copy: bool = True
    can_pin_version: bool = True
    can_upgrade_version: bool = True
    can_override_source: bool = False
    can_promote_shared: bool = False


ProjectExtensionAuthorizationRights = PlatformExtensionEntitlementRights

DEFAULT_PLATFORM_EXTENSION_ENTITLEMENT_RIGHTS = PlatformExtensionEntitlementRights()
DEFAULT_PROJECT_EXTENSION_AUTHORIZATION_RIGHTS = DEFAULT_PLATFORM_EXTENSION_ENTITLEMENT_RIGHTS


def normalize_platform_extension_entitlement_rights(
    raw: object | None = None,
) -> PlatformExtensionEntitlementRights:
    """Return explicit PM entitlement rights, falling back to conservative defaults."""
    rights = DEFAULT_PLATFORM_EXTENSION_ENTITLEMENT_RIGHTS
    if not isinstance(raw, dict):
        return rights

    def _resolve_flag(field_name: str, default: bool) -> bool:
        value = raw.get(field_name)
        return value if isinstance(value, bool) else default

    return PlatformExtensionEntitlementRights(
        can_assign=_resolve_flag("can_assign", rights.can_assign),
        can_edit_local_copy=_resolve_flag("can_edit_local_copy", rights.can_edit_local_copy),
        can_pin_version=_resolve_flag("can_pin_version", rights.can_pin_version),
        can_upgrade_version=_resolve_flag("can_upgrade_version", rights.can_upgrade_version),
        can_override_source=_resolve_flag("can_override_source", rights.can_override_source),
        can_promote_shared=_resolve_flag("can_promote_shared", rights.can_promote_shared),
    )


def normalize_project_extension_authorization_rights(
    raw: object | None = None,
) -> PlatformExtensionEntitlementRights:
    """Compatibility alias for legacy project-authorization call sites."""
    return normalize_platform_extension_entitlement_rights(raw)


def platform_extension_entitlement_rights_payload(
    rights: PlatformExtensionEntitlementRights,
) -> dict[str, bool]:
    """Serialize entitlement rights into a stable audit-friendly dict."""
    return {
        "can_assign": rights.can_assign,
        "can_edit_local_copy": rights.can_edit_local_copy,
        "can_pin_version": rights.can_pin_version,
        "can_upgrade_version": rights.can_upgrade_version,
        "can_override_source": rights.can_override_source,
        "can_promote_shared": rights.can_promote_shared,
    }


def project_extension_authorization_rights_payload(
    rights: PlatformExtensionEntitlementRights,
) -> dict[str, bool]:
    """Compatibility alias for legacy project-authorization audit payloads."""
    return platform_extension_entitlement_rights_payload(rights)


def platform_extension_entitlement_is_usable(
    rights: PlatformExtensionEntitlementRights,
) -> bool:
    """Return whether an entitlement row should surface in PM-facing usable listings."""
    return any(
        (
            rights.can_assign,
            rights.can_edit_local_copy,
            rights.can_pin_version,
            rights.can_upgrade_version,
            rights.can_override_source,
            rights.can_promote_shared,
        )
    )


def project_extension_authorization_is_visible(
    rights: PlatformExtensionEntitlementRights,
) -> bool:
    """Compatibility alias for legacy project-authorization visibility checks."""
    return platform_extension_entitlement_is_usable(rights)


def extension_installation_decision(
    manifest: ExtensionManifest | ExtensionManifestModel,
    *,
    source_type: MarketplaceSourceType,
) -> PolicyDecision:
    """Return a structured policy decision for installing one extension."""
    extension = unwrap_extension_manifest(manifest)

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
    extension = unwrap_extension_manifest(manifest)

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
    extension = unwrap_extension_manifest(manifest)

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
