"""router — select handler based on classified intent."""

import json
import sys


def main() -> None:
    try:
        data = json.loads(sys.stdin.read())
    except json.JSONDecodeError as exc:
        print(json.dumps({"error": f"Invalid JSON input: {exc}"}))
        sys.exit(1)

    config: dict = data.get("config", {})
    stage_results: dict = data.get("stage_results", {})

    handler_map: dict = config.get("handler_map", {
        "query": "data-query-basic",
        "feedback": "feedback-detector-sentiment",
        "blocked": None,
        "unknown": None,
    })
    intent_skill: str = config.get("intent_skill", "intent-classifier-hybrid")

    # Read intent from a previous classifier step
    classifier_result = stage_results.get(intent_skill, {})
    intent: str = classifier_result.get("intent", "unknown")

    selected_handler = handler_map.get(intent)
    skip_response = (selected_handler is None and intent in ("blocked", "unknown"))

    print(json.dumps({
        "selected_handler": selected_handler,
        "intent": intent,
        "skip_response": skip_response,
        "error": None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
