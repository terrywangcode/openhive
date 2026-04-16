"""Tool abstract base class and global registration decorator."""

from abc import ABC, abstractmethod
from typing import Literal


class Tool(ABC):
    """Base class for all Keeper and Scout tools.

    Subclasses must declare ``name`` and ``description`` as class attributes
    and implement ``parameters_schema()`` + ``execute()``.
    """

    name: str
    description: str

    def __init__(self, **kwargs: object) -> None:
        """Allow ToolRegistry to pass shared dependencies through dynamic kwargs."""
        del kwargs

    @classmethod
    def is_concurrency_safe(cls, arguments: dict) -> bool:
        """Return True only for explicitly audited read-only executions."""
        return False

    @classmethod
    def interrupt_behavior(cls) -> Literal["block", "cancel"]:
        """Future-facing interrupt policy for long-running tools."""
        return "block"

    @classmethod
    def emits_progress(cls) -> bool:
        """Whether the tool surfaces intermediate progress events."""
        return False

    @abstractmethod
    def parameters_schema(self) -> dict:
        """Return a JSON Schema dict describing the tool's input parameters.

        Use Pydantic model_json_schema() for auto-generation from typed models.
        """
        ...

    @abstractmethod
    async def execute(self, **params) -> str:
        """Execute the tool and return a plain-text result."""
        ...


# ---------------------------------------------------------------------------
# Global tool registry
# ---------------------------------------------------------------------------

TOOL_REGISTRY: dict[str, type[Tool]] = {}


def register_tool(cls: type[Tool]) -> type[Tool]:
    """Class decorator: register a Tool subclass into the global TOOL_REGISTRY."""
    TOOL_REGISTRY[cls.name] = cls
    return cls
