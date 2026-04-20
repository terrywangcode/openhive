"""SentimentEvolutionPlugin — analyse feedback and propose system improvements.

Business-layer plugin: MAY reference domain terms (sentiment, false_positive, etc.)
This is intentional — evolution logic is scenario-specific.

Feedback loop:
  1. Keeper is woken by scheduler with "process feedback queue" prompt.
  2. Keeper calls query_data tool → fetches unprocessed feedback.
  3. Keeper calls EvolutionPlugin.on_feedback_event() → gets ChangeProposal list.
  4. Keeper presents proposals to PM via notify_pm + approve_change tool.
  5. PM approves → Keeper applies change → git commit.
"""

from __future__ import annotations

from typing import Any

import structlog

from hive.plugins.base import ChangeProposal, EvolutionPlugin

logger = structlog.get_logger("hive.plugins.evolution.sentiment")

# Thresholds that trigger proposals
_MISS_THRESHOLD = 3          # 3+ miss reports → consider tightening classifier
_FP_THRESHOLD = 3            # 3+ false-positive reports → consider loosening classifier
_AUTO_APPLY_RISK = "low"     # only auto-apply low-risk changes


class SentimentEvolutionPlugin(EvolutionPlugin):
    """Analyse sentiment-monitoring feedback and propose classifier adjustments."""

    def __init__(self, llm_client=None):
        self._llm = llm_client  # optional: used for richer analysis in Phase 2

    async def on_feedback_event(
        self,
        project_id: str,
        feedbacks: list[dict],
    ) -> list[ChangeProposal]:
        """Analyse a batch of feedback records and return improvement proposals.

        Args:
            project_id: Scope for the proposals.
            feedbacks: List of feedback_queue row dicts.

        Returns:
            List of ChangeProposal (may be empty if no actionable patterns found).
        """
        if not feedbacks:
            return []

        proposals: list[ChangeProposal] = []

        miss_count, fp_count, praise_count = _count_feedback_types(feedbacks)

        # Pattern 1: many miss reports → propose tightening rules
        if miss_count >= _MISS_THRESHOLD:
            proposals.append(ChangeProposal(
                change_type="config_update",
                description=(
                    f"High miss rate detected: {miss_count} miss reports in this batch. "
                    "Propose lowering confidence threshold to capture more items."
                ),
                diff_content=_format_miss_diff(feedbacks, miss_count),
                risk_level="low",
                auto_apply=False,
                metadata={
                    "project_id": project_id,
                    "trigger": "miss_reports",
                    "count": miss_count,
                    "application": {
                        "type": "config_update",
                        "key_path": "business_config.classification.confidence_threshold",
                        "delta": -0.05,
                        "minimum": 0.0,
                        "maximum": 1.0,
                    },
                    "sample_feedback": [
                        f.get("raw_content", "")[:100] for f in feedbacks
                        if f.get("feedback_type") == "miss"
                    ][:3],
                },
            ))

        # Pattern 2: many false positives → propose loosening rules
        if fp_count >= _FP_THRESHOLD:
            proposals.append(ChangeProposal(
                change_type="config_update",
                description=(
                    f"High false-positive rate: {fp_count} FP reports. "
                    "Propose raising confidence threshold to reduce noise."
                ),
                diff_content=_format_fp_diff(feedbacks, fp_count),
                risk_level="low",
                auto_apply=False,
                metadata={
                    "project_id": project_id,
                    "trigger": "false_positives",
                    "count": fp_count,
                    "application": {
                        "type": "config_update",
                        "key_path": "business_config.classification.confidence_threshold",
                        "delta": 0.05,
                        "minimum": 0.0,
                        "maximum": 1.0,
                    },
                    "sample_feedback": [
                        f.get("raw_content", "")[:100] for f in feedbacks
                        if f.get("feedback_type") == "false_positive"
                    ][:3],
                },
            ))

        # Pattern 3: high-severity items → immediate notification (no config change)
        high_severity = [f for f in feedbacks if f.get("severity") == "high"]
        if high_severity:
            proposals.append(ChangeProposal(
                change_type="prompt_update",
                description=(
                    f"{len(high_severity)} high-severity feedback items require attention. "
                    "Review and update classification prompts if needed."
                ),
                diff_content="\n".join(
                    f"- {f.get('raw_content','')[:100]}" for f in high_severity[:5]
                ),
                risk_level="high",
                auto_apply=False,
                metadata={
                    "project_id": project_id,
                    "trigger": "high_severity",
                    "count": len(high_severity),
                    "application": {
                        "type": "prompt_update",
                        "path": "HEARTBEAT.md",
                        "mode": "append",
                        "content": (
                            "\n## Governance follow-up\n"
                            f"- Review {len(high_severity)} high-severity feedback item(s) before the next heartbeat.\n"
                        ),
                    },
                },
            ))

        logger.info(
            "evolution.proposals_generated",
            project_id=project_id,
            feedback_count=len(feedbacks),
            proposal_count=len(proposals),
        )
        return proposals

    async def run_shadow_test(
        self, project_id: str, proposal: ChangeProposal
    ) -> dict[str, Any]:
        """Validate a proposal with a lightweight shadow test.

        MVP: simple heuristic check (no real A/B test infrastructure yet).
        Phase 2: run proposal against a held-out labelled dataset.
        """
        # For MVP: auto-pass low-risk config updates
        if proposal.risk_level == "low" and proposal.change_type == "config_update":
            return {
                "passed": True,
                "report": "Shadow test passed (low-risk config update, auto-approved in MVP).",
                "confidence": 0.8,
            }

        return {
            "passed": False,
            "report": (
                f"Shadow test not implemented for risk_level={proposal.risk_level!r} "
                f"change_type={proposal.change_type!r}. Manual review required."
            ),
            "confidence": 0.0,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _count_feedback_types(feedbacks: list[dict]) -> tuple[int, int, int]:
    miss = sum(1 for f in feedbacks if f.get("feedback_type") == "miss")
    fp = sum(1 for f in feedbacks if f.get("feedback_type") == "false_positive")
    praise = sum(1 for f in feedbacks if f.get("feedback_type") == "praise")
    return miss, fp, praise


def _format_miss_diff(feedbacks: list[dict], count: int) -> str:
    samples = [
        f.get("raw_content", "")[:80]
        for f in feedbacks if f.get("feedback_type") == "miss"
    ][:3]
    return (
        f"# Miss Report Analysis\n\n"
        f"Count: {count}\n\n"
        f"Sample missed items:\n"
        + "\n".join(f"- {s}" for s in samples)
        + "\n\nSuggested change: lower confidence_threshold by 0.05 in classification config."
    )


def _format_fp_diff(feedbacks: list[dict], count: int) -> str:
    samples = [
        f.get("raw_content", "")[:80]
        for f in feedbacks if f.get("feedback_type") == "false_positive"
    ][:3]
    return (
        f"# False Positive Analysis\n\n"
        f"Count: {count}\n\n"
        f"Sample false positives:\n"
        + "\n".join(f"- {s}" for s in samples)
        + "\n\nSuggested change: raise confidence_threshold by 0.05 in classification config."
    )
