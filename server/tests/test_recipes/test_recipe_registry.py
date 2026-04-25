"""Tests for governed recipe registry and preview generation."""

from __future__ import annotations

import pytest

from hive.recipes import BUILTIN_RECIPE_REGISTRY


def test_builtin_recipe_registry_exposes_builtin_governed_recipes() -> None:
    specs = BUILTIN_RECIPE_REGISTRY.list()

    assert [spec.recipe_id for spec in specs] == [
        "recipe.presentation_authoring",
        "recipe.prompt_eval",
        "recipe.tabular_analysis",
        "recipe.web_dashboard_builder",
    ]


def test_registry_resolves_default_recipe_for_supported_task_type() -> None:
    selection = BUILTIN_RECIPE_REGISTRY.resolve_for_task(task_type="analysis")

    assert selection is not None
    assert selection.recipe.recipe_id == "recipe.tabular_analysis"
    assert selection.execution_profile_id == "profile.tabular_transform"


def test_registry_rejects_recipe_task_type_mismatch() -> None:
    with pytest.raises(ValueError, match="does not support task_type"):
        BUILTIN_RECIPE_REGISTRY.resolve_for_task(
            task_type="analysis",
            recipe_id="recipe.prompt_eval",
        )


@pytest.mark.parametrize(
    ("recipe_id", "task_type", "marker"),
    [
        ("recipe.tabular_analysis", "analysis", "Tabular Analysis Preview"),
        ("recipe.prompt_eval", "prompt_eval", "Prompt Eval Preview"),
        ("recipe.web_dashboard_builder", "build_site", "<!doctype html>"),
    ],
)
def test_registry_builds_useful_preview_artifact(
    recipe_id: str,
    task_type: str,
    marker: str,
) -> None:
    selection = BUILTIN_RECIPE_REGISTRY.resolve_for_task(task_type=task_type, recipe_id=recipe_id)
    assert selection is not None

    preview = BUILTIN_RECIPE_REGISTRY.build_preview_artifact(
        recipe_id,
        objective="Produce a preview deliverable.",
        target_paths=["workspace/input.txt"],
        acceptance_criteria=["Preview is readable"],
    )

    assert marker in preview.content
    assert preview.relative_path
    assert "preview" in preview.summary.lower()
