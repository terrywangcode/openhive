"""Tests for Feishu interactive card builders, card handlers, and callback route."""

from datetime import datetime
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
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
        diff_summary="",  # empty — no diff div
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
            project_id="p",
            project_name="P",
            change_id="1",
            change_type=change_type,
            description="d",
            diff_summary="",
        )
        content = card["elements"][0]["text"]["content"]
        assert expected_label in content, f"Expected '{expected_label}' for {change_type}"


# ---------------------------------------------------------------------------
# card_handlers — handle_mark_feedback
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_handle_mark_feedback_marks_rows_processed():
    """handle_mark_feedback updates FeedbackQueue rows to processed=True."""
    from hive.gateway.card_handlers import handle_mark_feedback

    session = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def session_factory():
        yield session

    await handle_mark_feedback(
        project_id="proj1",
        feedback_ids=["10", "11"],
        session_factory=session_factory,
    )

    assert session.execute.call_count == 2  # one UPDATE per feedback_id
    session.commit.assert_called_once()


@pytest.mark.asyncio
async def test_handle_mark_feedback_empty_list_commits_nothing():
    """Empty feedback_ids list → no execute calls, still commits."""
    from hive.gateway.card_handlers import handle_mark_feedback

    session = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def session_factory():
        yield session

    await handle_mark_feedback(
        project_id="proj1",
        feedback_ids=[],
        session_factory=session_factory,
    )

    session.execute.assert_not_called()
    session.commit.assert_called_once()


# ---------------------------------------------------------------------------
# card_handlers — handle_change_approval
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_handle_change_approval_approve():
    """Approved change delegates to the governed review service."""
    from hive.gateway.card_handlers import handle_change_approval

    with patch("hive.gateway.card_handlers.GovernedChangeService") as service_cls:
        service = service_cls.return_value
        service.review_change = AsyncMock()

        await handle_change_approval(
            project_id="proj1",
            change_id="42",
            approved=True,
            operator_id="ou_pm1",
            pool=MagicMock(),
            session_factory=MagicMock(),
            workspace=None,
        )

    service.review_change.assert_awaited_once_with(
        change_id=42,
        approved=True,
        approved_by="ou_pm1",
    )


@pytest.mark.asyncio
async def test_handle_change_approval_reject():
    """Rejected change delegates to the governed review service."""
    from hive.gateway.card_handlers import handle_change_approval

    with patch("hive.gateway.card_handlers.GovernedChangeService") as service_cls:
        service = service_cls.return_value
        service.review_change = AsyncMock()

        await handle_change_approval(
            project_id="proj1",
            change_id="7",
            approved=False,
            operator_id="ou_pm1",
            pool=MagicMock(),
            session_factory=MagicMock(),
            workspace=None,
        )

    service.review_change.assert_awaited_once_with(
        change_id=7,
        approved=False,
        approved_by="ou_pm1",
    )


# ---------------------------------------------------------------------------
# feishu.py — send_card_message
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_card_message_posts_interactive_type():
    """send_card_message calls SDK create with msg_type=interactive."""
    import json

    from hive.gateway.feishu import FeishuClient

    client = FeishuClient(app_id="test_id", app_secret="test_secret")

    # Mock the SDK's sync message.create method
    mock_resp = MagicMock()
    mock_resp.success.return_value = True

    captured_requests = []

    def fake_create(request):
        captured_requests.append(request)
        return mock_resp

    sdk_client = cast(Any, client._client)
    sdk_client.im.v1.message.create = fake_create

    card = build_alert_card(
        project_id="p1",
        project_name="Test",
        negative_count=3,
        keywords=["k1"],
        source_group="g1",
        feedback_ids=["1"],
    )
    await client.send_card_message("chat_abc", card)

    assert len(captured_requests) == 1
    req = captured_requests[0]
    body = req.body
    assert body.msg_type == "interactive"
    assert body.receive_id == "chat_abc"
    parsed_card = json.loads(body.content)
    assert parsed_card["header"]["template"] == "red"


# ---------------------------------------------------------------------------
# projects.py changes endpoint — new filters
# ---------------------------------------------------------------------------


def _make_project_for_changes():
    p = MagicMock()
    p.id = "proj1"
    p.name = "Test"
    p.status = "active"
    p.pm_user_id = "ou_pm1"
    p.created_at = datetime(2026, 1, 1)
    return p


