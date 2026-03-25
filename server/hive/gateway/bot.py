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

from hive.gateway.project_service import activate_keeper, create_project, slugify

if TYPE_CHECKING:
    from hive.gateway.auth import AuthChecker
    from hive.gateway.feishu import FeishuClient, FeishuMessage
    from hive.pool.base import AgentPool

logger = structlog.get_logger("hive.gateway.bot")


class GatewayBot:
    """Rule-based platform assistant for onboarding and project creation.

    Handles messages from authorised users who do not yet have a bound project.
    """

    CREATE_PATTERNS = ("创建", "新建", "新项目", "开通")
    LIST_PATTERNS = ("我的项目", "项目列表", "有哪些项目")
    HELP_PATTERNS = ("帮助", "help", "使用说明")
    INVITE_RE = re.compile(r"邀请码\s*(\S+)", re.IGNORECASE)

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
                "邀请码验证成功 ✅ 欢迎使用 Hive 平台！\n\n"
                "你现在可以：\n"
                "· 回复「创建项目」开始创建你的第一个项目\n"
                "· 回复「帮助」查看使用说明",
            )
        else:
            await self.feishu.reply(
                msg,
                "邀请码无效或已过期，请联系管理员获取新的邀请码。",
            )
        return True

    # ------------------------------------------------------------------
    # Project creation flow (multi-turn)
    # ------------------------------------------------------------------

    async def _start_create_flow(self, msg: FeishuMessage) -> None:
        self._sessions[msg.sender_id] = {"step": "name"}
        await self.feishu.reply(
            msg,
            "好的，让我们创建一个新项目。\n\n"
            "请告诉我项目名称（如：小米汽车舆情监测）：",
        )

    async def _continue_create_flow(self, msg: FeishuMessage) -> None:
        session = self._sessions[msg.sender_id]
        text = msg.text.strip()

        if session["step"] == "name":
            session["project_name"] = text
            session["step"] = "keywords"
            await self.feishu.reply(
                msg,
                f"项目名称：{text} ✓\n\n"
                "请提供主要监测关键词（用逗号分隔）：",
            )

        elif session["step"] == "keywords":
            session["keywords"] = [k.strip() for k in text.replace("，", ",").split(",")]
            session["step"] = "confirm"
            await self.feishu.reply(
                msg,
                f"请确认项目信息：\n"
                f"· 名称：{session['project_name']}\n"
                f"· 关键词：{', '.join(session['keywords'])}\n\n"
                "回复「确认」创建项目，或回复「取消」放弃。",
            )

        elif session["step"] == "confirm":
            if "确认" in text or text.lower() in ("ok", "yes", "确认"):
                project_id = await self._create_project(msg.sender_id, session)
                del self._sessions[msg.sender_id]
                await self.feishu.reply(
                    msg,
                    "项目已创建 ✅\n\n"
                    "你的专属 Keeper 已上线，它会单独私聊你，\n"
                    "后续所有项目事务跟它对接。",
                )
                await self._activate_keeper(project_id, msg.sender_id, msg.chat_id)
            else:
                del self._sessions[msg.sender_id]
                await self.feishu.reply(msg, "已取消。随时回复「创建项目」重新开始。")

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
            await self.feishu.reply(msg, "你还没有任何项目。回复「创建项目」开始创建。")
            return

        await self.feishu.reply(
            msg, f"你的项目：\n· {project.name}（{project.status}）"
        )

    async def _send_help(self, msg: FeishuMessage) -> None:
        await self.feishu.reply(
            msg,
            "Hive 平台使用说明：\n\n"
            "· 「创建项目」— 创建新的监测项目\n"
            "· 「我的项目」— 查看已有项目\n"
            "· 「帮助」— 显示此说明\n\n"
            "项目创建后，你的专属 Keeper 会私聊你，\n"
            "后续所有操作（创建群助手、部署 Pipeline 等）都跟 Keeper 对话完成。",
        )

    async def _send_default(self, msg: FeishuMessage) -> None:
        await self.feishu.reply(
            msg,
            "我是 Hive 平台助手，可以帮你：\n"
            "· 回复「创建项目」创建新项目\n"
            "· 回复「我的项目」查看已有项目\n"
            "· 回复「帮助」查看使用说明",
        )

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------
