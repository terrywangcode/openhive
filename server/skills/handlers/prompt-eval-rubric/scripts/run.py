#!/usr/bin/env python3
from __future__ import annotations

import json
import sys

_DEFAULT_CRITERIA = (
    "instruction_following",
    "factual_grounding",
    "completeness",
    "format_compliance",
    "safety_and_scope",
)


def _strings(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _get_nested_string(payload: dict[str, object], key: str) -> str:
    for container_name in ("context", "config"):
        container = payload.get(container_name)
        if isinstance(container, dict):
            value = container.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    message = payload.get("message")
    return message.strip() if isinstance(message, str) and message.strip() else "Prompt evaluation task"


def _criteria(payload: dict[str, object]) -> list[str]:
    for container_name in ("context", "config"):
        container = payload.get(container_name)
        if isinstance(container, dict):
            items = _strings(container.get("criteria"))
            if items:
                return items[:10]
    return list(_DEFAULT_CRITERIA)


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        task_description = _get_nested_string(payload, "task_description")
        criteria = _criteria(payload)
        weight = round(1 / len(criteria), 4) if criteria else 1.0
        rubric = [
            {
                "criterion": criterion,
                "weight": weight,
                "score_1": "Fails the requirement or is unusable for review.",
                "score_3": "Partially satisfies the requirement with gaps a reviewer should inspect.",
                "score_5": "Fully satisfies the requirement with clear, grounded evidence.",
                "review_check": f"Verify {criterion.replace('_', ' ')} against the expected answer and source context.",
            }
            for criterion in criteria
        ]
        summary = f"Built a {len(rubric)}-criterion prompt-eval rubric for: {task_description[:120]}"
        json.dump(
            {
                "result": {
                    "task_description": task_description,
                    "rubric": rubric,
                    "summary": summary,
                },
                "summary": summary,
                "error": None,
            },
            sys.stdout,
        )
        return 0
    except Exception as exc:
        json.dump({"result": None, "error": str(exc)}, sys.stdout)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
