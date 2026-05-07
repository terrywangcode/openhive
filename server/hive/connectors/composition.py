"""Default connector registry composition for built-in OpenHive connectors."""

from __future__ import annotations

from hive.connectors.feishu_base import FEISHU_BASE_RECORD_DESCRIPTOR, feishu_base_record_factory
from hive.connectors.feishu_message import FEISHU_MESSAGE_DESCRIPTOR, feishu_message_factory
from hive.connectors.feishu_source import (
    FEISHU_GROUP_MESSAGE_SOURCE_DESCRIPTOR,
    FeishuGroupMessageSourceConnector,
)
from hive.connectors.fixture_action import FIXTURE_EXTERNAL_ACTION_DESCRIPTOR, fixture_external_action_factory
from hive.connectors.fixture_publish import FIXTURE_PUBLISH_DESCRIPTOR, fixture_publish_factory
from hive.connectors.local_record import LOCAL_RECORD_DESCRIPTOR, LocalRecordConnector
from hive.connectors.registry import ConnectorRegistry
from hive.connectors.source import (
    FIXTURE_SOURCE_DESCRIPTOR,
    SCHEDULE_TRIGGER_SOURCE_DESCRIPTOR,
    FixtureSourceConnector,
    ScheduleTriggerSourceConnector,
)


def build_default_connector_registry() -> ConnectorRegistry:
    """Build a registry with built-in scenario-agnostic platform connectors."""
    registry = ConnectorRegistry()
    registry.register_source_connector(FEISHU_GROUP_MESSAGE_SOURCE_DESCRIPTOR, FeishuGroupMessageSourceConnector)
    registry.register_source_connector(FIXTURE_SOURCE_DESCRIPTOR, FixtureSourceConnector)
    registry.register_source_connector(SCHEDULE_TRIGGER_SOURCE_DESCRIPTOR, ScheduleTriggerSourceConnector)
    registry.register_action_connector(
        LOCAL_RECORD_DESCRIPTOR,
        lambda context: LocalRecordConnector(
            project_id=context.project_id,
            workspace=context.workspace,
            target_binding=context.target_binding,
        ),
    )
    registry.register_action_connector(FIXTURE_EXTERNAL_ACTION_DESCRIPTOR, fixture_external_action_factory)
    registry.register_action_connector(FIXTURE_PUBLISH_DESCRIPTOR, fixture_publish_factory)
    registry.register_action_connector(FEISHU_BASE_RECORD_DESCRIPTOR, feishu_base_record_factory)
    registry.register_action_connector(FEISHU_MESSAGE_DESCRIPTOR, feishu_message_factory)
    return registry
