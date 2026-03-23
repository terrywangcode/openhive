"""report-generator-daily — generate daily summary report and send to Feishu groups."""

import json
import os
import sys
import urllib.request
from datetime import date


def _get_access_token(app_id: str, app_secret: str) -> str:
    """Obtain Feishu tenant access token."""
    payload = json.dumps({"app_id": app_id, "app_secret": app_secret}).encode()
    req = urllib.request.Request(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
            return data.get("tenant_access_token", "")
    except Exception:
        return ""


def _send_to_group(chat_id: str, text: str, token: str) -> bool:
    if not token:
        return False
    payload = json.dumps({
        "receive_id": chat_id,
        "msg_type": "text",
        "content": json.dumps({"text": text}),
    }).encode()
    req = urllib.request.Request(
        "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id",
        data=payload,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read())
            return result.get("code", -1) == 0
    except Exception:
        return False


def _generate_report(stats: dict, classified: list[dict], config: dict, project_id: str) -> str:
    """Generate a markdown daily report string."""
    today = date.today().isoformat()
    total = stats.get("total", 0)
    negative = stats.get("negative", 0) + stats.get("complaint", 0)
    neutral = stats.get("neutral", 0)
    positive = stats.get("positive", 0)
    neg_pct = round(negative / max(total, 1) * 100, 1)

    top_n = int(config.get("include_top_negative", 5))
    negatives = [
        item for item in classified
        if item.get("sentiment") in ("negative", "complaint")
    ][:top_n]

    lines = [
        f"📊 Daily Report — {today}",
        f"Project: {project_id}",
        "",
        f"Total items: {total}",
        f"Negative: {negative} ({neg_pct}%)",
        f"Neutral: {neutral}",
        f"Positive: {positive}",
    ]

    if negatives:
        lines.append(f"\nTop {len(negatives)} negative items:")
        for i, item in enumerate(negatives, 1):
            text_preview = item.get("text", "")[:80].replace("\n", " ")
            cat = item.get("category", "")
            lines.append(f"{i}. [{cat}] {text_preview}")

    return "\n".join(lines)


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
    classified = classifier_result.get("classified", [])
    stats = classifier_result.get("stats", {})
    project_id = context.get("project_id", "unknown")

    report_text = _generate_report(stats, classified, config, project_id)

    report_groups: list[str] = config.get("report_groups", [])
    groups_sent = 0

    if report_groups:
        app_id = os.environ.get("FEISHU_APP_ID", "")
        app_secret = os.environ.get("FEISHU_APP_SECRET", "")
        token = _get_access_token(app_id, app_secret) if app_id else ""

        for group_id in report_groups:
            if _send_to_group(group_id, report_text, token):
                groups_sent += 1

    print(json.dumps({
        "report_text": report_text,
        "groups_sent": groups_sent,
        "stats": stats,
        "error": None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
