"""Tests for TemplateService — load_templates, apply_template. Reproduces #50."""

from pathlib import Path

import pytest
import yaml

from hive.errors import NotFoundError


def _write_template(root: Path, name: str, data: dict) -> None:
    (root / f"{name}.yaml").write_text(yaml.dump(data, allow_unicode=True), encoding="utf-8")


# ---------------------------------------------------------------------------
# load_templates
# ---------------------------------------------------------------------------

def test_load_templates_discovers_yaml_files(tmp_path):
    """load_templates() returns one TemplateConfig per YAML file found."""
    from hive.gateway.template_service import load_templates

    _write_template(tmp_path, "sentiment-monitoring", {
        "template": {
            "name": "Sentiment Monitoring",
            "description": "Brand sentiment pipeline",
            "default_skills": ["intent-classifier-hybrid"],
            "default_schedules": {"daily_report": {"cron": "0 9 * * *"}},
        }
    })
    _write_template(tmp_path, "custom-other", {
        "template": {
            "name": "Other Template",
            "description": "Another template",
        }
    })

    templates = load_templates(tmp_path)
    assert "sentiment-monitoring" in templates
    assert "custom-other" in templates


def test_load_templates_empty_dir_returns_empty(tmp_path):
    """load_templates() returns empty dict for an empty directory."""
    from hive.gateway.template_service import load_templates

    assert load_templates(tmp_path) == {}


def test_load_templates_parses_fields(tmp_path):
    """load_templates() correctly populates TemplateConfig fields."""
    from hive.gateway.template_service import load_templates

    _write_template(tmp_path, "test-tmpl", {
        "template": {
            "name": "Test Template",
            "description": "Test desc",
            "keeper_identity": {"vibe": "professional"},
            "default_skills": ["skill-a", "skill-b"],
            "default_schedules": {
                "daily_report": {"cron": "0 9 * * *"},
            },
            "pipeline_steps": ["step-a", "step-b"],
        }
    })

    templates = load_templates(tmp_path)
    t = templates["test-tmpl"]
    assert t.name == "Test Template"
    assert t.description == "Test desc"
    assert t.keeper_identity == {"vibe": "professional"}
    assert t.default_skills == ["skill-a", "skill-b"]
    assert "daily_report" in t.default_schedules
    assert t.pipeline_steps == ["step-a", "step-b"]


# ---------------------------------------------------------------------------
# apply_template
# ---------------------------------------------------------------------------

def test_apply_template_merges_skills(tmp_path):
    """apply_template() adds default_skills into the project config."""
    from hive.gateway.template_service import TemplateConfig, apply_template

    tmpl = TemplateConfig(
        name="Sentiment Monitoring",
        description="test",
        default_skills=["intent-classifier-hybrid", "feedback-detector-sentiment"],
    )
    base = {"project": {"id": "proj1"}, "business_config": {}}
    result = apply_template(base, tmpl)

    assert result["default_skills"] == tmpl.default_skills


def test_apply_template_merges_schedules(tmp_path):
    """apply_template() merges default_schedules into schedules section."""
    from hive.gateway.template_service import TemplateConfig, apply_template

    tmpl = TemplateConfig(
        name="Sentiment Monitoring",
        description="test",
        default_schedules={"daily_report": {"cron": "0 9 * * *"}},
    )
    base = {"schedules": {"heartbeat": {"cron": "0 * * * *"}}}
    result = apply_template(base, tmpl)

    assert "daily_report" in result["schedules"]
    assert result["schedules"]["heartbeat"]["cron"] == "0 * * * *"  # existing preserved


def test_apply_template_does_not_overwrite_existing_keys(tmp_path):
    """apply_template() never overwrites keys already in base config."""
    from hive.gateway.template_service import TemplateConfig, apply_template

    tmpl = TemplateConfig(
        name="Test",
        description="test",
        keeper_identity={"vibe": "template-vibe"},
    )
    base = {"keeper_identity": {"vibe": "custom-vibe"}}
    result = apply_template(base, tmpl)

    assert result["keeper_identity"]["vibe"] == "custom-vibe"  # not overwritten


def test_apply_template_none_skips_application(tmp_path):
    """apply_template() with template=None returns base config unchanged."""
    from hive.gateway.template_service import apply_template

    base = {"project": {"id": "proj1"}}
    result = apply_template(base, None)
    assert result == base
