"""Gateway-owned Feishu interactive card templates.

Builds JSON payloads for governance/control-plane Feishu message cards
(``msg_type="interactive"``). Business-specific alert/report cards must live in
plugin or extension-owned modules instead of the gateway layer.

All functions return a dict that can be passed directly to
``FeishuClient.send_card_message()``.

Card button values follow the convention:
    {"action": "<verb>", "project_id": "...", ...}
The card callback route (POST /webhook/feishu/card) dispatches on ``action``.

Reference: https://open.feishu.cn/document/ukTMukTMukTM/uEjNwUjLxYDM14SM2ATN
"""

from __future__ import annotations

from typing import Any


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
    pipeline deployment that requires human approval.
    """
    type_labels: dict[str, str] = {
        "config_update": "Config update",
        "skill_install": "Skill install",
        "pipeline_deploy": "Pipeline deployment",
        "manual": "Manual change",
    }
    type_label = type_labels.get(change_type, change_type)

    elements: list[dict[str, Any]] = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": (
                    f"**Type:** {type_label}\n"
                    f"**Description:** {description}"
                ),
            },
        },
    ]

    if diff_summary:
        elements.append({
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": f"**Change summary:**\n```\n{diff_summary[:800]}\n```",
            },
        })

    elements += [
        {"tag": "hr"},
        {
            "tag": "action",
            "actions": [
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "Approve"},
                    "type": "primary",
                    "value": {
                        "action": "approve_change",
                        "project_id": project_id,
                        "change_id": change_id,
                    },
                },
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "Reject"},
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
                "content": f"Change approval - {project_name}",
            },
            "template": "orange",
        },
        "elements": elements,
    }
