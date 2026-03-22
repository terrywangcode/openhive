"""Hive platform exception hierarchy. All domain errors inherit from HiveError."""


class HiveError(Exception):
    """Base class for all Hive platform errors."""


class NotFoundError(HiveError):
    """Resource not found."""


class AuthorizationError(HiveError):
    """Authentication or authorization failure."""


# Alias used in credential proxy
AuthError = AuthorizationError


class ConfigError(HiveError):
    """Configuration or environment variable error."""


class ProviderError(HiveError):
    """LLM provider error (API call failure, rate limit, etc.)."""


class ScopeViolationError(HiveError):
    """Attempted DB operation outside the agent's scope boundary."""


class SkillError(HiveError):
    """Skill execution error."""


class PoolError(HiveError):
    """Agent pool error (capacity limit, lifecycle error, etc.)."""
