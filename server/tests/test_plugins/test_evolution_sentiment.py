"""Tests for SentimentEvolutionPlugin — feedback analysis and proposal generation."""

import pytest

from hive.plugins.evolution.sentiment import SentimentEvolutionPlugin, _count_feedback_types


def _feedback(fb_type: str, severity: str = "medium", content: str = "test feedback") -> dict:
    return {
        "feedback_type": fb_type,
        "severity": severity,
        "raw_content": content,
    }


# ---------------------------------------------------------------------------
# _count_feedback_types helper
# ---------------------------------------------------------------------------

def test_count_feedback_types_basic():
    feedbacks = [
        _feedback("miss"),
        _feedback("miss"),
        _feedback("false_positive"),
        _feedback("praise"),
    ]
    miss, fp, praise = _count_feedback_types(feedbacks)
    assert miss == 2
    assert fp == 1
    assert praise == 1


def test_count_feedback_types_empty():
    miss, fp, praise = _count_feedback_types([])
    assert miss == fp == praise == 0


# ---------------------------------------------------------------------------
# on_feedback_event
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_returns_empty_for_no_feedback():
    plugin = SentimentEvolutionPlugin()
    proposals = await plugin.on_feedback_event("proj_a", [])
    assert proposals == []


@pytest.mark.asyncio
async def test_generates_miss_proposal_at_threshold():
    plugin = SentimentEvolutionPlugin()
    feedbacks = [_feedback("miss")] * 3  # at threshold

    proposals = await plugin.on_feedback_event("proj_a", feedbacks)
    assert any(p.change_type == "config_update" and "miss" in p.description.lower() for p in proposals)


@pytest.mark.asyncio
async def test_no_miss_proposal_below_threshold():
    plugin = SentimentEvolutionPlugin()
    feedbacks = [_feedback("miss")] * 2  # below threshold of 3

    proposals = await plugin.on_feedback_event("proj_a", feedbacks)
    miss_proposals = [p for p in proposals if "miss" in p.description.lower()]
    assert len(miss_proposals) == 0


@pytest.mark.asyncio
async def test_generates_fp_proposal_at_threshold():
    plugin = SentimentEvolutionPlugin()
    feedbacks = [_feedback("false_positive")] * 3

    proposals = await plugin.on_feedback_event("proj_a", feedbacks)
    assert any("false" in p.description.lower() or "fp" in p.description.lower() for p in proposals)


@pytest.mark.asyncio
async def test_generates_high_severity_proposal():
    plugin = SentimentEvolutionPlugin()
    feedbacks = [_feedback("miss", severity="high", content="critical miss")]

    proposals = await plugin.on_feedback_event("proj_a", feedbacks)
    high_risk = [p for p in proposals if p.risk_level == "high"]
    assert len(high_risk) == 1
    assert high_risk[0].auto_apply is False


@pytest.mark.asyncio
async def test_proposal_metadata_contains_project_id():
    plugin = SentimentEvolutionPlugin()
    feedbacks = [_feedback("miss")] * 5

    proposals = await plugin.on_feedback_event("my_project", feedbacks)
    for p in proposals:
        assert p.metadata.get("project_id") == "my_project"
        assert isinstance(p.metadata.get("application"), dict)
        assert p.metadata["application"].get("type") == p.change_type


@pytest.mark.asyncio
async def test_all_proposals_have_auto_apply_false():
    """No proposals should be auto-applied without PM review."""
    plugin = SentimentEvolutionPlugin()
    feedbacks = (
        [_feedback("miss")] * 5
        + [_feedback("false_positive")] * 5
        + [_feedback("praise", severity="high")]
    )
    proposals = await plugin.on_feedback_event("proj", feedbacks)
    assert all(p.auto_apply is False for p in proposals)


# ---------------------------------------------------------------------------
# run_shadow_test
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_shadow_test_passes_for_low_risk_config():
    from hive.plugins.base import ChangeProposal
    plugin = SentimentEvolutionPlugin()
    proposal = ChangeProposal(
        change_type="config_update",
        description="Lower threshold",
        diff_content="threshold: 0.7 → 0.65",
        risk_level="low",
        auto_apply=False,
    )
    result = await plugin.run_shadow_test("proj", proposal)
    assert result["passed"] is True


@pytest.mark.asyncio
async def test_shadow_test_fails_for_high_risk():
    from hive.plugins.base import ChangeProposal
    plugin = SentimentEvolutionPlugin()
    proposal = ChangeProposal(
        change_type="prompt_update",
        description="Major prompt rewrite",
        diff_content="- old prompt\n+ new prompt",
        risk_level="high",
        auto_apply=False,
    )
    result = await plugin.run_shadow_test("proj", proposal)
    assert result["passed"] is False