def _make_change_obj(change_type="config_update", triggered_by="keeper"):
    c = MagicMock()
    c.id = 1
    c.project_id = "proj1"
    c.agent_id = "keeper:proj1"
    c.change_type = change_type
    c.description = "desc"
    c.triggered_by = triggered_by
    c.status = "applied"
    c.diff_content = None
    c.created_at = datetime(2026, 3, 1)
    return c


def _async_gen_changes(session):
    async def dep():
        yield session

    return dep


def _scalar_result_changes(items):
    result = MagicMock()
    scalars = MagicMock()
    scalars.all.return_value = items
    scalars.first.return_value = items[0] if items else None
    result.scalars.return_value = scalars
    return result


def test_changes_endpoint_triggered_by_filter():
    """triggered_by query param is accepted and forwarded."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from hive.gateway.api.projects import get_current_user, get_db_session, router

    project = _make_project_for_changes()
    change = _make_change_obj(triggered_by="pm")

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result_changes([project]),
        _scalar_result_changes([change]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen_changes(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/changes?triggered_by=pm")
    assert resp.status_code == 200
    assert resp.json()[0]["triggered_by"] == "pm"


def test_changes_endpoint_date_range_filter():
    """date_from and date_to query params are accepted."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from hive.gateway.api.projects import get_current_user, get_db_session, router

    project = _make_project_for_changes()
    change = _make_change_obj()

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result_changes([project]),
        _scalar_result_changes([change]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen_changes(session)

    client = TestClient(app)
    resp = client.get("/api/projects/proj1/changes?date_from=2026-01-01&date_to=2026-12-31")
    assert resp.status_code == 200


def test_changes_endpoint_combined_filters():
    """All filters combined: change_type + triggered_by + date_from + date_to."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from hive.gateway.api.projects import get_current_user, get_db_session, router

    project = _make_project_for_changes()

    session = AsyncMock()
    session.execute.side_effect = [
        _scalar_result_changes([project]),
        _scalar_result_changes([]),
    ]

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "ou_pm1", "role": "pm"}
    app.dependency_overrides[get_db_session] = _async_gen_changes(session)

    client = TestClient(app)
    resp = client.get(
        "/api/projects/proj1/changes"
        "?change_type=config_update&triggered_by=keeper"
        "&date_from=2026-01-01&date_to=2026-03-31"
    )
    assert resp.status_code == 200
    assert resp.json() == []


# ---------------------------------------------------------------------------
# Card callback route
# ---------------------------------------------------------------------------


@pytest.fixture()
def card_app():
    """Minimal FastAPI app that wires only the card callback route from main.py."""
    app = FastAPI()

    session_factory = MagicMock()
    pool = MagicMock()
    workspace = None

    async def handle_mark_feedback(**kwargs) -> None:
        return None

    async def handle_change_approval(**kwargs) -> None:
        return None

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


# ---------------------------------------------------------------------------
# Regression: POST /webhook/feishu/card must be registered in create_app()
# ---------------------------------------------------------------------------


def test_create_app_registers_card_callback_route():
    """app.create_app() must include POST /webhook/feishu/card.

    Regression: the route was tested via a local fixture but never wired
    into the actual app factory, so card callbacks would return 404 in prod.
    """
    from unittest.mock import MagicMock

    from hive.gateway.app import create_app

    app = create_app(
        pool=MagicMock(),
        gateway_bot=MagicMock(),
        auth=MagicMock(),
        feishu_client=MagicMock(),
        session_factory=MagicMock(),
    )

    route_paths = {(route.path, frozenset(route.methods or [])) for route in app.routes if isinstance(route, APIRoute)}
    assert any(path == "/webhook/feishu/card" and "POST" in methods for (path, methods) in route_paths), (
        "POST /webhook/feishu/card not found in app routes. Add it to create_app() in hive/gateway/app.py."
    )


def test_create_app_card_callback_accepts_approval_payload():
    """The card route registered by create_app handles approval payloads (returns 200)."""
    from unittest.mock import MagicMock

    from hive.gateway.app import create_app

    with patch("hive.gateway.card_handlers.handle_change_approval", AsyncMock(return_value=None)):
        app = create_app(
            pool=MagicMock(),
            gateway_bot=MagicMock(),
            auth=MagicMock(),
            feishu_client=MagicMock(),
            session_factory=MagicMock(),
        )

        client = TestClient(app)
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
