"""Tests for Feishu interactive card builders and card callback route."""

from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hive.gateway.feishu_cards import (
    build_alert_card,
    build_approval_card,
    build_daily_report_card,
)

# ---------------------------------------------------------------------------
# build_alert_card
# ---------------------------------------------------------------------------

def test_alert_card_structure():
    card = build_alert_card(
        project_id="proj1",
        project_name="小米汽车",
        negative_count=12,
        keywords=["刹车", "异响"],
        source_group="gc_group1",
        feedback_ids=["1", "2"],
    )
    assert card["header"]["template"] == "red"
    assert "小米汽车" in card["header"]["title"]["content"]
    # Elements: div + hr + action
    assert len(card["elements"]) == 3
    actions = card["elements"][2]["actions"]
    assert len(actions) == 2


def test_alert_card_mark_handled_action():
    card = build_alert_card(
        project_id="proj1",
        project_name="Test",
        negative_count=5,
        keywords=["test"],
        source_group="gc_test",
        feedback_ids=["10", "11"],
    )
    action_btn = card["elements"][2]["actions"][0]
    assert action_btn["value"]["action"] == "mark_feedback_handled"
    assert action_btn["value"]["feedback_ids"] == ["10", "11"]
    assert action_btn["value"]["project_id"] == "proj1"


def test_alert_card_empty_keywords_shows_dash():
    card = build_alert_card(
        project_id="p",
        project_name="P",
        negative_count=0,
        keywords=[],
        source_group="g",
        feedback_ids=[],
    )
    content = card["elements"][0]["text"]["content"]
    assert "—" in content


def test_alert_card_truncates_keywords_to_5():
    card = build_alert_card(
        project_id="p",
        project_name="P",
        negative_count=1,
        keywords=["k1", "k2", "k3", "k4", "k5", "k6"],
        source_group="g",
        feedback_ids=[],
    )
    content = card["elements"][0]["text"]["content"]
    assert "k6" not in content


# ---------------------------------------------------------------------------
# build_daily_report_card
# ---------------------------------------------------------------------------

def test_daily_report_card_structure():
    card = build_daily_report_card(
        project_id="proj1",
        project_name="小米汽车",
        date="2026-03-24",
        total_messages=100,
        negative_count=20,
        positive_count=60,
        neutral_count=20,
        top_keywords=["品质", "交付"],
    )
    assert card["header"]["template"] == "blue"
    assert "小米汽车" in card["header"]["title"]["content"]
    content = card["elements"][0]["text"]["content"]
    assert "20%" in content  # negative_count / total
    assert "60%" in content  # positive_count / total


def test_daily_report_card_zero_messages_no_crash():
    card = build_daily_report_card(
        project_id="p",
        project_name="P",
        date="2026-01-01",
        total_messages=0,
        negative_count=0,
        positive_count=0,
        neutral_count=0,
        top_keywords=[],
    )
    assert card["header"]["template"] == "blue"


def test_daily_report_card_view_project_action():
    card = build_daily_report_card(
        project_id="proj1",
        project_name="P",
        date="2026-01-01",
        total_messages=10,
        negative_count=2,
        positive_count=5,
        neutral_count=3,
        top_keywords=[],
    )
    actions = card["elements"][-1]["actions"]
    assert actions[0]["value"]["action"] == "view_project"
    assert actions[0]["value"]["project_id"] == "proj1"


# ---------------------------------------------------------------------------
# build_approval_card
# ---------------------------------------------------------------------------

def test_approval_card_structure():
    card = build_approval_card(
        project_id="proj1",
        project_name="小米汽车",
        change_id="42",
        change_type="config_update",
        description="更新 prompt",
        diff_summary="--- old\n+++ new",
    )
    assert card["header"]["template"] == "orange"
    # Elements: div, diff div, hr, action
    assert len(card["elements"]) == 4
    actions = card["elements"][-1]["actions"]
    assert len(actions) == 2


