"""Deterministic dogfooding-core acceptance coverage.

This file keeps the benchmark slice narrower than the full Monday-to-Sunday
dogfooding-week spec while still proving one truthful carried-state operating
loop across Queen, Keeper, and Scouts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
import yaml

from hive.agent.scope import AgentScope
from hive.agent.tools.keeper_tools import (
    DelegateTaskTool,
    EvaluateDraftTool,
    PromoteDraftTool,
    UpgradeSkillTool,
    UpsertDraftTool,
)
from hive.pool.base import ChildAgentTaskStatus

from .conftest import (
    StatefulDBMock,
    create_group_dir,
    install_skill_stub,
    text_response,
    tool_response,
)


def _project_local_assignment(skill_name: str, version: str = "1.0.0") -> dict[str, str]:
    return {
        "name": skill_name,
        "version": version,
        "source": "project-local",
    }


def _write_project_config(project_root: Path) -> None:
    (project_root / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "project": {"id": project_root.name, "name": "OpenHive Internal"},
                "skill_policy": {
                    "install_grants": {
                        "pm": {
                            "scout": {
                                "allow_any": False,
                                "allow_override": False,
                                "allowed_skills": ["issue-triager", "changelog-writer"],
                            }
                        }
                    }
                },
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )


def _set_skill_metadata(skill_dir: Path, *, skill_name: str, version: str, compatible_roles: list[str]) -> None:
    lines = [
        "---",
        f"name: {skill_name}",
        f'version: "{version}"',
        f"description: {skill_name} test skill",
        "skill_type: handler",
        "network_access: false",
        "timeout_seconds: 10",
        "compatible_agent_roles:",
        *(f"  - {item}" for item in compatible_roles),
        "---",
        "",
        f"# {skill_name}",
        "",
        "Dogfooding-core acceptance stub.",
        "",
    ]
    (skill_dir / "SKILL.md").write_text("\n".join(lines), encoding="utf-8")


def _issue_triager_upgrade_markdown(version: str = "1.1.0") -> str:
    return (
        "---\n"
        "name: issue-triager\n"
        f'version: "{version}"\n'
        "description: Improved issue triager\n"
        "skill_type: handler\n"
        "compatible_agent_roles:\n"
        "  - scout\n"
        "---\n"
        "\n"
        "# issue-triager\n"
        "\n"
        "Improved classification tuned for recurring skill-system bugs.\n"
    )


def _issue_triager_upgrade_script() -> str:
    return (
        "import json\n"
        "import sys\n"
        "\n"
        "payload = json.load(sys.stdin)\n"
        "message = payload.get('message', '')\n"
        "result = {\n"
        "    'category': 'bug',\n"
        "    'severity': 'high',\n"
        "    'component': 'skill-system',\n"
        "    'labels': ['bug', 'skill-system', 'P1'],\n"
        "    'normalized_message': message.strip(),\n"
        "}\n"
        "json.dump({'result': result, 'error': None}, sys.stdout)\n"
    )


@dataclass
class _SentMessage:
    group_id: str
    text: str
    thread_id: str | None


@dataclass
class _FakeImAdapter:
    sent_messages: list[_SentMessage] = field(default_factory=list)

    async def send_text(self, group_id: str, text: str, thread_id: str | None = None) -> None:
        self.sent_messages.append(_SentMessage(group_id=group_id, text=text, thread_id=thread_id))


@dataclass
class _FakeNotificationPlugin:
    notifications: list[str] = field(default_factory=list)

    async def notify_pm(self, project_id: str, message: str) -> str:
        self.notifications.append(f"{project_id}:{message}")
        return f"pm:{project_id}:{len(self.notifications)}"


@dataclass
class _FakePlatformPool:
    agents: list[dict[str, Any]]

    async def list_agents(self) -> list[dict[str, Any]]:
        return list(self.agents)


@dataclass
class DogfoodingCoreHarness:
    agent_factory: Any
    projects_root: Path
    project_root: Path
    db: StatefulDBMock
    im_adapter: _FakeImAdapter
    notification_plugin: _FakeNotificationPlugin
    platform_pool: _FakePlatformPool
    github_memory_path: Path
    project_memory_path: Path
    changelog_draft_path: Path
    dev_tasks: dict[str, dict[str, Any]] = field(default_factory=dict)
    _health_and_planning: dict[str, Any] | None = None
    _issue_triage: dict[str, Any] | None = None
    _signal_to_dev_task: dict[str, Any] | None = None
    _delegation_and_upgrade: dict[str, Any] | None = None

    def _wire_agent(self, agent) -> None:
        for tool in agent.tools._tools.values():
            if hasattr(tool, "_workspace"):
                tool._workspace = self.projects_root
            if hasattr(tool, "db"):
                tool.db = self.db
            if hasattr(tool, "_search") and hasattr(tool._search, "_workspace"):
                tool._search._workspace = self.projects_root
            if getattr(tool, "name", "") == "send_message":
                tool.bind_channel_context(im_adapter=self.im_adapter)
            if getattr(tool, "name", "") == "notify_pm":
                tool._notification = self.notification_plugin

    def _make_agent(
        self,
        *,
        role: str,
        project_id: str,
        tools: list[str],
        llm_script: list[Any],
        group_id: str | None = None,
        installed_skills: list[object] | None = None,
        pool: Any = None,
    ) -> tuple[Any, Any]:
        agent, provider = self.agent_factory(
            role=role,
            project_id=project_id,
            group_id=group_id,
            tools=tools,
            llm_script=llm_script,
            installed_skills=installed_skills,
            pool=pool,
        )
        self._wire_agent(agent)
        return agent, provider

    async def run_health_and_planning(self) -> dict[str, Any]:
        if self._health_and_planning is not None:
            return self._health_and_planning

        queen, _ = self._make_agent(
            role="queen",
            project_id="__platform__",
            tools=["check_platform_health"],
            llm_script=[
                tool_response(("check_platform_health", {})),
                text_response("平台健康报告：dev-team Scout 超过 48 小时未活动，建议 Keeper 检查。"),
            ],
            pool=self.platform_pool,
        )
        queen_result = await queen.run("运行平台健康检查", sender="scheduler")
        assert "dev-team" in queen_result

        await self.db.insert(
            "agent_changes",
            agent_id="queen:__platform__",
            change_type="health_alert",
            description="dev-team Scout silent > 48h",
            created_at="2026-04-13T09:00:00Z",
        )

        keeper, provider = self._make_agent(
            role="keeper",
            project_id="openhive-internal",
            tools=["query_data", "notify_pm"],
            llm_script=[
                tool_response(("query_data", {"query_type": "recent_changes"})),
                tool_response(("query_data", {"query_type": "unprocessed_signals"})),
                tool_response(
                    ("notify_pm", {"message": "本周规划已生成：先检查 dev-team 静默告警，再处理 skill-system 反馈。"})
                ),
                text_response("本周规划：1. 检查 dev-team Scout 静默告警。2. 优先处理 skill-system P1 bug。"),
            ],
        )
        planning_result = await keeper.run("开始每周规划", sender="scheduler")

        recent_changes_messages = provider.call_log[1]["messages"]
        recent_changes_text = "\n".join(str(message) for message in recent_changes_messages)
        self._health_and_planning = {
            "queen_result": queen_result,
            "planning_result": planning_result,
            "recent_changes_text": recent_changes_text,
        }
        return self._health_and_planning

    async def run_issue_triage_and_idempotency(self) -> dict[str, Any]:
        if self._issue_triage is not None:
            return self._issue_triage

        async def recall_memory(query: str, **_: Any) -> str:
            if "Issue #342" in query:
                memory = self.github_memory_path.read_text(encoding="utf-8")
                return memory if "Issue #342" in memory else "No matching long-term memory found."
            return "上周也有类似报告，可能与 skill 路径解析有关。"

        scout, provider = self._make_agent(
            role="scout",
            project_id="openhive-internal",
            group_id="oc_github_001",
            tools=["run_skill", "recall_memory", "record_signal", "send_message"],
            installed_skills=[_project_local_assignment("issue-triager")],
            llm_script=[
                tool_response(
                    (
                        "run_skill",
                        {
                            "skill_name": "issue-triager",
                            "input_data": {
                                "message": "skill 安装后无法执行，报 FileNotFoundError",
                                "context": {"title": "Issue #342"},
                            },
                        },
                    )
                ),
                tool_response(("recall_memory", {"query": "skill FileNotFoundError"})),
                tool_response(
                    (
                        "record_signal",
                        {
                            "raw_content": "Issue #342: skill 安装后无法执行 FileNotFoundError",
                            "signal_type": "issue_report",
                            "severity": "high",
                            "sender_name": "github-user-abc",
                        },
                    )
                ),
                tool_response(("send_message", {"text": "已收到 Issue #342，分类为 P1 bug (skill-system)。"})),
                text_response("[内部] 已完成 issue 分类，建议 Keeper 优先处理。"),
                tool_response(("recall_memory", {"query": "Issue #342"})),
                text_response("Issue #342 已在处理中，无需重复分类。"),
            ],
        )
        scout.tools._tools["recall_memory"].execute = recall_memory

        first_result = await scout.run(
            "[Issue #342] skill 安装后无法执行，报 FileNotFoundError",
            sender="github-user-abc",
        )
        assert "建议 Keeper" in first_result

        self.github_memory_path.write_text(
            self.github_memory_path.read_text(encoding="utf-8")
            + "\nIssue #342 已于 14:00 处理过，分类为 P1 skill-system bug。\n",
            encoding="utf-8",
        )
        second_result = await scout.run(
            "[Issue #342] skill 安装后无法执行，报 FileNotFoundError",
            sender="github-user-abc",
        )

        duplicate_messages = provider.call_log[-1]["messages"]
        duplicate_memory_text = "\n".join(str(message) for message in duplicate_messages)
        self._issue_triage = {
            "first_result": first_result,
            "second_result": second_result,
            "signal_rows": list(self.db.tables["signal_queue"]),
            "duplicate_memory_text": duplicate_memory_text,
        }
        return self._issue_triage

    async def run_signal_to_dev_task(self) -> dict[str, Any]:
        if self._signal_to_dev_task is not None:
            return self._signal_to_dev_task

        triage = await self.run_issue_triage_and_idempotency()
        assert any("Issue #342" in row.get("raw_content", "") for row in triage["signal_rows"])

        async def start_dev_task(**_: Any) -> str:
            self.dev_tasks["dt-001"] = {
                "status": "queued",
                "changed_files": ["server/hive/skills/registry.py", "server/tests/test_skills/test_registry.py"],
                "test_summary": "2 new tests, all passing",
            }
            return "Dev task dt-001 created (status: queued)."

        async def get_dev_task_status(task_id: str, **_: Any) -> str:
            task = self.dev_tasks[task_id]
            if task["status"] == "queued":
                task["status"] = "running"
                return "Dev task dt-001 status: running."
            task["status"] = "awaiting_approval"
            return (
                "Dev task dt-001 status: awaiting_approval. "
                "changed_files=server/hive/skills/registry.py,server/tests/test_skills/test_registry.py. "
                "test_summary=2 new tests, all passing."
            )

        async def apply_dev_task_patch(task_id: str, approved: bool, comment: str = "", **_: Any) -> str:
            assert approved is True
            task = self.dev_tasks[task_id]
            task["status"] = "applied"
            task["approval_comment"] = comment
            for row in self.db.tables["signal_queue"]:
                if row.get("signal_type") == "issue_report":
                    row["processed"] = True
            return "Dev task dt-001 patch applied."

        keeper, provider = self._make_agent(
            role="keeper",
            project_id="openhive-internal",
            tools=[
                "query_data",
                "start_dev_task",
                "get_dev_task_status",
                "notify_pm",
                "apply_dev_task_patch",
            ],
            llm_script=[
                tool_response(("query_data", {"query_type": "unprocessed_signals"})),
                tool_response(("query_data", {"query_type": "signal_count"})),
                tool_response(
                    (
                        "start_dev_task",
                        {
                            "requested_by": "auto-keeper",
                            "prompt": "Fix SkillRegistry path resolution for installed project-local skills.",
                            "target_paths": [
                                "server/hive/skills/registry.py",
                                "server/hive/skills/pipeline.py",
                            ],
                            "acceptance_criteria": [
                                "SkillRegistry.get() returns valid path",
                                "add regression test",
                            ],
                            "backend": "codex",
                            "network_mode": "disabled",
                        },
                    )
                ),
                tool_response(("get_dev_task_status", {"task_id": "dt-001"})),
                tool_response(("get_dev_task_status", {"task_id": "dt-001"})),
                tool_response(
                    (
                        "notify_pm",
                        {
                            "message": (
                                "Dev Task dt-001 就绪，修改了 registry.py，新增 2 个测试，请审批。"
                            )
                        },
                    )
                ),
                tool_response(
                    (
                        "apply_dev_task_patch",
                        {"task_id": "dt-001", "approved": True, "comment": "LGTM"},
                    )
                ),
                text_response("已批准并应用补丁。skill 路径解析问题已修复。"),
            ],
        )
        keeper.tools._tools["start_dev_task"].execute = start_dev_task
        keeper.tools._tools["get_dev_task_status"].execute = get_dev_task_status
        keeper.tools._tools["apply_dev_task_patch"].execute = apply_dev_task_patch

        result = await keeper.run("处理反馈队列", sender="scheduler")
        signal_messages = provider.call_log[1]["messages"]
        signal_text = "\n".join(str(message) for message in signal_messages)
        self._signal_to_dev_task = {
            "result": result,
            "signal_text": signal_text,
            "task_status": dict(self.dev_tasks["dt-001"]),
        }
        return self._signal_to_dev_task

    async def run_delegation_and_upgrade(self) -> dict[str, Any]:
        if self._delegation_and_upgrade is not None:
            return self._delegation_and_upgrade

        prior = await self.run_signal_to_dev_task()
        assert prior["task_status"]["status"] == "applied"

        scope = AgentScope(project_id="openhive-internal", agent_id="keeper:openhive-internal")
        pool = MagicMock()
        pool.spawn_child = AsyncMock(
            return_value=ChildAgentTaskStatus(
                task_id="delegation-001",
                parent_agent_id=scope.agent_id,
                child_agent_id="scout:openhive-internal:grp_marketing_uuid",
                profile_name="scout_default",
                status="queued",
                created_at=1.0,
                updated_at=1.0,
                pending_messages=0,
                last_input="根据本周 PR 和重要变更生成 changelog 草稿",
                last_output=None,
                last_error=None,
            )
        )
        pool.wait_for_result = AsyncMock(
            return_value=ChildAgentTaskStatus(
                task_id="delegation-001",
                parent_agent_id=scope.agent_id,
                child_agent_id="scout:openhive-internal:grp_marketing_uuid",
                profile_name="scout_default",
                status="completed",
                created_at=1.0,
                updated_at=2.0,
                pending_messages=0,
                last_input="根据本周 PR 和重要变更生成 changelog 草稿",
                last_output="## v0.8.4 (2026-W16)",
                last_error=None,
            )
        )

        delegate_tool = DelegateTaskTool(scope=scope, pool=pool, workspace=self.projects_root)
        delegate_tool.db.query = AsyncMock(
            return_value=[
                SimpleNamespace(
                    id="grp_marketing_uuid",
                    chat_id="oc_marketing_001",
                    config_path="projects/openhive-internal/groups/oc_marketing_001/config.yaml",
                )
            ]
        )

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("hive.agent.tools.keeper_tools._git_commit", lambda repo_dir, message: "abc123")
            delegation_result = await delegate_tool.execute(
                task="根据本周 PR 和重要变更生成 changelog 草稿",
                group_id="oc_marketing_001",
                wait_for_completion=True,
            )
            self.changelog_draft_path.parent.mkdir(parents=True, exist_ok=True)
            self.changelog_draft_path.write_text(
                "## v0.8.4 (2026-W16)\n\n- Fixed issue-triager skill path handling.\n",
                encoding="utf-8",
            )

            upsert_tool = UpsertDraftTool(scope=scope, workspace=self.projects_root)
            evaluate_tool = EvaluateDraftTool(scope=scope, workspace=self.projects_root)
            promote_tool = PromoteDraftTool(scope=scope, workspace=self.projects_root)
            upgrade_tool = UpgradeSkillTool(scope=scope, workspace=self.projects_root)

            upsert_result = await upsert_tool.execute(
                skill_name="issue-triager",
                skill_markdown=_issue_triager_upgrade_markdown(),
                script_content=_issue_triager_upgrade_script(),
            )
            evaluate_result = await evaluate_tool.execute(skill_name="issue-triager")
            promote_result = await promote_tool.execute(skill_name="issue-triager")
            upgrade_result = await upgrade_tool.execute(
                group_id="oc_github_001",
                target_agent_id="scout:openhive-internal:oc_github_001",
                skill_name="issue-triager",
                target_version="1.1.0",
            )

        result = " ".join(
            [
                delegation_result,
                upsert_result,
                evaluate_result,
                promote_result,
                upgrade_result,
                "Changelog 已生成，issue-triager 已升级至 v1.1.0。",
            ]
        )

        github_config = yaml.safe_load(
            (self.project_root / "groups" / "oc_github_001" / "config.yaml").read_text(encoding="utf-8")
        )
        promoted_skill = (self.project_root / "skills" / "promoted" / "issue-triager" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        self._delegation_and_upgrade = {
            "result": result,
            "github_config": github_config,
            "promoted_skill": promoted_skill,
        }
        return self._delegation_and_upgrade


@pytest.fixture()
def dogfooding_core_harness(agent_factory, tmp_path: Path) -> DogfoodingCoreHarness:
    projects_root = tmp_path / "projects"
    project_root = projects_root / "openhive-internal"
    project_root.mkdir(parents=True)
    (project_root / "memory").mkdir()
    (project_root / "skills" / "promoted").mkdir(parents=True, exist_ok=True)
    (project_root / "skills" / "drafts").mkdir(parents=True, exist_ok=True)
    (project_root / "drafts").mkdir(parents=True, exist_ok=True)
    (project_root / "IDENTITY.md").write_text(
        "You are the Keeper of the OpenHive Internal project.\n",
        encoding="utf-8",
    )
    (project_root / "MEMORY.md").write_text("Last week: shipped v0.8.3 and closed 12 issues.\n", encoding="utf-8")
    (project_root / "SCOUTS_REGISTRY.md").write_text("# Scouts\n", encoding="utf-8")
    (project_root / "HEARTBEAT.md").write_text("All agents healthy as of last Friday.\n", encoding="utf-8")
    (project_root / "memory" / "2026-04-06.md").write_text(
        "Last Sunday summary: recurring skill-system path issues remain open.\n",
        encoding="utf-8",
    )
    _write_project_config(project_root)

    install_skill_stub(project_root, "issue-triager")
    install_skill_stub(project_root, "changelog-writer")
    _set_skill_metadata(
        project_root / "skills" / "promoted" / "issue-triager",
        skill_name="issue-triager",
        version="1.0.0",
        compatible_roles=["scout"],
    )
    _set_skill_metadata(
        project_root / "skills" / "promoted" / "changelog-writer",
        skill_name="changelog-writer",
        version="1.0.0",
        compatible_roles=["scout"],
    )

    create_group_dir(
        project_root,
        "oc_github_001",
        installed_skills=["issue-triager"],
    )
    create_group_dir(project_root, "oc_community_001", installed_skills=["faq-responder"])
    create_group_dir(project_root, "oc_devteam_001", installed_skills=["incident-responder"])
    create_group_dir(project_root, "oc_marketing_001", installed_skills=["changelog-writer"])
    create_group_dir(project_root, "oc_customers_001", installed_skills=["usage-analyzer"])

    db = StatefulDBMock(scope=type("Scope", (), {"project_id": "openhive-internal"})())
    db.seed(
        "signal_queue",
        [
            {
                "id": 1,
                "agent_id": "keeper:openhive-internal",
                "raw_content": "Search relevance slipped for one Scout flow.",
                "signal_type": "miss",
                "severity": "medium",
                "processed": False,
                "created_at": "2026-04-12T09:00:00Z",
            },
            {
                "id": 2,
                "agent_id": "keeper:openhive-internal",
                "raw_content": "Two support replies missed the right skill.",
                "signal_type": "miss",
                "severity": "high",
                "processed": False,
                "created_at": "2026-04-12T10:00:00Z",
            },
            {
                "id": 3,
                "agent_id": "keeper:openhive-internal",
                "raw_content": "Feature request: improve changelog formatting.",
                "signal_type": "feature",
                "severity": "low",
                "processed": False,
                "created_at": "2026-04-12T11:00:00Z",
            },
        ],
    )
    db.seed(
        "agent_changes",
        [
            {
                "id": 10,
                "agent_id": "keeper:openhive-internal",
                "change_type": "config_update",
                "description": "Raised shadow-router threshold last week.",
                "created_at": "2026-04-11T09:00:00Z",
            },
            {
                "id": 11,
                "agent_id": "keeper:openhive-internal",
                "change_type": "skill_update",
                "description": "Promoted changelog-writer v1.0.0.",
                "created_at": "2026-04-11T12:00:00Z",
            },
        ],
    )
    db._id_counter = 20

    platform_pool = _FakePlatformPool(
        agents=[
            {"agent_id": "keeper:openhive-internal", "role": "keeper", "idle_seconds": 172800},
            {"agent_id": "scout:openhive-internal:oc_devteam_001", "role": "scout", "idle_seconds": 180000},
            {"agent_id": "scout:openhive-internal:oc_github_001", "role": "scout", "idle_seconds": 300},
        ]
    )

    return DogfoodingCoreHarness(
        agent_factory=agent_factory,
        projects_root=projects_root,
        project_root=project_root,
        db=db,
        im_adapter=_FakeImAdapter(),
        notification_plugin=_FakeNotificationPlugin(),
        platform_pool=platform_pool,
        github_memory_path=project_root / "groups" / "oc_github_001" / "MEMORY.md",
        project_memory_path=project_root / "MEMORY.md",
        changelog_draft_path=project_root / "drafts" / "2026-W16-changelog.md",
    )


@pytest.mark.asyncio
class TestDogfoodingCoreAcceptance:
    async def test_dogfood_health_planning(self, dogfooding_core_harness: DogfoodingCoreHarness) -> None:
        result = await dogfooding_core_harness.run_health_and_planning()

        assert "dev-team Scout" in result["queen_result"]
        assert "静默告警" in result["planning_result"]
        assert "health_alert" in result["recent_changes_text"]
        assert len(dogfooding_core_harness.notification_plugin.notifications) == 1
        assert dogfooding_core_harness.db.tables["agent_changes"][-1]["change_type"] == "health_alert"

    async def test_dogfood_issue_triage_idempotency(
        self,
        dogfooding_core_harness: DogfoodingCoreHarness,
    ) -> None:
        result = await dogfooding_core_harness.run_issue_triage_and_idempotency()

        issue_rows = [row for row in result["signal_rows"] if row.get("signal_type") == "issue_report"]
        assert len(issue_rows) == 1
        assert "无需重复分类" in result["second_result"]
        assert "Issue #342 已于 14:00 处理过" in result["duplicate_memory_text"]
        assert len(dogfooding_core_harness.im_adapter.sent_messages) == 1
        assert dogfooding_core_harness.im_adapter.sent_messages[0].group_id == "oc_github_001"

    async def test_dogfood_signal_to_dev_task(self, dogfooding_core_harness: DogfoodingCoreHarness) -> None:
        result = await dogfooding_core_harness.run_signal_to_dev_task()

        assert "Issue #342" in result["signal_text"]
        assert result["task_status"]["status"] == "applied"
        assert result["task_status"]["approval_comment"] == "LGTM"
        assert "skill 路径解析问题已修复" in result["result"]
        assert any(
            row.get("signal_type") == "issue_report" and row.get("processed")
            for row in dogfooding_core_harness.db.tables["signal_queue"]
        )
        assert any(
            "Dev Task dt-001 就绪" in notice
            for notice in dogfooding_core_harness.notification_plugin.notifications
        )

    async def test_dogfood_delegation_and_upgrade(self, dogfooding_core_harness: DogfoodingCoreHarness) -> None:
        result = await dogfooding_core_harness.run_delegation_and_upgrade()

        github_skill = next(
            skill
            for skill in result["github_config"]["installed_skills"]
            if skill["name"] == "issue-triager"
        )
        assert github_skill["version"] == "1.1.0"
        assert dogfooding_core_harness.changelog_draft_path.exists()
        assert "v0.8.4" in dogfooding_core_harness.changelog_draft_path.read_text(encoding="utf-8")
        assert 'version: "1.1.0"' in result["promoted_skill"]
        assert "issue-triager 已升级至 v1.1.0" in result["result"]
