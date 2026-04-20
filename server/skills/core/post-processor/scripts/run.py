"""post-processor — format handler output into a user-facing reply."""

import json
import sys


def _extract_reply(stage_results: dict, config: dict) -> str:
    no_result_msg: str = config.get("no_result_message", "No result available.")

    # Walk stage results in reverse to find the last non-error step with a reply
    for step_result in reversed(list(stage_results.values())):
        if step_result.get("error"):
            continue
        reply = step_result.get("reply") or step_result.get("result")
        if reply is not None:
            return str(reply)

    return no_result_msg


def main() -> None:
    try:
        data = json.loads(sys.stdin.read())
    except json.JSONDecodeError as exc:
        print(json.dumps({"error": f"Invalid JSON input: {exc}"}))
        sys.exit(1)

    config: dict = data.get("config", {})
    stage_results: dict = data.get("stage_results", {})
    max_length: int = config.get("max_reply_length", 1000)

    # Check if router said to skip response
    router_result = stage_results.get("router", {})
    if router_result.get("skip_response"):
        print(json.dumps({"reply": "", "skipped": True, "error": None}, ensure_ascii=False))
        return

    reply = _extract_reply(stage_results, config)

    # Truncate if needed
    if len(reply) > max_length:
        reply = reply[:max_length] + "…"

    print(json.dumps({"reply": reply, "error": None}, ensure_ascii=False))


if __name__ == "__main__":
    main()
