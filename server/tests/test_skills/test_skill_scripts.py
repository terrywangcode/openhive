"""Integration tests for skill scripts — run via subprocess to match production path."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

# Base path for skills
_SKILLS_ROOT = Path(__file__).parent.parent.parent / "skills"


def _run_script(skill_rel: str, input_data: dict) -> dict:
    """Run a skill script as a subprocess and return the parsed JSON output."""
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
    assert result.returncode == 0, f"Script failed: {result.stderr}"
    return json.loads(result.stdout.strip())


# ---------------------------------------------------------------------------
# pre-processor
# ---------------------------------------------------------------------------

def test_pre_processor_normalises_whitespace():
    out = _run_script("core/pre-processor", {"message": "  hello   world  "})
    assert out["normalised_message"] == "hello world"
    assert out["error"] is None


def test_pre_processor_strips_mentions():
    out = _run_script("core/pre-processor", {
        "message": "@Alice 今天多少条",
        "config": {"strip_mentions": True},
    })
    assert "@Alice" not in out["normalised_message"]
    assert "今天多少条" in out["normalised_message"]


def test_pre_processor_detects_chinese():
    out = _run_script("core/pre-processor", {"message": "今天的数据怎么样"})
    assert out["language"] == "zh"


def test_pre_processor_detects_english():
    out = _run_script("core/pre-processor", {"message": "How many items today?"})
    assert out["language"] == "en"


def test_pre_processor_truncates_long_message():
    long_msg = "x" * 3000
    out = _run_script("core/pre-processor", {
        "message": long_msg,
        "config": {"max_length": 100},
    })
    assert len(out["normalised_message"]) <= 100


# ---------------------------------------------------------------------------
# router
# ---------------------------------------------------------------------------

def test_router_selects_handler_from_intent():
    stage_results = {
        "intent-classifier-hybrid": {"intent": "query", "confidence": 0.9},
    }
    out = _run_script("core/router", {
        "message": "test",
        "config": {
            "installed_skills": [
                {"name": "intent-classifier-hybrid", "capabilities": ["routing.intent.classify"]},
                {"name": "data-query-basic", "capabilities": ["routing.handle.query"]},
                {"name": "feedback-detector-sentiment", "capabilities": ["routing.handle.feedback"]},
            ],
        },
        "stage_results": stage_results,
    })
    assert out["selected_handler"] == "data-query-basic"
    assert out["intent"] == "query"
    assert out["error"] is None


def test_router_unknown_intent_sets_skip():
    out = _run_script("core/router", {
        "message": "hello",
        "config": {
            "installed_skills": [
                {"name": "intent-classifier-hybrid", "capabilities": ["routing.intent.classify"]},
            ],
        },
        "stage_results": {"intent-classifier-hybrid": {"intent": "unknown"}},
    })
    assert out["selected_handler"] is None
    assert out["skip_response"] is True


def test_router_no_classifier_result_defaults_to_unknown():
    out = _run_script("core/router", {
        "message": "hi",
        "config": {},
        "stage_results": {},
    })
    assert out["intent"] == "unknown"
    assert "routing.intent.classify" in out["error"]


# ---------------------------------------------------------------------------
# post-processor
# ---------------------------------------------------------------------------

def test_post_processor_extracts_reply():
    out = _run_script("core/post-processor", {
        "message": "test",
        "stage_results": {
            "data-query-basic": {"reply": "共 45 条", "error": None},
        },
    })
    assert "45" in out["reply"]
    assert out["error"] is None


def test_post_processor_skip_response_when_router_says_skip():
    out = _run_script("core/post-processor", {
        "message": "test",
        "stage_results": {
            "router": {"skip_response": True},
        },
    })
    assert out["reply"] == ""
    assert out.get("skipped") is True


def test_post_processor_no_result_message_when_no_handler_output():
    out = _run_script("core/post-processor", {
        "message": "test",
        "config": {"no_result_message": "No data."},
        "stage_results": {},
    })
    assert out["reply"] == "No data."


def test_post_processor_truncates_long_reply():
    out = _run_script("core/post-processor", {
        "message": "test",
        "config": {"max_reply_length": 10},
        "stage_results": {"handler": {"reply": "x" * 100, "error": None}},
    })
    assert len(out["reply"]) <= 11  # 10 chars + ellipsis


# ---------------------------------------------------------------------------
# intent-classifier-hybrid
# ---------------------------------------------------------------------------

def test_intent_classifier_matches_by_rules():
    out = _run_script("classifiers/intent-classifier-hybrid", {
        "message": "今天多少条",
        "config": {
            "rules": {
                "query": ["多少", "几条", "统计"],
                "feedback": ["漏了", "错了"],
            },
            "llm_threshold": 0.99,  # set high so LLM is never called
        },
        "stage_results": {},
    })
    assert out["intent"] == "query"
    assert out["method"] == "rules"
    assert out["error"] is None


def test_intent_classifier_unknown_when_no_rule_matches():
    out = _run_script("classifiers/intent-classifier-hybrid", {
        "message": "好的谢谢",
        "config": {
            "rules": {"query": ["多少"], "feedback": ["漏了"]},
            "llm_threshold": 0.99,
        },
        "stage_results": {},
    })
    assert out["intent"] == "unknown"


def test_intent_classifier_uses_normalised_message_from_pre_processor():
    out = _run_script("classifiers/intent-classifier-hybrid", {
        "message": "raw message",
        "config": {
            "rules": {"query": ["normalised"]},
            "llm_threshold": 0.99,
        },
        "stage_results": {
            "pre-processor": {"normalised_message": "normalised message"},
        },
    })
    assert out["intent"] == "query"


# ---------------------------------------------------------------------------
# data-query-basic (no proxy — development placeholder)
# ---------------------------------------------------------------------------

def test_data_query_basic_without_proxy_returns_placeholder():
    out = _run_script("handlers/data-query-basic", {
        "message": "今天多少条",
        "config": {"proxy_url": ""},
        "stage_results": {
            "pre-processor": {"normalised_message": "今天多少条"},
        },
    })
    assert out["error"] is None
    assert out.get("query_type") is not None


def test_data_query_basic_infers_trend_query():
    out = _run_script("handlers/data-query-basic", {
        "message": "趋势怎么样",
        "config": {"proxy_url": ""},
        "stage_results": {
            "pre-processor": {"normalised_message": "趋势怎么样"},
        },
    })
    assert out["query_type"] == "trend"


# ---------------------------------------------------------------------------
# feedback-detector-sentiment (rule-based path, no LLM)
# ---------------------------------------------------------------------------

def test_feedback_detector_detects_miss():
    out = _run_script("detectors/feedback-detector-sentiment", {
        "message": "漏了几条负面",
        "config": {"model": "placeholder-no-llm"},
        "stage_results": {
            "pre-processor": {"normalised_message": "漏了几条负面"},
        },
    })
    # Rule-based detection should kick in before LLM
    assert out.get("feedback_type") is not None
    assert out["error"] is None
