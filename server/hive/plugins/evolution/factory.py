"""Project-scoped evolution plugin selection for composition roots.

Core runtime code should not import business plugin implementations directly.
This module keeps the selection logic at the plugin/composition boundary and
resolves one project's configured evolution behavior from runtime config.
"""

from __future__ import annotations

from pathlib import Path

import structlog

from hive.config import load_project_config
from hive.errors import ConfigError, NotFoundError
from hive.plugins.base import EvolutionPlugin
from hive.plugins.evolution.sentiment import SentimentEvolutionPlugin

logger = structlog.get_logger("hive.plugins.evolution.factory")

_CONFIGURED_PLUGIN_PATH = ("governance", "evolution", "plugin")
_BUILTIN_SENTIMENT_PLUGIN_ID = "builtin.sentiment"


def resolve_project_evolution_plugin(
    *,
    project_id: str,
    workspace: Path,
) -> EvolutionPlugin | None:
    """Return the configured evolution plugin for one project, if any.

    The authoritative source of truth is project config. When no plugin is
    configured, the caller receives ``None`` and can surface a clear refusal
    instead of silently falling back to one business implementation.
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

    if plugin_id == _BUILTIN_SENTIMENT_PLUGIN_ID:
        return SentimentEvolutionPlugin()

    raise ConfigError(
        f"Unsupported evolution plugin {plugin_id!r} for project {project_id!r}. "
        f"Supported values: {_BUILTIN_SENTIMENT_PLUGIN_ID!r}."
    )


def _read_nested_string(config: dict, path: tuple[str, ...]) -> str | None:
    current: object = config
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current if isinstance(current, str) and current.strip() else None
