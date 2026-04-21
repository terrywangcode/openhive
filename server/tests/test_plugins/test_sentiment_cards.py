"""Tests for plugin-owned sentiment Feishu card builders."""

from hive.plugins.notification.sentiment_cards import (
    build_alert_card,
    build_daily_report_card,
)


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
    assert "20%" in content
    assert "60%" in content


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
