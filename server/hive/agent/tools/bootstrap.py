"""Bootstrap first-class tool modules with an explicit core vs optional split."""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class ToolModuleSpec:
    """One importable tool module and the packaging role it plays."""

    module_path: str
    packaging: Literal["core", "optional_builtin"]
    extension_id: str | None = None
    tool_names: tuple[str, ...] = ()


CORE_TOOL_MODULE_SPECS: tuple[ToolModuleSpec, ...] = (
    ToolModuleSpec(module_path="hive.agent.tools.keeper_tools", packaging="core"),
    ToolModuleSpec(module_path="hive.agent.tools.queen_tools", packaging="core"),
    ToolModuleSpec(module_path="hive.agent.tools.scout_tools", packaging="core"),
    ToolModuleSpec(module_path="hive.agent.tools.system_tools", packaging="core"),
)

OPTIONAL_BUILTIN_TOOL_MODULE_SPECS: tuple[ToolModuleSpec, ...] = (
    ToolModuleSpec(
        module_path="hive.agent.tools.browser_tools",
        packaging="optional_builtin",
        extension_id="plugin.governed.browser",
        tool_names=(
            "browser_open_session",
            "browser_navigate",
            "browser_wait_for",
            "browser_snapshot",
            "browser_interact",
            "browser_close_session",
        ),
    ),
    ToolModuleSpec(
        module_path="hive.agent.tools.search_tools",
        packaging="optional_builtin",
        extension_id="plugin.live.search",
        tool_names=("search_live",),
    ),
)

_LOADED_TOOL_MODULES: set[str] = set()


def load_tool_modules(specs: tuple[ToolModuleSpec, ...]) -> None:
    """Import tool modules exactly once so their decorators populate TOOL_REGISTRY."""

    for spec in specs:
        if spec.module_path in _LOADED_TOOL_MODULES:
            continue
        importlib.import_module(spec.module_path)
        _LOADED_TOOL_MODULES.add(spec.module_path)


def load_default_tool_modules() -> None:
    """Load the default first-class tool set shipped with OpenHive."""

    load_tool_modules(CORE_TOOL_MODULE_SPECS)
    load_tool_modules(OPTIONAL_BUILTIN_TOOL_MODULE_SPECS)


def optional_builtin_tool_names_by_extension_id() -> dict[str, tuple[str, ...]]:
    """Return the shipped optional built-in tool families keyed by extension id."""

    return {
        spec.extension_id: spec.tool_names
        for spec in OPTIONAL_BUILTIN_TOOL_MODULE_SPECS
        if spec.extension_id is not None and spec.tool_names
    }
