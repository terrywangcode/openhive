"""Regression tests for skill subprocess environment hardening."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from hive.skills.pipeline import SkillPipeline
from hive.skills.registry import SkillMeta, SkillRegistry

_SENTINEL_ENV = {
    "OPENAI_API_KEY": "sentinel-openai-key",
    "DATABASE_URL": "postgres://sentinel-db-url",
    "DASHBOARD_SESSION_SECRET": "sentinel-dashboard-secret",
    "HIVE_INTERNAL_SECRET": "sentinel-internal-secret",
    "FEISHU_APP_SECRET": "sentinel-feishu-secret",
    "AWS_SECRET_ACCESS_KEY": "sentinel-aws-secret",
    "HIVE_TASK_RELAY_TOKEN": "sentinel-task-token",
    "OPENAI_BASE_URL": "https://sentinel-provider.invalid",
}


def _write_env_probe_skill(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "import json, os, sys\n"
        "json.loads(sys.stdin.read() or '{}')\n"
        f"sentinel_names = {list(_SENTINEL_ENV)!r}\n"
        f"sentinel_values = {list(_SENTINEL_ENV.values())!r}\n"
        "env_blob = json.dumps(dict(os.environ), sort_keys=True)\n"
        "print(json.dumps({\n"
        "    'result': {\n"
        "        'present_secret_names': [name for name in sentinel_names if name in os.environ],\n"
        "        'leaked_sentinel_values': [value for value in sentinel_values if value in env_blob],\n"
        "        'path_present': bool(os.environ.get('PATH')),\n"
        "    },\n"
        "    'error': None,\n"
        "}))\n",
        encoding="utf-8",
    )


def _meta(script_path: Path) -> SkillMeta:
    return SkillMeta(
        name="env-probe",
        version="1.0.0",
        description="probe env",
        skill_type="handler",
        script_path=script_path,
        network_access=True,
    )


@pytest.mark.asyncio
async def test_skill_subprocess_does_not_inherit_parent_secret_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for key, value in _SENTINEL_ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("SAFE_PARENT_FLAG", "not inherited by skills")

    script = tmp_path / "skills" / "env_probe" / "run.py"
    _write_env_probe_skill(script)
    registry = MagicMock(spec=SkillRegistry)
    registry.get.return_value = _meta(script)

    events: list[tuple[str, dict[str, object]]] = []

    async def sink(event_type: str, payload: dict[str, object]) -> None:
        events.append((event_type, payload))

    pipeline = SkillPipeline(registry=registry, event_sink=sink)
    result = await pipeline.run_skill("env-probe", {"message": "hello"}, tool_use_id="tool_env")

    assert result["error"] is None
    assert result["result"]["present_secret_names"] == []
    assert result["result"]["leaked_sentinel_values"] == []
    assert result["result"]["path_present"] is True
    assert "SAFE_PARENT_FLAG" not in json.dumps(result, sort_keys=True)

    event_text = json.dumps(events, sort_keys=True)
    for sentinel in _SENTINEL_ENV.values():
        assert sentinel not in event_text
    started_payload = next(payload for event_type, payload in events if event_type == "skill_subprocess_started")
    env_policy = started_payload["env_policy"]
    assert isinstance(env_policy, dict)
    assert env_policy["inherit_parent_env"] is False
    assert env_policy["mode"] == "minimal"
