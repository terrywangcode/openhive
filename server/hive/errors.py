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


class StartupError(HiveError):
    """Platform startup precondition failed."""


class ProviderError(HiveError):
    """LLM provider error (API call failure, rate limit, etc.)."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class ScopeViolationError(HiveError):
    """Attempted DB operation outside the agent's scope boundary."""


class SkillError(HiveError):
    """Skill execution error."""


class PoolError(HiveError):
    """Agent pool error (capacity limit, lifecycle error, etc.)."""


class RateLimitError(HiveError):
    """Rate limit exceeded — request or token budget exhausted.

    Attributes:
        retry_after: Seconds the caller should wait before retrying.
    """

    def __init__(self, message: str, retry_after: int = 60) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class CredentialUnavailableError(HiveError):
    """Credential resolution failed — API key env var missing or proxy unreachable.

    Raised by LocalAgentPool.get_or_create() when CredentialProxy cannot resolve
    the LLM API key.  Callers (router, project_ws) must catch this and surface
    a user-readable message rather than silently creating a broken agent.
    """
