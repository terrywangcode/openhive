"""Connector registry for resolving installed OpenHive connector implementations."""

from __future__ import annotations

from collections.abc import Callable

from hive.connectors.models import (
    BusinessActionConnector,
    ConnectorDescriptor,
    ConnectorFactoryContext,
)
from hive.connectors.source import SignalSourceConnector

ActionConnectorFactory = Callable[[ConnectorFactoryContext], BusinessActionConnector]
SourceConnectorFactory = Callable[[], SignalSourceConnector]


class ConnectorRegistryError(Exception):
    """Raised when a connector cannot be resolved safely."""


class ConnectorRegistry:
    """In-memory connector registry used by governance execution services."""

    def __init__(self) -> None:
        self._descriptors: dict[str, ConnectorDescriptor] = {}
        self._action_factories: dict[str, ActionConnectorFactory] = {}
        self._source_factories: dict[str, SourceConnectorFactory] = {}

    def register_action_connector(
        self,
        descriptor: ConnectorDescriptor,
        factory: ActionConnectorFactory,
    ) -> None:
        """Register an action or publish connector factory by descriptor."""
        if descriptor.connector_type not in {"action", "publish"}:
            raise ConnectorRegistryError(
                f"Connector {descriptor.connector_id!r} is not an action-capable connector."
            )
        if descriptor.connector_id in self._descriptors:
            raise ConnectorRegistryError(f"Connector {descriptor.connector_id!r} is already registered.")
        self._descriptors[descriptor.connector_id] = descriptor
        self._action_factories[descriptor.connector_id] = factory

    def register_source_connector(
        self,
        descriptor: ConnectorDescriptor,
        factory: SourceConnectorFactory,
    ) -> None:
        """Register a deterministic source connector factory by descriptor."""
        if descriptor.connector_type != "source":
            raise ConnectorRegistryError(f"Connector {descriptor.connector_id!r} is not a source connector.")
        if descriptor.connector_id in self._descriptors:
            raise ConnectorRegistryError(f"Connector {descriptor.connector_id!r} is already registered.")
        self._descriptors[descriptor.connector_id] = descriptor
        self._source_factories[descriptor.connector_id] = factory

    def list_descriptors(self) -> list[ConnectorDescriptor]:
        """Return registered connector descriptors sorted by connector id."""
        return [self._descriptors[key] for key in sorted(self._descriptors)]

    def get_descriptor(self, connector_id: str) -> ConnectorDescriptor:
        try:
            return self._descriptors[connector_id]
        except KeyError as exc:
            raise ConnectorRegistryError(f"Unknown connector {connector_id!r}.") from exc

    def create_action_connector(
        self,
        connector_id: str,
        context: ConnectorFactoryContext,
    ) -> BusinessActionConnector:
        descriptor = self.get_descriptor(connector_id)
        if descriptor.connector_type not in {"action", "publish"}:
            raise ConnectorRegistryError(f"Connector {connector_id!r} cannot execute business actions.")
        try:
            factory = self._action_factories[connector_id]
        except KeyError as exc:
            raise ConnectorRegistryError(f"Connector {connector_id!r} has no action factory.") from exc
        return factory(context)

    def create_source_connector(self, connector_id: str) -> SignalSourceConnector:
        descriptor = self.get_descriptor(connector_id)
        if descriptor.connector_type != "source":
            raise ConnectorRegistryError(f"Connector {connector_id!r} cannot normalize source signals.")
        try:
            factory = self._source_factories[connector_id]
        except KeyError as exc:
            raise ConnectorRegistryError(f"Connector {connector_id!r} has no source factory.") from exc
        return factory()
