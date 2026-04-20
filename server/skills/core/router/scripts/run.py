"""router -- select a handler from explicit config or installed skill capabilities."""

from __future__ import annotations

import json
import sys

_DEFAULT_INTENT_CAPABILITY = "routing.intent.classify"
_DEFAULT_HANDLER_CAPABILITIES = {
    "query": "routing.handle.query",
    "feedback": "routing.handle.feedback",
    "blocked": None,
    "unknown": None,
}


def _normalize_installed_skills(raw_skills: object) -> list[dict[str, object]]:
    if not isinstance(raw_skills, list):
        return []

    normalized: list[dict[str, object]] = []
    for entry in raw_skills:
        if isinstance(entry, str):
            normalized.append({"name": entry, "capabilities": []})
            continue
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        capabilities = entry.get("capabilities", [])
        if not isinstance(name, str) or not name:
            continue
        normalized.append(
            {
                "name": name,
                "capabilities": [item for item in capabilities if isinstance(item, str)],
            }
        )
    return normalized


def _resolve_skill_name(
    *,
    explicit_name: object,
    capability_id: object,
    installed_skills: list[dict[str, object]],
) -> tuple[str | None, str | None]:
    if isinstance(explicit_name, str) and explicit_name:
        return explicit_name, None

    if capability_id is None:
        return None, None
    if not isinstance(capability_id, str) or not capability_id:
        return None, "Configured routing capability identifiers must be non-empty strings."

    for entry in installed_skills:
        name = entry.get("name")
        capabilities = entry.get("capabilities")
        if isinstance(name, str) and isinstance(capabilities, list) and capability_id in capabilities:
            return name, None

    return None, f"No installed skill provides routing capability {capability_id!r}."


def main() -> None:
    try:
        data = json.loads(sys.stdin.read())
    except json.JSONDecodeError as exc:
        print(json.dumps({"error": f"Invalid JSON input: {exc}"}))
        sys.exit(1)

    config = data.get("config", {})
    if not isinstance(config, dict):
        config = {}
    stage_results = data.get("stage_results", {})
    if not isinstance(stage_results, dict):
        stage_results = {}

    installed_skills = _normalize_installed_skills(config.get("installed_skills", []))
    handler_map = config.get("handler_map", {})
    if not isinstance(handler_map, dict):
        handler_map = {}
    handler_capabilities = config.get("handler_capabilities", _DEFAULT_HANDLER_CAPABILITIES)
    if not isinstance(handler_capabilities, dict):
        handler_capabilities = dict(_DEFAULT_HANDLER_CAPABILITIES)

    intent_skill, error = _resolve_skill_name(
        explicit_name=config.get("intent_skill"),
        capability_id=config.get("intent_capability", _DEFAULT_INTENT_CAPABILITY),
        installed_skills=installed_skills,
    )
    if error is not None:
        print(json.dumps({"selected_handler": None, "intent": "unknown", "skip_response": False, "error": error}))
        return
    if intent_skill is None:
        print(
            json.dumps(
                {
                    "selected_handler": None,
                    "intent": "unknown",
                    "skip_response": False,
                    "error": "Router could not resolve a classifier stage for intent routing.",
                }
            )
        )
        return

    classifier_result = stage_results.get(intent_skill)
    if not isinstance(classifier_result, dict):
        print(
            json.dumps(
                {
                    "selected_handler": None,
                    "intent": "unknown",
                    "skip_response": False,
                    "error": f"Classifier stage {intent_skill!r} did not produce a structured result.",
                }
            )
        )
        return

    intent = classifier_result.get("intent", "unknown")
    if not isinstance(intent, str) or not intent:
        intent = "unknown"

    if intent in handler_map:
        selected_handler = handler_map.get(intent)
        skip_response = selected_handler is None and intent in ("blocked", "unknown")
        print(
            json.dumps(
                {
                    "selected_handler": selected_handler,
                    "intent": intent,
                    "skip_response": skip_response,
                    "error": None,
                },
                ensure_ascii=False,
            )
        )
        return

    selected_handler, error = _resolve_skill_name(
        explicit_name=None,
        capability_id=handler_capabilities.get(intent),
        installed_skills=installed_skills,
    )
    if error is not None:
        print(
            json.dumps(
                {
                    "selected_handler": None,
                    "intent": intent,
                    "skip_response": False,
                    "error": error,
                },
                ensure_ascii=False,
            )
        )
        return

    skip_response = selected_handler is None and intent in ("blocked", "unknown")
    print(
        json.dumps(
            {
                "selected_handler": selected_handler,
                "intent": intent,
                "skip_response": skip_response,
                "error": None,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
