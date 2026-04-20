"""Additional skill script tests — untested branches in core and handler scripts."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

_SKILLS_ROOT = Path(__file__).parent.parent.parent / "skills"


def _run(skill_rel: str, input_data: dict) -> dict:
    script = _SKILLS_ROOT / skill_rel / "scripts" / "run.py"
    if not script.exists():
        pytest.skip(f"Script not found: {script}")
    result = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(input_data),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, f"Script failed:\n{result.stderr}"
    return json.loads(result.stdout.strip())


# ---------------------------------------------------------------------------
# pre-processor — mention-stripping disabled
# ---------------------------------------------------------------------------

def test_pre_processor_keeps_mentions_when_disabled():
    out = _run("core/pre-processor", {
        "message": "@Alice hello",
        "config": {"strip_mentions": False},
    })
    assert "@Alice" in out["normalised_message"]


def test_pre_processor_handles_empty_message():
    out = _run("core/pre-processor", {"message": ""})
    assert out["normalised_message"] == ""
    assert out["error"] is None


def test_pre_processor_preserves_original_message():
    out = _run("core/pre-processor", {"message": "@Bob  test  message  "})
    assert out["original_message"] == "@Bob  test  message  "


# ---------------------------------------------------------------------------
# router — handler map with feedback intent
# ---------------------------------------------------------------------------

def test_router_routes_feedback_to_detector():
    out = _run("core/router", {
        "message": "test",
        "config": {
            "installed_skills": [
                {"name": "intent-classifier-hybrid", "capabilities": ["routing.intent.classify"]},
                {"name": "feedback-detector-sentiment", "capabilities": ["routing.handle.feedback"]},
            ],
        },
        "stage_results": {
            "intent-classifier-hybrid": {"intent": "feedback", "confidence": 0.9},
        },
    })
    assert out["selected_handler"] == "feedback-detector-sentiment"
    assert out["skip_response"] is False


def test_router_skip_response_false_when_handler_exists():
    out = _run("core/router", {
        "message": "test",
        "config": {
            "intent_skill": "clf",
            "handler_map": {"query": "data-query-basic"},
        },
        "stage_results": {"clf": {"intent": "query"}},
    })
    assert out["skip_response"] is False


def test_router_handles_blocked_intent():
    out = _run("core/router", {
        "message": "test",
        "config": {
            "intent_skill": "clf",
            "handler_map": {"blocked": None, "query": "data-query-basic"},
        },
        "stage_results": {"clf": {"intent": "blocked"}},
    })
    assert out["selected_handler"] is None
    assert out["skip_response"] is True


def test_router_returns_error_when_handler_capability_is_missing():
    out = _run("core/router", {
        "message": "test",
        "config": {
            "installed_skills": [
                {"name": "intent-classifier-hybrid", "capabilities": ["routing.intent.classify"]},
            ],
        },
        "stage_results": {
            "intent-classifier-hybrid": {"intent": "feedback", "confidence": 0.9},
        },
    })
    assert out["selected_handler"] is None
    assert "routing.handle.feedback" in out["error"]


# ---------------------------------------------------------------------------
# post-processor — multiple steps, errors only, truncation
# ---------------------------------------------------------------------------

def test_post_processor_skips_error_steps_and_uses_valid_reply():
    out = _run("core/post-processor", {
        "message": "test",
        "stage_results": {
            "step1": {"error": "failed"},
            "step2": {"reply": "valid reply", "error": None},
        },
    })
    assert "valid reply" in out["reply"]


def test_post_processor_uses_result_key_when_no_reply_key():
    out = _run("core/post-processor", {
        "message": "test",
        "stage_results": {
            "handler": {"result": "result value", "error": None},
        },
    })
    assert "result value" in out["reply"]


def test_post_processor_handles_all_error_steps():
    out = _run("core/post-processor", {
        "message": "test",
        "config": {"no_result_message": "Nothing found."},
        "stage_results": {
            "step1": {"error": "error 1"},
            "step2": {"error": "error 2"},
        },
    })
    assert out["reply"] == "Nothing found."


# ---------------------------------------------------------------------------
# intent-classifier — multiple matching intents (highest score wins)
# ---------------------------------------------------------------------------

def test_intent_classifier_highest_match_count_wins():
    out = _run("classifiers/intent-classifier-hybrid", {
        "message": "统计数据多少条",
        "config": {
            "rules": {
                "query": ["多少", "统计", "数据", "条"],   # 4 matches
                "feedback": ["漏了", "错了"],               # 0 matches
            },
            "llm_threshold": 0.99,
        },
        "stage_results": {},
    })
    assert out["intent"] == "query"
    assert out["method"] == "rules"


def test_intent_classifier_returns_unknown_with_empty_rules():
    out = _run("classifiers/intent-classifier-hybrid", {
        "message": "some message",
        "config": {"rules": {}, "llm_threshold": 0.99},
        "stage_results": {},
    })
    assert out["intent"] == "unknown"


# ---------------------------------------------------------------------------
# feedback-detector — false_positive and praise rules
# ---------------------------------------------------------------------------

def test_feedback_detector_detects_false_positive():
    out = _run("detectors/feedback-detector-sentiment", {
        "message": "误判了，这条不应该标负面",
        "config": {"model": "placeholder"},
        "stage_results": {
            "pre-processor": {"normalised_message": "误判了，这条不应该标负面"},
        },
    })
    assert out["feedback_type"] == "false_positive"
    assert out["error"] is None


def test_feedback_detector_detects_praise():
    out = _run("detectors/feedback-detector-sentiment", {
        "message": "很准，很厉害",
        "config": {"model": "placeholder"},
        "stage_results": {
            "pre-processor": {"normalised_message": "很准，很厉害"},
        },
    })
    assert out["feedback_type"] == "praise"
    assert out["error"] is None


def test_feedback_detector_default_to_other():
    out = _run("detectors/feedback-detector-sentiment", {
        "message": "random message about something else",
        "config": {"model": "placeholder"},
        "stage_results": {
            "pre-processor": {"normalised_message": "random message about something else"},
        },
    })
    assert out.get("feedback_type") is not None
    assert out["error"] is None


# ---------------------------------------------------------------------------
# data-query-basic — top_negative and trend formatting
# ---------------------------------------------------------------------------

def test_data_query_top_negative_inferred():
    out = _run("handlers/data-query-basic", {
        "message": "最高的几条",
        "config": {"proxy_url": ""},
        "stage_results": {"pre-processor": {"normalised_message": "最高的几条"}},
    })
    assert out["query_type"] == "top_negative"
    assert out["error"] is None


def test_data_query_trend_inferred():
    out = _run("handlers/data-query-basic", {
        "message": "走势怎么样",
        "config": {"proxy_url": ""},
        "stage_results": {"pre-processor": {"normalised_message": "走势怎么样"}},
    })
    assert out["query_type"] == "trend"
    assert out["error"] is None


def test_data_query_uses_pre_processor_output():
    """data-query-basic should use normalised_message from pre-processor stage."""
    out = _run("handlers/data-query-basic", {
        "message": "raw @mention 统计",
        "config": {"proxy_url": ""},
        "stage_results": {"pre-processor": {"normalised_message": "统计"}},
    })
    # "统计" matches the query rule
    assert out["query_type"] == "sentiment_count"
