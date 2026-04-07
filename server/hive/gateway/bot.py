"""GatewayBot — rule-based platform entry point for users not yet bound to a project.

Design constraints:
- MUST NOT call any LLM API (rule matching + template replies only).
- GatewayBot focuses on admission, activation reminders, and navigation.
- Project creation and setup belong in the Dashboard, not this bot.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from pathlib import Path

    from hive.gateway.auth import AuthChecker
    from hive.gateway.im_adapter import IMAdapter, InboundMessage
    from hive.pool.base import AgentPool

logger = structlog.get_logger("hive.gateway.bot")


class GatewayBot:
    """Rule-based platform assistant for onboarding and navigation.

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
            await self._send_project_creation_redirect(msg)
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

    async def _send_project_creation_redirect(self, msg: InboundMessage) -> None:
        """Redirect project creation requests to the Dashboard."""
        await self.feishu.reply(
            msg,
            "Create new projects in the OpenHive Dashboard.\n\n"
            "Recommended path:\n"
            "- Log in to the Dashboard\n"
            "- Open Projects\n"
            "- Click New Project\n"
            "- After creation, configure Feishu settings and pair with Keeper from the project page\n\n"
            "GatewayBot stays focused on admission, lightweight help, and navigation.",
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
            "- Dashboard: create projects, configure Feishu settings, manage channels and Scouts, and review runs\n"
            "- GatewayBot: platform onboarding, navigation, and lightweight help\n"
            "- Keeper: project-level PM bot after pairing\n"
            "- Scout: group assistant inside registered Feishu groups\n\n"
            "Useful commands here:\n"
            "- 'my projects' — View existing projects\n"
            "- 'help' — Show this help message\n\n"
            "Recommended setup path: activate your account, log in to the Dashboard, create a project there, "
            "configure Feishu settings, then generate a Keeper pairing code from the project page.\n\n"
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
            "For project creation, setup, and management, use the Dashboard after account activation. "
            "If you already have an account, use the activation flow to bind this admission to it.",
        )

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------
