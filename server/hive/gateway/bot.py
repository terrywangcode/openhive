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
    from hive.gateway.im_adapter import IMAdapter, InboundMessage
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
        auth: AuthChecker | None = None,
        feishu: IMAdapter | None = None,
        session_factory=None,
        workspace: Path | None = None,
        templates_root: Path | None = None,
    ):
        self.pool = pool
        self.auth = auth
        self.feishu = feishu
        self._session_factory = session_factory
        self._workspace = workspace or Path("projects")
        self._templates_root = templates_root  # None → uses default server/templates/
        # Per-user create-flow session state (not persisted — restarts on process restart)
        self._sessions: dict[str, dict] = {}

    def _detect_intent(self, text: str) -> str:
        """Return the intent label for *text* using rule matching (no LLM)."""
        if any(p in text for p in self.CREATE_PATTERNS):
            return "create_project"
        if any(p in text for p in self.LIST_PATTERNS):
            return "list_projects"
        if any(p in text.lower() for p in self.HELP_PATTERNS):
            return "help"
        return "default"

    async def handle(self, msg: InboundMessage) -> None:
        """Route message to the appropriate handler."""
        text = msg.text.strip()
        sender = msg.sender_id

        # Ongoing create flow takes priority
        if sender in self._sessions:
            await self._continue_create_flow(msg)
            return

        intent = self._detect_intent(text)
        if intent == "create_project":
            if await self._is_pending_activation(sender):
                await self._send_activation_reminder(msg)
                return
            await self._start_create_flow(msg)
        elif intent == "list_projects":
            await self._list_projects(msg)
        elif intent == "help":
            await self._send_help(msg)
        else:
            await self._send_default(msg)

    # Alias for compatibility with tests that call handle_message
    async def handle_message(self, msg: InboundMessage) -> None:
        await self.handle(msg)

    async def try_handle_invite_code(self, msg: InboundMessage) -> bool:
        """Try to process an invite code message.

        Returns True if the message contained an invite code (regardless of validity).
        """
        match = self.INVITE_RE.search(msg.text)
        if not match:
            return False

        code = match.group(1)
        result = await self.auth.redeem_invite_code(msg.sender_id, code)
        if result is not None:
            if result.status == "pending_activation" and result.activation_url:
                await self.feishu.reply(
                    msg,
                    "Invite code verified successfully. Your platform access is ready.\n\n"
                    "Next step:\n"
                    f"- Activate your dashboard account: {result.activation_url}\n\n"
                    "If you already have an OpenHive Dashboard account, open that link and choose "
                    "the existing-account option instead of creating a duplicate account.\n\n"
                    "After activation, log in to the Dashboard to create and manage projects. "
                    "Keeper pairing happens later on each project page.",
                )
                return True
            await self.feishu.reply(
                msg,
                "Invite code verified successfully. Your account is already active.\n\n"
                f"Go to the Dashboard: {result.dashboard_url}\n"
                "- Reply with 'my projects' to see your current projects\n"
                "- Reply with 'help' to see usage instructions",
            )
        else:
            await self.feishu.reply(
                msg,
                "Invalid or expired invite code. Please contact the administrator for a new code.",
            )
        return True

    async def _is_pending_activation(self, sender_id: str) -> bool:
        """Return True when the sender still needs to finish dashboard activation."""
        from hive.db import queries

        async with self._session_factory() as session:
            user = await queries.get_authorized_user(session, sender_id)
        return bool(user and user.status == "pending_activation")

    async def _send_activation_reminder(self, msg: InboundMessage) -> None:
        """Nudge invite-redeemed users to finish dashboard activation first."""
        await self.feishu.reply(
            msg,
            "Finish activating your Dashboard account before using platform setup commands.\n\n"
            "If you redeemed an invite code recently, use the activation link from GatewayBot. "
            "If you already have an OpenHive account, choose the existing-account option on the "
            "activation page. Once identity setup is complete, log in to the Dashboard to create "
            "your first project.",
        )

    # ------------------------------------------------------------------
    # Project creation flow (multi-turn)
    # ------------------------------------------------------------------

    def _build_template_menu(self) -> tuple[list[tuple[str, str]], str]:
        """Load available templates and build the numbered menu string.

        Returns:
            (options, menu_text) where options is a list of (key, display_name) tuples
            (Custom appended at end) and menu_text is the reply string.
        """
        from hive.gateway.template_service import load_templates

        templates = load_templates(self._templates_root)
        # Sort by key for deterministic numbering
        options: list[tuple[str, str]] = [
            (key, tmpl.name) for key, tmpl in sorted(templates.items())
        ]
        lines = ["Please select a project template:\n"]
        for i, (_, display_name) in enumerate(options, start=1):
            lines.append(f"{i}: {display_name}")
        lines.append(f"{len(options) + 1}: Custom — start from scratch")
        lines.append("\nReply with a number or type 'custom'.")
        return options, "\n".join(lines)

    async def _start_create_flow(self, msg: InboundMessage) -> None:
        options, menu_text = self._build_template_menu()
        self._sessions[msg.sender_id] = {
            "step": "template",
            "_template_options": options,
        }
        await self.feishu.reply(msg, "Let's create a new project.\n\n" + menu_text)

    async def _continue_create_flow(self, msg: InboundMessage) -> None:
        session = self._sessions[msg.sender_id]
        text = msg.text.strip()

        if session["step"] == "template":
            if "_template_options" not in session:
                from hive.gateway.template_service import load_templates
                templates = load_templates(self._templates_root)
                session["_template_options"] = [
                    (key, tmpl.name) for key, tmpl in sorted(templates.items())
                ]
            options: list[tuple[str, str]] = session["_template_options"]
            template_name: str | None = None
            chosen = False

            if text.lower() in ("custom", "自定义"):
                chosen = True
                template_name = None
            else:
                try:
                    idx = int(text)
                    if 1 <= idx <= len(options):
                        template_name = options[idx - 1][0]
                        chosen = True
                    elif idx == len(options) + 1:
                        chosen = True
                        template_name = None
                except ValueError:
                    pass

            if chosen:
                session["template_name"] = template_name
                session["step"] = "name"
                session.pop("_template_options", None)
                await self.feishu.reply(
                    msg,
                    "Please tell me the project name (e.g., Xiaomi Auto Sentiment Monitor):",
                )
            else:
                _, menu_text = self._build_template_menu()
                await self.feishu.reply(
                    msg,
                    "Invalid selection. " + menu_text,
                )
            return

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
                template_name=session.get("template_name"),
                templates_root=self._templates_root,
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

    async def _list_projects(self, msg: InboundMessage) -> None:
        from hive.db import queries

        if await self._is_pending_activation(msg.sender_id):
            await self._send_activation_reminder(msg)
            return

        async with self._session_factory() as session:
            project = await queries.get_project_by_pm_user(session, msg.sender_id)

        if not project:
            await self.feishu.reply(
                msg,
                "You don't have any projects yet.\n\n"
                "Recommended next step: log in to the Dashboard and create your first project there.",
            )
            return

        await self.feishu.reply(
            msg, f"Your project:\n- {project.name} ({project.status})"
        )

    async def _send_help(self, msg: InboundMessage) -> None:
        if await self._is_pending_activation(msg.sender_id):
            await self.feishu.reply(
                msg,
                "OpenHive usage guide:\n\n"
                "- GatewayBot: platform admission and navigation\n"
                "- Dashboard: account activation, project setup, and management\n"
                "- Keeper: project-level conversations after pairing\n"
                "- Scout: group-level assistance in registered Feishu groups\n\n"
                "Next step for you: finish Dashboard activation using the link from your invite confirmation. "
                "If you already have a Dashboard account, choose the existing-account option there.",
            )
            return

        await self.feishu.reply(
            msg,
            "OpenHive usage guide:\n\n"
            "- Dashboard: create projects, manage channels and Scouts, and review runs\n"
            "- GatewayBot: platform onboarding, navigation, and lightweight help\n"
            "- Keeper: project-level PM bot after pairing\n"
            "- Scout: group assistant inside registered Feishu groups\n\n"
            "Useful commands here:\n"
            "- 'my projects' — View existing projects\n"
            "- 'help' — Show this help message\n\n"
            "Recommended setup path: activate your account, log in to the Dashboard, create a project, "
            "then generate a Keeper pairing code from the project page.\n\n"
            "Already have a Dashboard account? Use the activation link to bind this admission to your "
            "existing account instead of creating another one.",
        )

    async def _send_default(self, msg: InboundMessage) -> None:
        if await self._is_pending_activation(msg.sender_id):
            await self._send_activation_reminder(msg)
            return

        await self.feishu.reply(
            msg,
            "I'm the OpenHive platform assistant.\n\n"
            "I can help you:\n"
            "- Reply 'my projects' to view existing projects\n"
            "- Reply 'help' to see usage instructions\n\n"
            "For project setup and management, use the Dashboard after account activation. "
            "If you already have an account, use the activation flow to bind this admission to it.",
        )

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------
