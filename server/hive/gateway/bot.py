"""GatewayBot — rule-based platform entry point for users not yet bound to a project.

Design constraints:
- MUST NOT call any LLM API (rule matching + template replies only).
- Phase 2: upgrade to Queen-based conversational entry point.
- Supports: project creation flow (multi-turn), project listing, help, invite-code redemption.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

import structlog

from hive.gateway.project_service import activate_keeper, create_project

if TYPE_CHECKING:
    from hive.gateway.auth import AuthChecker
    from hive.gateway.feishu import FeishuClient, FeishuMessage
    from hive.pool.base import AgentPool

logger = structlog.get_logger("hive.gateway.bot")


class GatewayBot:
    """Rule-based platform assistant for onboarding and project creation.

    Handles messages from authorised users who do not yet have a bound project.
    """

    CREATE_PATTERNS = ("create", "new project", "创建", "新建", "新项目", "开通")
    LIST_PATTERNS = ("my projects", "项目列表", "有哪些项目")
    HELP_PATTERNS = ("help", "使用说明")
    INVITE_RE = re.compile(r"invite code\s*(\S+)", re.IGNORECASE)

    def __init__(
        self,
        pool: AgentPool,
        auth: AuthChecker,
        feishu: FeishuClient,
        session_factory,
        workspace: Path | None = None,
    ):
        self.pool = pool
        self.auth = auth
        self.feishu = feishu
        self._session_factory = session_factory
        self._workspace = workspace or Path("projects")
        # Per-user create-flow session state (not persisted — restarts on process restart)
        self._sessions: dict[str, dict] = {}

    async def handle(self, msg: FeishuMessage) -> None:
        """Route message to the appropriate handler."""
        text = msg.text.strip()
        sender = msg.sender_id

        # Ongoing create flow takes priority
        if sender in self._sessions:
            await self._continue_create_flow(msg)
            return

        if any(p in text for p in self.CREATE_PATTERNS):
            await self._start_create_flow(msg)
        elif any(p in text for p in self.LIST_PATTERNS):
            await self._list_projects(msg)
        elif any(p in text.lower() for p in self.HELP_PATTERNS):
            await self._send_help(msg)
        else:
            await self._send_default(msg)

    async def try_handle_invite_code(self, msg: FeishuMessage) -> bool:
        """Try to process an invite code message.

        Returns True if the message contained an invite code (regardless of validity).
        """
        match = self.INVITE_RE.search(msg.text)
        if not match:
            return False

        code = match.group(1)
        success = await self.auth.redeem_invite_code(msg.sender_id, code)
        if success:
            await self.feishu.reply(
                msg,
                "Invite code verified successfully! Welcome to Hive!\n\n"
                "You can now:\n"
                "- Reply with 'create project' to create your first project\n"
                "- Reply with 'help' to see usage instructions",
            )
        else:
            await self.feishu.reply(
                msg,
                "Invalid or expired invite code. Please contact the administrator for a new code.",
            )
        return True

    # ------------------------------------------------------------------
    # Project creation flow (multi-turn)
    # ------------------------------------------------------------------

    async def _start_create_flow(self, msg: FeishuMessage) -> None:
        self._sessions[msg.sender_id] = {"step": "name"}
        await self.feishu.reply(
            msg,
            "Let's create a new project.\n\n"
            "Please tell me the project name (e.g., Xiaomi Auto Sentiment Monitor):",
        )

    async def _continue_create_flow(self, msg: FeishuMessage) -> None:
        session = self._sessions[msg.sender_id]
        text = msg.text.strip()

        if session["step"] == "name":
            session["project_name"] = text
            session["step"] = "keywords"
            await self.feishu.reply(
                msg,
                f"Project name: {text} ✓\n\n"
                "Please provide main keywords (comma-separated):",
            )

        elif session["step"] == "keywords":
            session["keywords"] = [k.strip() for k in text.replace("，", ",").split(",")]
            session["step"] = "confirm"
            await self.feishu.reply(
                msg,
                f"Please confirm the project details:\n"
                f"- Name: {session['project_name']}\n"
                f"- Keywords: {', '.join(session['keywords'])}\n\n"
                "Reply 'confirm' to create, or 'cancel' to abort.",
            )

        elif session["step"] == "confirm":
            if "confirm" in text.lower() or text.lower() in ("ok", "yes", "确认"):
                project_id = await self._create_project(msg.sender_id, session)
                del self._sessions[msg.sender_id]
                await self.feishu.reply(
                    msg,
                    "Project created! ✅\n\n"
                    "Your Keeper is now online and will contact you privately.\n"
                    "All project operations will be handled through Keeper.",
                )
                await self._activate_keeper(project_id, msg.sender_id, msg.chat_id)
            else:
                del self._sessions[msg.sender_id]
                await self.feishu.reply(msg, "Cancelled. Reply 'create project' to try again.")

    async def _create_project(self, pm_user_id: str, session: dict) -> str:
        """Persist the new project to DB and initialise the project directory structure."""
        async with self._session_factory() as db_session:
            return await create_project(
                project_name=session["project_name"],
                keywords=session["keywords"],
                pm_user_id=pm_user_id,
                session=db_session,
                workspace=self._workspace,
            )

    async def _activate_keeper(
        self, project_id: str, pm_user_id: str, pm_chat_id: str
    ) -> None:
        """Instantiate the Keeper and trigger its introductory message to the PM."""
        import asyncio

        await activate_keeper(
            project_id=project_id,
            pool=self.pool,
            workspace=self._workspace,
        )

        # Fire-and-forget: Keeper introduces itself to the PM via Feishu
        from hive.agent.config import build_keeper_config
        from hive.config import load_project_config

        project_config = load_project_config(project_id, workspace=self._workspace)
        config = build_keeper_config(project_id, project_config)
        keeper = await self.pool.get_or_create(config)
        asyncio.create_task(
            keeper.run(
                "You have just been created as the Keeper for this project. "
                "Introduce yourself to the PM and ask what they would like to do first "
                "(configure data sources / create group assistant / deploy Pipeline).",
                sender="System",
            )
        )

    # ------------------------------------------------------------------
    # Other command handlers
    # ------------------------------------------------------------------

    async def _list_projects(self, msg: FeishuMessage) -> None:
        from hive.db import queries

        async with self._session_factory() as session:
            project = await queries.get_project_by_pm_user(session, msg.sender_id)

        if not project:
            await self.feishu.reply(msg, "You don't have any projects yet. Reply 'create project' to get started.")
            return

        await self.feishu.reply(
            msg, f"Your project:\n- {project.name} ({project.status})"
        )

    async def _send_help(self, msg: FeishuMessage) -> None:
        await self.feishu.reply(
            msg,
            "Hive Platform Usage Guide:\n\n"
            "- 'create project' — Create a new monitoring project\n"
            "- 'my projects' — View existing projects\n"
            "- 'help' — Show this help message\n\n"
            "After creating a project, your Keeper will contact you privately.\n"
            "All operations (create Scout, deploy Pipeline, etc.) are handled through Keeper.",
        )

    async def _send_default(self, msg: FeishuMessage) -> None:
        await self.feishu.reply(
            msg,
            "I'm the Hive platform assistant. I can help you:\n"
            "- Reply 'create project' to create a new project\n"
            "- Reply 'my projects' to view existing projects\n"
            "- Reply 'help' to see usage instructions",
        )

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------
