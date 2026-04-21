"""Integration tests for remaining builtin skill scripts via subprocess."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

_SKILLS_ROOT = Path(__file__).parent.parent.parent / "skills"


def _run_script(skill_rel: str, input_data: dict) -> dict:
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


def test_pre_processor_normalises_whitespace():
    out = _run_script("core/pre-processor", {"message": "  hello   world  "})
    assert out["normalised_message"] == "hello world"
    assert out["error"] is None


def test_pre_processor_strips_mentions():
    out = _run_script(
        "core/pre-processor",
        {
            "message": "@Alice 今天多少条",
            "config": {"strip_mentions": True},
        },
    )
    assert "@Alice" not in out["normalised_message"]
    assert "今天多少条" in out["normalised_message"]


def test_intent_classifier_detects_query_from_rules():
    out = _run_script(
        "classifiers/intent-classifier-hybrid",
        {
            "message": "统计数据多少条",
            "config": {
                "rules": {
                    "query": ["多少", "统计", "数据", "条"],
                    "feedback": ["漏了", "错了"],
                },
                "llm_threshold": 0.99,
            },
            "stage_results": {},
        },
    )
    assert out["intent"] == "query"
    assert out["method"] == "rules"


def test_router_selects_handler_from_capability_config():
    out = _run_script(
        "core/router",
        {
            "message": "test",
            "config": {
                "installed_skills": [
                    {"name": "intent-classifier-hybrid", "capabilities": ["routing.intent.classify"]},
                    {"name": "data-query-basic", "capabilities": ["routing.handle.query"]},
                    {"name": "workflow-review-handler", "capabilities": ["routing.handle.feedback"]},
                ],
            },
            "stage_results": {"intent-classifier-hybrid": {"intent": "query", "confidence": 0.9}},
        },
    )
    assert out["selected_handler"] == "data-query-basic"
    assert out["intent"] == "query"
    assert out["error"] is None


def test_router_unknown_intent_sets_skip():
    out = _run_script(
        "core/router",
        {
            "message": "hello",
            "config": {
                "installed_skills": [
                    {"name": "intent-classifier-hybrid", "capabilities": ["routing.intent.classify"]},
                ],
            },
            "stage_results": {"intent-classifier-hybrid": {"intent": "unknown"}},
        },
    )
    assert out["selected_handler"] is None
    assert out["skip_response"] is True


def test_post_processor_extracts_reply():
    out = _run_script(
        "core/post-processor",
        {
            "message": "test",
            "stage_results": {
                "data-query-basic": {"reply": "共 45 条", "error": None},
            },
        },
    )
    assert "45" in out["reply"]
    assert out["error"] is None


def test_post_processor_skip_response_when_router_says_skip():
    out = _run_script(
        "core/post-processor",
        {
            "message": "test",
            "stage_results": {
                "router": {"skip_response": True},
            },
        },
    )
    assert out["reply"] == ""
    assert out.get("skipped") is True


def test_data_query_basic_infers_signal_count_from_preprocessor_output():
    out = _run_script(
        "handlers/data-query-basic",
        {
            "message": "raw @mention 统计",
            "config": {"proxy_url": ""},
            "stage_results": {"pre-processor": {"normalised_message": "统计"}},
        },
    )
    assert out["query_type"] == "signal_count"
    assert out["error"] is None
