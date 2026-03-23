"""alert-sender-feishu — evaluate alert conditions and send Feishu webhook notifications."""

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any


def _resolve_env(value: str) -> str:
    """Expand ${ENV_VAR} placeholders."""
    import re
    def _replace(m: re.Match) -> str:
        return os.environ.get(m.group(1), "")
    return re.sub(r"\$\{([A-Z0-9_]+)\}", _replace, value)


def _check_negative_count(stats: dict, condition: dict) -> bool:
    threshold = int(condition.get("threshold", 10))
    negative = stats.get("negative", 0) + stats.get("complaint", 0)
    return negative >= threshold


def _check_crisis_keyword(classified: list[dict], condition: dict) -> list[str]:
    keywords = [kw.lower() for kw in condition.get("keywords", [])]
    matched: list[str] = []
    for item in classified:
        text_lower = item.get("text", "").lower()
        for kw in keywords:
            if kw in text_lower and kw not in matched:
                matched.append(kw)
    return matched


def _send_webhook(webhook_url: str, message: str) -> bool:
    payload = json.dumps({
        "msg_type": "text",
        "content": {"text": message},
    }).encode()
    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status == 200
    except Exception:
        return False


def main() -> None:
    try:
        data = json.loads(sys.stdin.read())
    except json.JSONDecodeError as exc:
        print(json.dumps({"error": f"Invalid JSON input: {exc}"}))
        sys.exit(1)

    config = data.get("config", {})
    stage_results = data.get("stage_results", {})
    context = data.get("context", {})

    classifier_result = stage_results.get("sentiment-classifier", {})
    classified: list[dict] = classifier_result.get("classified", [])
    stats: dict[str, Any] = classifier_result.get("stats", {})

    conditions: list[dict] = config.get("conditions", [])
    project_id = context.get("project_id", "unknown")

    alerts_sent = 0
    triggered: list[str] = []
    errors: list[str] = []

    for condition in conditions:
        ctype = condition.get("type", "")
        severity = condition.get("severity", "medium")
        webhook_env = condition.get("webhook_env", "")
        webhook_url = _resolve_env(f"${{{webhook_env}}}") if webhook_env else ""

        triggered_condition = False
        message = ""

        if ctype == "negative_count" and _check_negative_count(stats, condition):
            threshold = condition.get("threshold", 10)
            negative = stats.get("negative", 0) + stats.get("complaint", 0)
            message = (
                f"[{severity.upper()} ALERT] Project {project_id}\n"
                f"Negative count ({negative}) exceeded threshold ({threshold}).\n"
                f"Total items: {stats.get('total', 0)}"
            )
            triggered_condition = True

        elif ctype == "crisis_keyword":
            matched_kws = _check_crisis_keyword(classified, condition)
            if matched_kws:
                message = (
                    f"[{severity.upper()} ALERT] Project {project_id}\n"
                    f"Crisis keywords detected: {', '.join(matched_kws)}\n"
                    f"Total items analysed: {stats.get('total', 0)}"
                )
                triggered_condition = True

        if triggered_condition:
            triggered.append(ctype)
            if webhook_url:
                ok = _send_webhook(webhook_url, message)
                if ok:
                    alerts_sent += 1
                else:
                    errors.append(f"Webhook send failed for condition: {ctype}")
            else:
                # No webhook — log only (development mode)
                alerts_sent += 1

    print(json.dumps({
        "alerts_sent": alerts_sent,
        "triggered_conditions": triggered,
        "stats_snapshot": stats,
        "errors": errors,
        "error": errors[0] if len(errors) == len(triggered) and triggered else None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
