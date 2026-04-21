"""Project-scoped evolution plugin selection for composition roots.

Core runtime code should not import business plugin implementations directly.
The public repository intentionally ships no built-in business evolution
plugins; projects must provide their own plugin package if they need one.
"""

from __future__ import annotations

from pathlib import Path

import structlog

from hive.config import load_project_config
from hive.errors import ConfigError, NotFoundError
from hive.plugins.base import EvolutionPlugin

logger = structlog.get_logger("hive.plugins.evolution.factory")

_CONFIGURED_PLUGIN_PATH = ("governance", "evolution", "plugin")


def resolve_project_evolution_plugin(
    *,
    project_id: str,
    workspace: Path,
) -> EvolutionPlugin | None:
    """Return the configured evolution plugin for one project, if any.

    The authoritative source of truth is project config. When no plugin is
    configured, the caller receives ``None`` and can surface a clear refusal.
    The public repo does not ship built-in business evolution implementations.
    """

    try:
        config = load_project_config(project_id, workspace=workspace)
    except NotFoundError:
        logger.debug(
            "plugins.evolution.project_config_missing",
            project_id=project_id,
        )
        return None
    except ConfigError:
        raise

    plugin_id = _read_nested_string(config, _CONFIGURED_PLUGIN_PATH)
    if plugin_id is None:
        logger.debug(
            "plugins.evolution.not_configured",
            project_id=project_id,
            config_path=".".join(_CONFIGURED_PLUGIN_PATH),
        )
        return None

    raise ConfigError(
        f"Unsupported evolution plugin {plugin_id!r} for project {project_id!r}. "
        "The public repository ships no built-in business evolution plugins; "
        "provide the plugin from a private or project-local package instead."
    )


def _read_nested_string(config: dict, path: tuple[str, ...]) -> str | None:
    current: object = config
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current if isinstance(current, str) and current.strip() else None
