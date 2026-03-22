"""Credential resolver — expand ${ENV_VAR} placeholders to live values.

Real secrets live only in the Gateway process environment.
config.yaml stores only placeholders; this module resolves them at runtime.
"""

import os
import re

from hive.errors import ConfigError

_PLACEHOLDER_RE = re.compile(r"\$\{([A-Z0-9_]+)\}")


def resolve(value: str) -> str:
    """Replace ``${ENV_VAR}`` tokens in *value* with the corresponding environment variables.

    Args:
        value: A string that may contain one or more ``${VAR_NAME}`` placeholders.

    Returns:
        The string with all placeholders substituted.

    Raises:
        ConfigError: if a referenced environment variable is not set.
    """

    def _replace(match: re.Match) -> str:
        key = match.group(1)
        val = os.environ.get(key)
        if val is None:
            raise ConfigError(f"Missing environment variable: {key}")
        return val

    return _PLACEHOLDER_RE.sub(_replace, value)


def has_placeholder(value: str) -> bool:
    """Return True if *value* contains at least one ``${...}`` placeholder."""
    return bool(_PLACEHOLDER_RE.search(value))
