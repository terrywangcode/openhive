"""Additional subprocess tests for remaining builtin skill scripts."""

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


def test_pre_processor_keeps_mentions_when_disabled():
    out = _run("core/pre-processor", {"message": "@Alice hello", "config": {"strip_mentions": False}})
    assert "@Alice" in out["normalised_message"]


def test_pre_processor_handles_empty_message():
    out = _run("core/pre-processor", {"message": ""})
    assert out["normalised_message"] == ""
    assert out["error"] is None


def test_router_routes_feedback_to_configured_handler():
    out = _run(
        "core/router",
        {
            "message": "test",
            "config": {
                "installed_skills": [
                    {"name": "intent-classifier-hybrid", "capabilities": ["routing.intent.classify"]},
                    {"name": "workflow-review-handler", "capabilities": ["routing.handle.feedback"]},
                ],
            },
            "stage_results": {"intent-classifier-hybrid": {"intent": "feedback", "confidence": 0.9}},
        },
    )
    assert out["selected_handler"] == "workflow-review-handler"
    assert out["skip_response"] is False


def test_router_returns_error_when_feedback_handler_capability_is_missing():
    out = _run(
        "core/router",
        {
            "message": "test",
            "config": {
                "installed_skills": [
                    {"name": "intent-classifier-hybrid", "capabilities": ["routing.intent.classify"]},
                ],
            },
            "stage_results": {"intent-classifier-hybrid": {"intent": "feedback", "confidence": 0.9}},
        },
    )
    assert out["selected_handler"] is None
    assert "routing.handle.feedback" in out["error"]


def test_post_processor_uses_result_key_when_no_reply_key():
    out = _run(
        "core/post-processor",
        {
            "message": "test",
            "stage_results": {"handler": {"result": "result value", "error": None}},
        },
    )
    assert "result value" in out["reply"]


def test_post_processor_handles_all_error_steps():
    out = _run(
        "core/post-processor",
        {
            "message": "test",
            "config": {"no_result_message": "Nothing found."},
            "stage_results": {
                "step1": {"error": "error 1"},
                "step2": {"error": "error 2"},
            },
        },
    )
    assert out["reply"] == "Nothing found."


def test_data_query_top_items_inferred():
    out = _run(
        "handlers/data-query-basic",
        {
            "message": "最高的几条",
            "config": {"proxy_url": ""},
            "stage_results": {"pre-processor": {"normalised_message": "最高的几条"}},
        },
    )
    assert out["query_type"] == "top_items"
    assert out["error"] is None


def test_data_query_trend_inferred():
    out = _run(
        "handlers/data-query-basic",
        {
            "message": "走势怎么样",
            "config": {"proxy_url": ""},
            "stage_results": {"pre-processor": {"normalised_message": "走势怎么样"}},
        },
    )
    assert out["query_type"] == "trend"
    assert out["error"] is None
