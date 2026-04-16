"""Stable backend models for governed workspace recipes."""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

StableId = Annotated[
    str,
    Field(
        min_length=3,
        max_length=120,
        pattern=r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$",
    ),
]


class RecipeRuntime(StrEnum):
    """Supported runtime strategies for governed recipes."""

    BUILTIN = "builtin"
    CONTAINER = "container"
    REMOTE = "remote"


class RecipeSpec(BaseModel):
    """Reusable governed task environment metadata."""

    model_config = ConfigDict(frozen=True)

    recipe_id: StableId
    display_name: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=1000)
    runtime: RecipeRuntime
    base_image: str | None = Field(default=None, min_length=1, max_length=200)
    allowed_commands: tuple[tuple[str, ...], ...] = Field(default_factory=tuple)
    required_capability_ids: tuple[str, ...] = Field(default_factory=tuple)
    default_profile_id: str | None = Field(default=None, min_length=3, max_length=120)
    output_artifact_kinds: tuple[str, ...] = Field(default_factory=tuple)
    supported_task_types: tuple[str, ...] = Field(default_factory=tuple, min_length=1)
    preview_artifact_path: str = Field(min_length=1, max_length=200)

    @field_validator(
        "required_capability_ids",
        "output_artifact_kinds",
        "supported_task_types",
        mode="before",
    )
    @classmethod
    def normalize_string_sequence(cls, value: object) -> tuple[str, ...]:
        return _normalize_string_sequence(value)

    @field_validator("allowed_commands", mode="before")
    @classmethod
    def normalize_commands(cls, value: object) -> tuple[tuple[str, ...], ...]:
        if value is None:
            return ()
        if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
            raise TypeError("allowed_commands must be a sequence of argv sequences.")

        normalized: list[tuple[str, ...]] = []
        seen: set[tuple[str, ...]] = set()
        for item in value:
            if not isinstance(item, Sequence) or isinstance(item, (str, bytes)):
                raise TypeError("allowed_commands must be a sequence of argv sequences.")
            argv = tuple(str(part) for part in item)
            if not argv:
                raise ValueError("allowed_commands entries must not be empty.")
            if argv in seen:
                raise ValueError(f"Found duplicate allowed command {argv!r}.")
            seen.add(argv)
            normalized.append(argv)
        return tuple(normalized)


class RecipePreviewArtifact(BaseModel):
    """Useful preview artifact content synthesized from one recipe selection."""

    model_config = ConfigDict(frozen=True)

    relative_path: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1)
    summary: str = Field(min_length=1, max_length=200)


def _normalize_string_sequence(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        items = (value,)
    elif isinstance(value, Sequence):
        items = tuple(value)
    else:
        raise TypeError("Expected a string or a sequence of strings.")

    normalized: list[str] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, str):
            raise TypeError("Expected a string or a sequence of strings.")
        if item in seen:
            raise ValueError(f"Found duplicate value {item!r}.")
        seen.add(item)
        normalized.append(item)
    return tuple(normalized)
