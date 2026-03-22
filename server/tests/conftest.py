"""Shared test fixtures."""

import pytest


@pytest.fixture
def sample_project_id():
    return "test_project"


@pytest.fixture
def sample_group_id():
    return "oc_feishu_test_001"
