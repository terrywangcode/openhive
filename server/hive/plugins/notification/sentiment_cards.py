"""Sentiment-monitoring Feishu card templates.

These builders are intentionally plugin-owned because their payloads encode
business concepts such as negative feedback spikes and daily sentiment reports.
"""

from __future__ import annotations

from typing import Any


def build_alert_card(
    project_id: str,
    project_name: str,
    negative_count: int,
    keywords: list[str],
    source_group: str,
    feedback_ids: list[str],
) -> dict[str, Any]:
    """Build a negative-feedback alert card for PM review."""
    keyword_str = "、".join(keywords[:5]) if keywords else "—"
    elements: list[dict[str, Any]] = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": (
                    f"**项目：** {project_name}\n"
                    f"**来源群：** {source_group}\n"
                    f"**负面反馈数：** {negative_count} 条\n"
                    f"**关键词：** {keyword_str}"
                ),
            },
        },
        {"tag": "hr"},
        {
            "tag": "action",
            "actions": [
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "✅ 已处理"},
                    "type": "primary",
                    "value": {
                        "action": "mark_feedback_handled",
                        "project_id": project_id,
                        "feedback_ids": feedback_ids,
                    },
                },
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "🔍 查看详情"},
                    "type": "default",
                    "value": {
                        "action": "view_project",
                        "project_id": project_id,
                    },
                },
            ],
        },
    ]

    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {
                "tag": "plain_text",
                "content": f"⚠️ 负面反馈预警 — {project_name}",
            },
            "template": "red",
        },
        "elements": elements,
    }


def build_daily_report_card(
    project_id: str,
    project_name: str,
    date: str,
    total_messages: int,
    negative_count: int,
    positive_count: int,
    neutral_count: int,
    top_keywords: list[str],
) -> dict[str, Any]:
    """Build a daily sentiment summary card."""
    total = total_messages or 1  # avoid zero division
    neg_pct = round(negative_count / total * 100)
    pos_pct = round(positive_count / total * 100)
    keyword_str = "、".join(top_keywords[:5]) if top_keywords else "—"

    sentiment_bar = f"负面 {neg_pct}%  |  正面 {pos_pct}%  |  中性 {100 - neg_pct - pos_pct}%"

    elements: list[dict[str, Any]] = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": (
                    f"**日期：** {date}\n"
                    f"**总消息量：** {total_messages} 条\n"
                    f"**情感分布：** {sentiment_bar}\n"
                    f"**高频关键词：** {keyword_str}"
                ),
            },
        },
        {"tag": "hr"},
        {
            "tag": "action",
            "actions": [
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "📊 查看趋势图"},
                    "type": "default",
                    "value": {
                        "action": "view_project",
                        "project_id": project_id,
                    },
                },
            ],
        },
    ]

    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {
                "tag": "plain_text",
                "content": f"📋 每日摘要 — {project_name}",
            },
            "template": "blue",
        },
        "elements": elements,
    }
