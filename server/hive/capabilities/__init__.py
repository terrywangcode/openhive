"""Capability registry primitives and built-in capability specs."""

from hive.capabilities.bindings import (
    BUILTIN_TOOL_CAPABILITY_IDS,
    BUILTIN_WORKSPACE_ACTION_CAPABILITY_IDS,
    resolve_tool_capability_ids,
    resolve_tool_capability_specs,
    resolve_workspace_action_capability_ids,
    resolve_workspace_action_capability_specs,
    serialize_capability_specs,
)
from hive.capabilities.bundles import (
    BUILTIN_CAPABILITY_BUNDLE_REGISTRY,
    BUILTIN_CAPABILITY_BUNDLES,
    CapabilityBundleRegistry,
    CapabilityBundleSpec,
)
from hive.capabilities.registry import (
    BUILTIN_CAPABILITIES,
    BUILTIN_CAPABILITY_REGISTRY,
    CapabilityKind,
    CapabilityRegistry,
    CapabilityScope,
    CapabilitySpec,
)

__all__ = [
    "BUILTIN_CAPABILITIES",
    "BUILTIN_CAPABILITY_BUNDLE_REGISTRY",
    "BUILTIN_CAPABILITY_BUNDLES",
    "BUILTIN_CAPABILITY_REGISTRY",
    "BUILTIN_TOOL_CAPABILITY_IDS",
    "BUILTIN_WORKSPACE_ACTION_CAPABILITY_IDS",
    "CapabilityBundleRegistry",
    "CapabilityBundleSpec",
    "CapabilityKind",
    "CapabilityRegistry",
    "CapabilityScope",
    "CapabilitySpec",
    "resolve_tool_capability_ids",
    "resolve_tool_capability_specs",
    "resolve_workspace_action_capability_ids",
    "resolve_workspace_action_capability_specs",
    "serialize_capability_specs",
]
