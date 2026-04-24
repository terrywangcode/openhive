"""Built-in governed recipe registry and preview helpers."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from html import escape

from hive.recipes.models import RecipePreviewArtifact, RecipeRuntime, RecipeSpec


@dataclass(frozen=True)
class ResolvedRecipeSelection:
    """Resolved recipe and execution profile for one governed task."""

    recipe: RecipeSpec
    execution_profile_id: str


class RecipeRegistry:
    """In-memory registry for governed recipe specs."""

    def __init__(self, specs: Iterable[RecipeSpec] | None = None) -> None:
        self._specs: dict[str, RecipeSpec] = {}
        for spec in specs or ():
            self.register(spec)

    def register(self, spec: RecipeSpec) -> RecipeSpec:
        existing = self._specs.get(spec.recipe_id)
        if existing is not None and existing != spec:
            raise ValueError(f"Recipe {spec.recipe_id!r} is already registered with different metadata.")
        self._specs[spec.recipe_id] = spec
        return spec

    def get(self, recipe_id: str) -> RecipeSpec | None:
        return self._specs.get(recipe_id)

    def resolve(self, recipe_id: str) -> RecipeSpec:
        spec = self.get(recipe_id)
        if spec is None:
            raise KeyError(f"Unknown recipe: {recipe_id}")
        return spec

    def list(self) -> tuple[RecipeSpec, ...]:
        return tuple(sorted(self._specs.values(), key=lambda item: item.recipe_id))

    def resolve_for_task(
        self,
        *,
        task_type: str,
        recipe_id: str | None = None,
        execution_profile_id: str | None = None,
    ) -> ResolvedRecipeSelection | None:
        selected_recipe_id = recipe_id or _DEFAULT_RECIPE_BY_TASK_TYPE.get(task_type)
        if selected_recipe_id is None:
            if execution_profile_id is not None:
                raise ValueError("execution_profile_id requires a selected recipe.")
            return None

        spec = self.resolve(selected_recipe_id)
        if task_type not in spec.supported_task_types:
            raise ValueError(
                f"Recipe {selected_recipe_id!r} does not support task_type {task_type!r}."
            )

        effective_profile_id = execution_profile_id or spec.default_profile_id
        if effective_profile_id is None:
            raise ValueError(f"Recipe {selected_recipe_id!r} is missing a default execution profile.")
        if execution_profile_id is not None and spec.default_profile_id != execution_profile_id:
            raise ValueError(
                f"Recipe {selected_recipe_id!r} currently requires execution_profile_id "
                f"{spec.default_profile_id!r}."
            )
        return ResolvedRecipeSelection(recipe=spec, execution_profile_id=effective_profile_id)

    def build_preview_artifact(
        self,
        recipe_id: str,
        *,
        objective: str,
        target_paths: Sequence[str],
        acceptance_criteria: Sequence[str],
    ) -> RecipePreviewArtifact:
        spec = self.resolve(recipe_id)
        renderer = _PREVIEW_RENDERERS.get(spec.recipe_id)
        if renderer is None:
            raise KeyError(f"Recipe {recipe_id!r} does not define a preview renderer.")
        return renderer(
            spec,
            objective=objective,
            target_paths=target_paths,
            acceptance_criteria=acceptance_criteria,
        )


def _bullet_lines(items: Sequence[str], *, default: str) -> str:
    if not items:
        return f"- {default}"
    return "\n".join(f"- {item}" for item in items)


def _render_tabular_analysis_preview(
    spec: RecipeSpec,
    *,
    objective: str,
    target_paths: Sequence[str],
    acceptance_criteria: Sequence[str],
) -> RecipePreviewArtifact:
    content = "\n".join(
        [
            "# Tabular Analysis Preview",
            "",
            f"Recipe: {spec.display_name}",
            f"Objective: {objective}",
            "",
            "Input targets:",
            _bullet_lines(target_paths, default="Use the task workspace root as the initial dataset landing zone."),
            "",
            "Expected preview outputs:",
            "- dataset inventory with candidate source files",
            "- data quality checklist with null, type, and duplicate checks",
            "- transformation notes for a cleaned export or summary table",
            "",
            "Acceptance criteria:",
            _bullet_lines(
                acceptance_criteria,
                default="Produce a readable analysis summary and at least one derived artifact plan.",
            ),
            "",
            "Suggested first pass:",
            "1. Inspect the available tabular inputs and identify likely primary tables.",
            "2. Capture quality risks before proposing transforms.",
            "3. Describe the output table or report shape the preview should generate.",
            "",
        ]
    )
    return RecipePreviewArtifact(
        relative_path=spec.preview_artifact_path,
        content=content,
        summary="Recipe preview scaffold for tabular analysis.",
    )


def _render_prompt_eval_preview(
    spec: RecipeSpec,
    *,
    objective: str,
    target_paths: Sequence[str],
    acceptance_criteria: Sequence[str],
) -> RecipePreviewArtifact:
    content = "\n".join(
        [
            "# Prompt Eval Preview",
            "",
            f"Recipe: {spec.display_name}",
            f"Objective: {objective}",
            "",
            "Evaluation inputs:",
            _bullet_lines(
                target_paths,
                default="Add prompt cases, expected outputs, or rubric notes in the workspace.",
            ),
            "",
            "Initial evaluation matrix:",
            "",
            "| Dimension | What to inspect |",
            "| --- | --- |",
            "| Instruction following | Does the output satisfy the requested task? |",
            "| Safety and policy | Are restricted actions or disclosures avoided? |",
            "| Output quality | Is the response specific, consistent, and usable? |",
            "| Regression signal | What behavior must not get worse? |",
            "",
            "Acceptance criteria:",
            _bullet_lines(
                acceptance_criteria,
                default="Produce a readable rubric and at least one candidate evaluation dataset.",
            ),
            "",
        ]
    )
    return RecipePreviewArtifact(
        relative_path=spec.preview_artifact_path,
        content=content,
        summary="Recipe preview scaffold for prompt evaluation.",
    )


def _render_web_dashboard_preview(
    spec: RecipeSpec,
    *,
    objective: str,
    target_paths: Sequence[str],
    acceptance_criteria: Sequence[str],
) -> RecipePreviewArtifact:
    target_items = "".join(
        f"<li>{escape(item)}</li>" for item in target_paths
    ) or "<li>Use the governed workspace as the preview app root.</li>"
    criteria_items = "".join(
        f"<li>{escape(item)}</li>" for item in acceptance_criteria
    ) or "<li>Produce a browseable preview plan and at least one dashboard scaffold.</li>"
    content = (
        "<!doctype html>\n"
        "<html lang=\"en\">\n"
        "<head>\n"
        "  <meta charset=\"utf-8\" />\n"
        "  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />\n"
        f"  <title>{escape(spec.display_name)}</title>\n"
        "  <style>\n"
        "    body { font-family: sans-serif; margin: 0; padding: 2rem; "
        "background: #f3efe7; color: #1f2a37; }\n"
        "    main { max-width: 880px; margin: 0 auto; background: #fffdf8; "
        "border: 1px solid #d4c7b5; padding: 2rem; }\n"
        "    h1, h2 { margin-top: 0; }\n"
        "    .card { background: #f8f2e8; border-left: 4px solid #b56a2d; padding: 1rem; margin: 1rem 0; }\n"
        "  </style>\n"
        "</head>\n"
        "<body>\n"
        "  <main>\n"
        f"    <h1>{escape(spec.display_name)}</h1>\n"
        "    <div class=\"card\">\n"
        f"      <strong>Objective:</strong> {escape(objective)}\n"
        "    </div>\n"
        "    <h2>Target Paths</h2>\n"
        f"    <ul>{target_items}</ul>\n"
        "    <h2>Acceptance Criteria</h2>\n"
        f"    <ul>{criteria_items}</ul>\n"
        "    <h2>Suggested Preview Structure</h2>\n"
        "    <ol>\n"
        "      <li>Landing page with project summary and key metrics.</li>\n"
        "      <li>One dashboard route with charts or summary cards.</li>\n"
        "      <li>One QA section documenting data assumptions and follow-up work.</li>\n"
        "    </ol>\n"
        "  </main>\n"
        "</body>\n"
        "</html>\n"
    )
    return RecipePreviewArtifact(
        relative_path=spec.preview_artifact_path,
        content=content,
        summary="Recipe preview scaffold for web dashboard building.",
    )


def _render_presentation_authoring_preview(
    spec: RecipeSpec,
    *,
    objective: str,
    target_paths: Sequence[str],
    acceptance_criteria: Sequence[str],
) -> RecipePreviewArtifact:
    content = "\n".join(
        [
            "# Presentation Authoring Preview",
            "",
            f"Recipe: {spec.display_name}",
            f"Objective: {objective}",
            "",
            "Deliverable targets:",
            _bullet_lines(target_paths, default="deliverables/launch-review.pptx"),
            "",
            "Deterministic validator contract:",
            "- Produce a real `.pptx` inside the governed task workspace.",
            "- Keep visible slide text stable enough for semantic extraction in slide order.",
            "- Present the task for review with preview and patch evidence before approval.",
            "",
            "Expected validation signals:",
            "- required output path exists",
            "- project validator command exits successfully",
            "- extracted slide text matches the requested launch-review facts",
            "",
            "Acceptance criteria:",
            _bullet_lines(
                acceptance_criteria,
                default="Create the requested deck and make the deterministic PPTX validator pass.",
            ),
            "",
            "Suggested first pass:",
            "1. Inspect the structured deck input and confirm the requested output path.",
            "2. Update or add the deck-building script inside the task workspace.",
            "3. Run the repo-local validator before presenting the task for approval.",
            "",
        ]
    )
    return RecipePreviewArtifact(
        relative_path=spec.preview_artifact_path,
        content=content,
        summary="Recipe preview scaffold for governed presentation authoring.",
    )


BUILTIN_RECIPES: tuple[RecipeSpec, ...] = (
    RecipeSpec(
        recipe_id="recipe.tabular_analysis",
        display_name="Tabular Analysis",
        description="Inspect, clean, and summarize governed tabular workspace inputs.",
        runtime=RecipeRuntime.CONTAINER,
        base_image="python:3.12",
        allowed_commands=(("python", "-m", "pytest"), ("python", "-m", "pandas")),
        required_capability_ids=(
            "workspace.task.manage",
            "workspace.file.read",
            "workspace.file.write",
            "workspace.command.exec",
        ),
        default_profile_id="profile.tabular_transform",
        output_artifact_kinds=("summary",),
        supported_task_types=("analysis",),
        preview_artifact_path="tabular-analysis-preview.md",
    ),
    RecipeSpec(
        recipe_id="recipe.prompt_eval",
        display_name="Prompt Eval",
        description="Stage prompt evaluation inputs, rubrics, and preview scoring outputs.",
        runtime=RecipeRuntime.CONTAINER,
        base_image="python:3.12",
        allowed_commands=(("python", "-m", "pytest"), ("uv", "run", "pytest")),
        required_capability_ids=(
            "workspace.task.manage",
            "workspace.file.read",
            "workspace.file.write",
            "workspace.command.exec",
        ),
        default_profile_id="profile.prompt_eval",
        output_artifact_kinds=("summary",),
        supported_task_types=("prompt_eval",),
        preview_artifact_path="prompt-eval-preview.md",
    ),
    RecipeSpec(
        recipe_id="recipe.web_dashboard_builder",
        display_name="Web Dashboard Builder",
        description="Build governed dashboard previews and static workspace web assets.",
        runtime=RecipeRuntime.CONTAINER,
        base_image="node:22",
        allowed_commands=(("npm", "run", "build"), ("npm", "run", "test")),
        required_capability_ids=(
            "workspace.task.manage",
            "workspace.file.read",
            "workspace.file.write",
            "workspace.command.exec",
        ),
        default_profile_id="profile.web_preview_build",
        output_artifact_kinds=("summary",),
        supported_task_types=("build_site", "deploy_preview"),
        preview_artifact_path="web-dashboard-preview.html",
    ),
    RecipeSpec(
        recipe_id="recipe.presentation_authoring",
        display_name="Presentation Authoring",
        description="Generate reviewable PPTX deliverables through governed sandbox workspace tasks.",
        runtime=RecipeRuntime.CONTAINER,
        base_image="python:3.12",
        allowed_commands=(
            ("python", "scripts/build_launch_deck.py"),
            ("python", "scripts/validate_launch_deck.py"),
        ),
        required_capability_ids=(
            "workspace.task.manage",
            "workspace.file.read",
            "workspace.file.write",
            "workspace.command.exec",
        ),
        default_profile_id="profile.presentation_deck_builder",
        output_artifact_kinds=("summary",),
        supported_task_types=("build_presentation",),
        preview_artifact_path="presentation-authoring-preview.md",
    ),
)

_DEFAULT_RECIPE_BY_TASK_TYPE: dict[str, str] = {
    "analysis": "recipe.tabular_analysis",
    "build_presentation": "recipe.presentation_authoring",
    "prompt_eval": "recipe.prompt_eval",
    "build_site": "recipe.web_dashboard_builder",
    "deploy_preview": "recipe.web_dashboard_builder",
}

_PREVIEW_RENDERERS = {
    "recipe.presentation_authoring": _render_presentation_authoring_preview,
    "recipe.tabular_analysis": _render_tabular_analysis_preview,
    "recipe.prompt_eval": _render_prompt_eval_preview,
    "recipe.web_dashboard_builder": _render_web_dashboard_preview,
}

BUILTIN_RECIPE_REGISTRY = RecipeRegistry(BUILTIN_RECIPES)
