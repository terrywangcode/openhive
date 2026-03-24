"""Feishu interactive card templates.

Builds JSON payloads for Feishu message cards (msg_type: "interactive").
All functions return a dict that can be passed directly to
FeishuClient.send_card_message().

Card button values follow the convention:
    {"action": "<verb>", "project_id": "...", ...}
The card callback route (POST /webhook/feishu/card) dispatches on "action".

Reference: https://open.feishu.cn/document/ukTMukTMukTM/uEjNwUjLxYDM14SM2ATN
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
    """Alert card for negative feedback spike.

    Sent to PM private chat when Scout detects a notable negative surge.
    Includes an "已处理" (mark handled) action button.
    """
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
    """Daily report card summarising sentiment metrics.

    Sent by the scheduler every morning (configurable time).
    """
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


def build_approval_card(
    project_id: str,
    project_name: str,
    change_id: str,
    change_type: str,
    description: str,
    diff_summary: str,
) -> dict[str, Any]:
    """Change approval card for PM review.

    Sent when Keeper proposes a config update, skill install, or
    forager deployment that requires human approval.
    """
    type_labels: dict[str, str] = {
        "config_update": "配置更新",
        "skill_install": "技能安装",
        "forager_deploy": "采集器部署",
        "manual": "手动变更",
    }
    type_label = type_labels.get(change_type, change_type)

    elements: list[dict[str, Any]] = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": (
                    f"**类型：** {type_label}\n"
                    f"**描述：** {description}"
                ),
            },
        },
    ]

    if diff_summary:
        elements.append({
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": f"**变更摘要：**\n```\n{diff_summary[:800]}\n```",
            },
        })

    elements += [
        {"tag": "hr"},
        {
            "tag": "action",
            "actions": [
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "✅ 批准"},
                    "type": "primary",
                    "value": {
                        "action": "approve_change",
                        "project_id": project_id,
                        "change_id": change_id,
                    },
                },
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "❌ 跳过"},
                    "type": "danger",
                    "value": {
                        "action": "reject_change",
                        "project_id": project_id,
                        "change_id": change_id,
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
                "content": f"🔔 变更审批 — {project_name}",
            },
            "template": "orange",
        },
        "elements": elements,
    }