def test_approval_card_approve_action_value():
    card = build_approval_card(
        project_id="proj1",
        project_name="P",
        change_id="99",
        change_type="skill_install",
        description="安装技能",
        diff_summary="",
    )
    actions = card["elements"][-1]["actions"]
    approve_btn = next(a for a in actions if a["value"]["action"] == "approve_change")
    reject_btn = next(a for a in actions if a["value"]["action"] == "reject_change")
    assert approve_btn["value"]["change_id"] == "99"
    assert reject_btn["value"]["change_id"] == "99"
    assert approve_btn["type"] == "primary"
    assert reject_btn["type"] == "danger"


def test_approval_card_no_diff_skips_diff_element():
    card = build_approval_card(
        project_id="p",
        project_name="P",
        change_id="1",
        change_type="manual",
        description="desc",
        diff_summary="",   # empty — no diff div
    )
    # Without diff: div + hr + action = 3 elements
    assert len(card["elements"]) == 3


def test_approval_card_change_type_labels():
    for change_type, expected_label in [
        ("config_update", "配置更新"),
        ("skill_install", "技能安装"),
        ("forager_deploy", "采集器部署"),
        ("manual", "手动变更"),
    ]:
        card = build_approval_card(
            project_id="p", project_name="P",
            change_id="1", change_type=change_type,
            description="d", diff_summary="",
        )
        content = card["elements"][0]["text"]["content"]
        assert expected_label in content, f"Expected '{expected_label}' for {change_type}"


# ---------------------------------------------------------------------------
# Card callback route
# ---------------------------------------------------------------------------

@pytest.fixture()
def card_app():
    """Minimal FastAPI app that wires only the card callback route from main.py."""
    from hive.gateway.card_handlers import handle_change_approval, handle_mark_feedback

    app = FastAPI()

    session_factory = MagicMock()
    pool = MagicMock()
    workspace = None

    # Re-register the card callback as it appears in _mount_routes
    import asyncio
    import json

    import structlog
    from fastapi import Request
    from fastapi.responses import Response

    _logger = structlog.get_logger("test")

    @app.post("/webhook/feishu/card")
    async def feishu_card_callback(request: Request) -> Response:
        try:
            payload = await request.json()
        except Exception as exc:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail="Invalid JSON") from exc

        action_value = payload.get("action", {}).get("value", {})
        action = action_value.get("action", "")
        operator_id = payload.get("open_id", "")

        if action == "mark_feedback_handled":
            asyncio.create_task(
                handle_mark_feedback(
                    project_id=action_value.get("project_id", ""),
                    feedback_ids=action_value.get("feedback_ids", []),
                    session_factory=session_factory,
                )
            )
        elif action in ("approve_change", "reject_change"):
            asyncio.create_task(
                handle_change_approval(
                    project_id=action_value.get("project_id", ""),
                    change_id=action_value.get("change_id", ""),
                    approved=(action == "approve_change"),
                    operator_id=operator_id,
                    pool=pool,
                    session_factory=session_factory,
                    workspace=workspace,
                )
            )

        return Response(
            content=json.dumps({"challenge": payload.get("challenge", "")}),
            media_type="application/json",
        )

    return app


def test_card_callback_mark_feedback_returns_200(card_app):
    client = TestClient(card_app)
    payload = {
        "open_id": "ou_pm1",
        "action": {
            "value": {
                "action": "mark_feedback_handled",
                "project_id": "proj1",
                "feedback_ids": ["1", "2"],
            }
        },
    }
    resp = client.post("/webhook/feishu/card", json=payload)
    assert resp.status_code == 200


def test_card_callback_approve_change_returns_200(card_app):
    client = TestClient(card_app)
    payload = {
        "open_id": "ou_pm1",
        "action": {
            "value": {
                "action": "approve_change",
                "project_id": "proj1",
                "change_id": "42",
            }
        },
    }
    resp = client.post("/webhook/feishu/card", json=payload)
    assert resp.status_code == 200


def test_card_callback_unknown_action_returns_200(card_app):
    """Unknown actions are silently ignored — idempotent."""
    client = TestClient(card_app)
    payload = {
        "open_id": "ou_pm1",
        "action": {"value": {"action": "unknown_action"}},
    }
    resp = client.post("/webhook/feishu/card", json=payload)
    assert resp.status_code == 200


def test_card_callback_invalid_json_returns_400(card_app):
    client = TestClient(card_app, raise_server_exceptions=False)
    resp = client.post(
        "/webhook/feishu/card",
        content="not json",
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 400
