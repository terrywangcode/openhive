"""Feishu-shaped simulator facade used by OpenHive connector and E2E tests."""

from __future__ import annotations

from tests.simulators.external_system_simulator import StatefulExternalSystemSimulator


def build_feishu_simulator(*, signing_secret: str = "feishu-test-secret") -> StatefulExternalSystemSimulator:
    return StatefulExternalSystemSimulator(connector_id="feishu.task", signing_secret=signing_secret)
