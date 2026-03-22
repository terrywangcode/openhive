"""Tests for plugin base classes — ChangeProposal and ABC contracts."""

import pytest

from hive.plugins.base import ChangeProposal, DeploymentPlugin, EvolutionPlugin, NotificationPlugin


def test_change_proposal_defaults():
    proposal = ChangeProposal(
        change_type="prompt_update",
        description="Improve classification accuracy",
        diff_content="- old prompt\n+ new prompt",
        risk_level="low",
        auto_apply=False,
    )
    assert proposal.change_type == "prompt_update"
    assert proposal.risk_level == "low"
    assert proposal.auto_apply is False
    assert proposal.metadata == {}


def test_change_proposal_with_metadata():
    proposal = ChangeProposal(
        change_type="config_update",
        description="Raise threshold",
        diff_content="threshold: 0.7 → 0.8",
        risk_level="medium",
        auto_apply=True,
        metadata={"affected_groups": ["oc_group_001"]},
    )
    assert proposal.metadata["affected_groups"] == ["oc_group_001"]


def test_evolution_plugin_is_abstract():
    """Cannot instantiate EvolutionPlugin directly."""
    with pytest.raises(TypeError):
        EvolutionPlugin()  # type: ignore[abstract]


def test_deployment_plugin_is_abstract():
    with pytest.raises(TypeError):
        DeploymentPlugin()  # type: ignore[abstract]


def test_notification_plugin_is_abstract():
    with pytest.raises(TypeError):
        NotificationPlugin()  # type: ignore[abstract]


class _ConcreteNotification(NotificationPlugin):
    async def notify_pm(self, project_id, message, buttons=None):
        return "sent"

    async def send_to_group(self, group_id, message):
        pass


def test_concrete_notification_plugin_instantiates():
    plugin = _ConcreteNotification()
    assert plugin is not None


@pytest.mark.asyncio
async def test_concrete_notification_plugin_notify_pm():
    plugin = _ConcreteNotification()
    result = await plugin.notify_pm("proj", "hello")
    assert result == "sent"
