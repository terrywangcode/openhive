"""Acceptance coverage for skill inventory questions via agent.run()."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from .conftest import install_skill_stub, text_response, tool_response


@pytest.mark.asyncio
class TestSkillInventoryIntegration:
    """Natural-language skill questions should route through list_assigned_skills."""

    async def test_keeper_lists_assigned_skills_via_tool_before_answering(
        self,
        agent_factory,
        tmp_path: Path,
    ) -> None:
        project_id = "xiaomi_auto_sentiment_monitor"
        proj_dir = tmp_path / "projects" / project_id
        group_dir = proj_dir / "groups" / "oc_xiaomi_auto_001"
        group_dir.mkdir(parents=True, exist_ok=True)

        install_skill_stub(proj_dir, "document-reader-pdf")
        install_skill_stub(proj_dir, "intent-classifier-hybrid")

        (proj_dir / "config.yaml").write_text(
            yaml.safe_dump(
                {
                    "project": {"id": project_id, "name": "Xiaomi Auto Sentiment Monitor"},
                    "keeper": {
                        "installed_skills": [
                            {"name": "document-reader-pdf", "version": "1.0.0", "source": "project-local"}
                        ]
                    },
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )
        (group_dir / "config.yaml").write_text(
            yaml.safe_dump(
                {
                    "group": {"id": "oc_xiaomi_auto_001", "name": "xiaomi_auto_scout", "type": "internal"},
                    "scout": {"role": "Monitor Xiaomi Auto mentions."},
                    "installed_skills": [
                        {"name": "intent-classifier-hybrid", "version": "1.0.0", "source": "project-local"}
                    ],
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )

        script = [
            tool_response(("list_assigned_skills", {})),
            text_response(
                "Keeper has `document-reader-pdf`; scout `xiaomi_auto_scout` has `intent-classifier-hybrid`."
            ),
        ]

        agent, provider = agent_factory(
            role="keeper",
            project_id=project_id,
            system_prompt=(
                "You are the Keeper for Xiaomi Auto Sentiment Monitor.\n"
                "When asked about installed or assigned skills, call list_assigned_skills before answering."
            ),
            tools=["list_assigned_skills"],
            llm_script=script,
        )

        for tool_obj in agent.tools._tools.values():
            if hasattr(tool_obj, "_workspace"):
                tool_obj._workspace = tmp_path / "projects"

        result = await agent.run("List your assigned skills and the scout skills.")

        assert result == "Keeper has `document-reader-pdf`; scout `xiaomi_auto_scout` has `intent-classifier-hybrid`."
        assert len(provider.call_log) == 2

        first_tools = provider.call_log[0]["tools"] or []
        assert any(tool_schema["name"] == "list_assigned_skills" for tool_schema in first_tools)

        second_messages = provider.call_log[1]["messages"]
        tool_messages = [message for message in second_messages if message["role"] == "tool"]
        assert tool_messages, "Expected the second LLM turn to include the list_assigned_skills tool result."

        payload = json.loads(str(tool_messages[-1]["content"]))
        assert payload["keeper"]["installed_skills"][0]["name"] == "document-reader-pdf"
        assert payload["scouts"][0]["group_name"] == "xiaomi_auto_scout"
        assert payload["scouts"][0]["installed_skills"][0]["name"] == "intent-classifier-hybrid"

    async def test_keeper_preloads_skill_inventory_for_direct_question(
        self,
        agent_factory,
        tmp_path: Path,
    ) -> None:
        project_id = "xiaomi_auto_sentiment_monitor"
        proj_dir = tmp_path / "projects" / project_id
        group_dir = proj_dir / "groups" / "oc_xiaomi_auto_001"
        group_dir.mkdir(parents=True, exist_ok=True)

        install_skill_stub(proj_dir, "document-reader-pdf")
        install_skill_stub(proj_dir, "intent-classifier-hybrid")

        (proj_dir / "config.yaml").write_text(
            yaml.safe_dump(
                {
                    "project": {"id": project_id, "name": "Xiaomi Auto Sentiment Monitor"},
                    "keeper": {
                        "installed_skills": [
                            {"name": "document-reader-pdf", "version": "1.0.0", "source": "project-local"}
                        ]
                    },
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )
        (group_dir / "config.yaml").write_text(
            yaml.safe_dump(
                {
                    "group": {"id": "oc_xiaomi_auto_001", "name": "xiaomi_auto_scout", "type": "internal"},
                    "installed_skills": [
                        {"name": "intent-classifier-hybrid", "version": "1.0.0", "source": "project-local"}
                    ],
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )

        agent, provider = agent_factory(
            role="keeper",
            project_id=project_id,
            tools=["list_assigned_skills"],
            llm_script=[
                text_response(
                    "Keeper has `document-reader-pdf`; scout `xiaomi_auto_scout` has `intent-classifier-hybrid`."
                )
            ],
        )

        for tool_obj in agent.tools._tools.values():
            if hasattr(tool_obj, "_workspace"):
                tool_obj._workspace = tmp_path / "projects"

        result = await agent.run("list your skills.")

        assert result == "Keeper has `document-reader-pdf`; scout `xiaomi_auto_scout` has `intent-classifier-hybrid`."
        assert len(provider.call_log) == 1

        first_messages = provider.call_log[0]["messages"]
        tool_messages = [message for message in first_messages if message["role"] == "tool"]
        assert tool_messages, "Expected the first LLM turn to include preloaded skill inventory."
        payload = json.loads(str(tool_messages[-1]["content"]))
        assert payload["keeper"]["installed_skills"][0]["name"] == "document-reader-pdf"
        assert payload["scouts"][0]["installed_skills"][0]["name"] == "intent-classifier-hybrid"

    async def test_scout_lists_own_assigned_skills_via_tool_before_answering(
        self,
        agent_factory,
        tmp_path: Path,
    ) -> None:
        project_id = "xiaomi_auto_sentiment_monitor"
        group_id = "oc_xiaomi_auto_001"
        proj_dir = tmp_path / "projects" / project_id
        group_dir = proj_dir / "groups" / group_id
        group_dir.mkdir(parents=True, exist_ok=True)

        install_skill_stub(proj_dir, "intent-classifier-hybrid")

        (group_dir / "config.yaml").write_text(
            yaml.safe_dump(
                {
                    "group": {"id": group_id, "name": "xiaomi_auto_scout", "type": "internal"},
                    "scout": {"role": "Monitor Xiaomi Auto mentions."},
                    "installed_skills": [
                        {"name": "intent-classifier-hybrid", "version": "1.0.0", "source": "project-local"}
                    ],
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )

        script = [
            tool_response(("list_assigned_skills", {})),
            text_response("I currently have `intent-classifier-hybrid` installed."),
        ]

        agent, provider = agent_factory(
            role="scout",
            project_id=project_id,
            group_id=group_id,
            system_prompt=(
                "You are scout xiaomi_auto_scout.\n"
                "When asked about your installed skills or capabilities, call list_assigned_skills first."
            ),
            tools=["list_assigned_skills"],
            llm_script=script,
        )

        for tool_obj in agent.tools._tools.values():
            if hasattr(tool_obj, "_workspace"):
                tool_obj._workspace = tmp_path / "projects"

        result = await agent.run("What skills do you have installed?")

        assert result == "I currently have `intent-classifier-hybrid` installed."
        assert len(provider.call_log) == 2

        first_tools = provider.call_log[0]["tools"] or []
        assert any(tool_schema["name"] == "list_assigned_skills" for tool_schema in first_tools)

        second_messages = provider.call_log[1]["messages"]
        tool_messages = [message for message in second_messages if message["role"] == "tool"]
        assert tool_messages, "Expected the second LLM turn to include the scout list_assigned_skills result."

        payload = json.loads(str(tool_messages[-1]["content"]))
        assert payload["viewer_role"] == "scout"
        assert payload["current_agent"]["group_name"] == "xiaomi_auto_scout"
        assert payload["current_agent"]["installed_skills"][0]["name"] == "intent-classifier-hybrid"

    async def test_scout_preloads_skill_inventory_for_direct_question(
        self,
        agent_factory,
        tmp_path: Path,
    ) -> None:
        project_id = "xiaomi_auto_sentiment_monitor"
        group_id = "oc_xiaomi_auto_001"
        proj_dir = tmp_path / "projects" / project_id
        group_dir = proj_dir / "groups" / group_id
        group_dir.mkdir(parents=True, exist_ok=True)

        install_skill_stub(proj_dir, "intent-classifier-hybrid")

        (group_dir / "config.yaml").write_text(
            yaml.safe_dump(
                {
                    "group": {"id": group_id, "name": "xiaomi_auto_scout", "type": "internal"},
                    "installed_skills": [
                        {"name": "intent-classifier-hybrid", "version": "1.0.0", "source": "project-local"}
                    ],
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )

        agent, provider = agent_factory(
            role="scout",
            project_id=project_id,
            group_id=group_id,
            tools=["list_assigned_skills"],
            llm_script=[text_response("I currently have `intent-classifier-hybrid` installed.")],
        )

        for tool_obj in agent.tools._tools.values():
            if hasattr(tool_obj, "_workspace"):
                tool_obj._workspace = tmp_path / "projects"

        result = await agent.run("What skills do you have installed?")

        assert result == "I currently have `intent-classifier-hybrid` installed."
        assert len(provider.call_log) == 1

        first_messages = provider.call_log[0]["messages"]
        tool_messages = [message for message in first_messages if message["role"] == "tool"]
        assert tool_messages, "Expected the first scout LLM turn to include preloaded skill inventory."
        payload = json.loads(str(tool_messages[-1]["content"]))
        assert payload["viewer_role"] == "scout"
        assert payload["current_agent"]["installed_skills"][0]["name"] == "intent-classifier-hybrid"
