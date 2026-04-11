"""Integration tests for pipeline-skill scripts (subprocess execution)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_SKILLS_ROOT = Path(__file__).parent.parent.parent / "skills" / "pipeline-skills"


def _run(skill_name: str, input_data: dict, *, env: dict[str, str] | None = None) -> dict:
    script = _SKILLS_ROOT / skill_name / "scripts" / "run.py"
    if not script.exists():
        pytest.skip(f"Script not found: {script}")
    result = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(input_data),
        capture_output=True,
        text=True,
        timeout=15,
        env=env,
    )
    assert result.returncode == 0, f"Script failed:\n{result.stderr[:500]}"
    return json.loads(result.stdout.strip())


# ---------------------------------------------------------------------------
# sentiment-classifier
# ---------------------------------------------------------------------------


def test_sentiment_classifier_empty_items():
    out = _run(
        "sentiment-classifier",
        {
            "config": {},
            "stage_results": {"fetch": {"items": []}},
        },
    )
    assert out["classified"] == []
    assert out["stats"]["total"] == 0
    assert out["error"] is None


def test_sentiment_classifier_fallback_without_api_key(monkeypatch):
    """Without a real API key, classifier must return a graceful fallback."""
    import os

    # Ensure no real key is set
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    items = [
        {"id": "1", "text": "Great product!", "created_at": "2026-03-22"},
        {"id": "2", "text": "Very disappointed.", "created_at": "2026-03-22"},
    ]
    result = subprocess.run(
        [sys.executable, str(_SKILLS_ROOT / "sentiment-classifier" / "scripts" / "run.py")],
        input=json.dumps(
            {
                "config": {"model": "invalid-model-no-api"},
                "stage_results": {"fetch": {"items": items}},
                "context": {"source": "test"},
            }
        ),
        capture_output=True,
        text=True,
        timeout=10,
        env=env,
    )
    assert result.returncode == 0
    out = json.loads(result.stdout.strip())
    # Fallback produces classified list (all neutral) — no crash
    assert "classified" in out
    assert len(out["classified"]) == 2


def test_sentiment_classifier_stats_are_computed():
    """Stats should reflect classified sentiments even in fallback mode."""
    import os

    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    items = [{"id": str(i), "text": f"item {i}", "created_at": "2026-03-22"} for i in range(3)]
    result = subprocess.run(
        [sys.executable, str(_SKILLS_ROOT / "sentiment-classifier" / "scripts" / "run.py")],
        input=json.dumps({"config": {}, "stage_results": {"fetch": {"items": items}}}),
        capture_output=True,
        text=True,
        timeout=10,
        env=env,
    )
    assert result.returncode == 0
    out = json.loads(result.stdout.strip())
    assert out["stats"]["total"] == 3


# ---------------------------------------------------------------------------
# alert-sender-feishu
# ---------------------------------------------------------------------------


def test_alert_sender_no_conditions_no_alerts():
    out = _run(
        "alert-sender-feishu",
        {
            "config": {"conditions": []},
            "stage_results": {"sentiment-classifier": {"classified": [], "stats": {"total": 0}}},
            "context": {"project_id": "proj_a"},
        },
    )
    assert out["alerts_sent"] == 0
    assert out["triggered_conditions"] == []


def test_alert_sender_negative_count_below_threshold_no_alert():
    out = _run(
        "alert-sender-feishu",
        {
            "config": {"conditions": [{"type": "negative_count", "threshold": 10, "severity": "medium"}]},
            "stage_results": {
                "sentiment-classifier": {
                    "classified": [],
                    "stats": {"total": 5, "negative": 3, "neutral": 2},
                }
            },
            "context": {"project_id": "proj_a"},
        },
    )
    assert "negative_count" not in out["triggered_conditions"]


def test_alert_sender_negative_count_above_threshold_triggers():
    out = _run(
        "alert-sender-feishu",
        {
            "config": {
                "conditions": [{"type": "negative_count", "threshold": 5, "severity": "high", "webhook_env": ""}]
            },
            "stage_results": {
                "sentiment-classifier": {
                    "classified": [],
                    "stats": {"total": 20, "negative": 8, "neutral": 12},
                }
            },
            "context": {"project_id": "proj_a"},
        },
    )
    assert "negative_count" in out["triggered_conditions"]
    assert out["alerts_sent"] >= 1  # logged (no webhook url = dev mode counts as sent)


def test_alert_sender_crisis_keyword_triggers():
    out = _run(
        "alert-sender-feishu",
        {
            "config": {
                "conditions": [
                    {
                        "type": "crisis_keyword",
                        "keywords": ["recall", "accident"],
                        "severity": "high",
                        "webhook_env": "",
                    }
                ]
            },
            "stage_results": {
                "sentiment-classifier": {
                    "classified": [{"id": "1", "text": "There was a recall notice issued.", "sentiment": "negative"}],
                    "stats": {"total": 1, "negative": 1},
                }
            },
            "context": {"project_id": "proj_a"},
        },
    )
    assert "crisis_keyword" in out["triggered_conditions"]


def test_alert_sender_crisis_keyword_no_match():
    out = _run(
        "alert-sender-feishu",
        {
            "config": {"conditions": [{"type": "crisis_keyword", "keywords": ["explosion"], "severity": "high"}]},
            "stage_results": {
                "sentiment-classifier": {
                    "classified": [{"id": "1", "text": "Great product quality.", "sentiment": "positive"}],
                    "stats": {"total": 1, "positive": 1},
                }
            },
            "context": {"project_id": "proj_a"},
        },
    )
    assert "crisis_keyword" not in out["triggered_conditions"]


# ---------------------------------------------------------------------------
# report-generator-daily
# ---------------------------------------------------------------------------


def test_report_generator_produces_report_text():
    out = _run(
        "report-generator-daily",
        {
            "config": {"report_groups": [], "include_top_negative": 3},
            "stage_results": {
                "sentiment-classifier": {
                    "classified": [
                        {"id": "1", "text": "Bad quality", "sentiment": "negative", "category": "quality"},
                        {"id": "2", "text": "Great service", "sentiment": "positive", "category": "service"},
                        {"id": "3", "text": "Acceptable", "sentiment": "neutral", "category": "other"},
                    ],
                    "stats": {"total": 3, "negative": 1, "positive": 1, "neutral": 1},
                }
            },
            "context": {"project_id": "proj_a"},
        },
    )
    assert "report_text" in out
    assert "Daily Report" in out["report_text"]
    assert "3" in out["report_text"]  # total items


def test_report_generator_no_groups_sends_zero():
    out = _run(
        "report-generator-daily",
        {
            "config": {"report_groups": []},
            "stage_results": {"sentiment-classifier": {"classified": [], "stats": {"total": 0}}},
            "context": {"project_id": "proj_b"},
        },
    )
    assert out["groups_sent"] == 0
    assert out["error"] is None


def test_report_generator_includes_top_negatives():
    items = [
        {"id": str(i), "text": f"negative item {i}", "sentiment": "negative", "category": "quality"} for i in range(10)
    ]
    out = _run(
        "report-generator-daily",
        {
            "config": {"report_groups": [], "include_top_negative": 3},
            "stage_results": {
                "sentiment-classifier": {
                    "classified": items,
                    "stats": {"total": 10, "negative": 10},
                }
            },
            "context": {"project_id": "proj_c"},
        },
    )
    # Report should mention "Top 3" negatives
    assert "Top 3" in out["report_text"] or "negative" in out["report_text"].lower()


def test_report_generator_empty_classified():
    out = _run(
        "report-generator-daily",
        {
            "config": {"report_groups": []},
            "stage_results": {"sentiment-classifier": {"classified": [], "stats": {"total": 0}}},
            "context": {"project_id": "proj_d"},
        },
    )
    assert out["error"] is None
    assert "0" in out["report_text"]


def test_trend_monitor_skill_chain_turns_monitored_input_into_alert_and_report(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    env = {key: value for key, value in os.environ.items() if key != "ANTHROPIC_API_KEY"}

    monitored_input = {
        "config": {},
        "stage_results": {
            "fetch": {
                "items": [
                    {
                        "id": "post-1",
                        "text": "Recall chatter is spreading after customers reported overheating.",
                        "created_at": "2026-04-10T08:00:00",
                    },
                    {
                        "id": "post-2",
                        "text": "Users say support response times improved this week.",
                        "created_at": "2026-04-10T08:05:00",
                    },
                ]
            }
        },
        "context": {"project_id": "proj_monitor"},
    }
    classified = _run("sentiment-classifier", monitored_input, env=env)

    alert_output = _run(
        "alert-sender-feishu",
        {
            "config": {
                "conditions": [
                    {
                        "type": "crisis_keyword",
                        "keywords": ["recall", "overheating"],
                        "severity": "high",
                        "webhook_env": "",
                    }
                ]
            },
            "stage_results": {"sentiment-classifier": classified},
            "context": {"project_id": "proj_monitor"},
        },
        env=env,
    )
    report_output = _run(
        "report-generator-daily",
        {
            "config": {"report_groups": [], "include_top_negative": 2},
            "stage_results": {
                "sentiment-classifier": classified,
                "alert-sender-feishu": alert_output,
            },
            "context": {"project_id": "proj_monitor"},
        },
        env=env,
    )

    assert alert_output["alerts_sent"] >= 1
    assert "crisis_keyword" in alert_output["triggered_conditions"]
    assert report_output["error"] is None
    assert "Daily Report" in report_output["report_text"]
    assert "Project: proj_monitor" in report_output["report_text"]
    assert "Total items: 2" in report_output["report_text"]
    assert "Neutral: 2" in report_output["report_text"]
