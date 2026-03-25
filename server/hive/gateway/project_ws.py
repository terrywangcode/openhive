"""Per-project Feishu WebSocket manager.

Manages one WS long-connection per project that has its own Feishu App
credentials configured.  All incoming messages are routed directly to
the project's Keeper agent.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import structlog
from sqlalchemy import select

from hive.db.models import Project
from hive.gateway.feishu import FeishuMessage
from hive.gateway.feishu_ws import build_event_handler, start_ws_client

if TYPE_CHECKING:
    from pathlib import Path

    import lark_oapi as lark

    from hive.pool.base import AgentPool

logger = structlog.get_logger("hive.gateway.project_ws")


class ProjectWSManager:
    """Manages per-project Feishu WebSocket connections."""

    def __init__(
        self,
        pool: AgentPool,
        session_factory,
        workspace: Path,
        loop: asyncio.AbstractEventLoop,
    ):
        self._pool = pool
        self._session_factory = session_factory
        self._workspace = workspace
        self._loop = loop
        self._clients: dict[str, lark.ws.Client] = {}

    def start_project(
        self,
        project_id: str,
        app_id: str,
        app_secret: str,
    ) -> None:
        """Start (or restart) a WS listener for a project's Feishu bot."""
        self.stop_project(project_id)

        pool = self._pool
        workspace = self._workspace
        loop = self._loop

        # Reuse a single FeishuClient per project to avoid ExpiringCache
        # __del__ errors when short-lived clients are garbage collected.
        from hive.gateway.feishu import FeishuClient

        feishu = FeishuClient(app_id, app_secret)

        async def on_message(msg: FeishuMessage) -> None:
            from hive.agent.config import build_keeper_config
            from hive.config import load_project_config

            project_config = load_project_config(project_id, workspace=workspace)
            config = build_keeper_config(project_id, project_config)
            keeper = await pool.get_or_create(config)

            async def _run_and_reply() -> None:
                # Add typing indicator while Keeper processes the message
                reaction_id = await feishu.add_reaction(msg.message_id)

                try:
                    reply = await keeper.run(msg.text, sender=msg.sender_name)
                    if reply:
                        await feishu.send_text(msg.chat_id, reply)
                except Exception as exc:
                    logger.error(
                        "project_ws.keeper_error",
                        project_id=project_id,
                        error=str(exc),
                    )
                    try:
                        await feishu.send_text(
                            msg.chat_id,
                            f"Keeper encountered an error: {type(exc).__name__}. "
                            "Please check the server logs or contact the admin.",
                        )
                    except Exception:
                        pass
                finally:
                    # Remove typing indicator when done
                    if reaction_id:
                        await feishu.remove_reaction(msg.message_id, reaction_id)

            asyncio.create_task(_run_and_reply())

        async def on_card_action(action_value: dict, operator_id: str) -> None:
            pass  # Per-project card actions not wired yet

        handler = build_event_handler(
            encrypt_key="",
            verification_token="",
            on_message=on_message,
            on_card_action=on_card_action,
            loop=loop,
        )

        client = start_ws_client(app_id, app_secret, handler)
        self._clients[project_id] = client
        logger.info(
            "project_ws.started",
            project_id=project_id,
            app_id=app_id,
        )

    def stop_project(self, project_id: str) -> None:
        """Stop the WS listener for a project (if running)."""
        client = self._clients.pop(project_id, None)
        if client is not None:
            logger.info("project_ws.stopped", project_id=project_id)

    async def start_all_configured(self, encryption_key: str) -> None:
        """Scan DB and start WS for every project with Feishu credentials."""
        from hive.gateway.crypto import decrypt_secret

        async with self._session_factory() as session:
            result = await session.execute(
                select(Project).where(
                    Project.feishu_app_id.isnot(None),
                    Project.feishu_app_secret_enc.isnot(None),
                )
            )
            projects = result.scalars().all()

        for proj in projects:
            try:
                app_secret = decrypt_secret(proj.feishu_app_secret_enc, encryption_key)
                self.start_project(proj.id, proj.feishu_app_id, app_secret)
            except Exception as exc:
                logger.warning(
                    "project_ws.start_failed",
                    project_id=proj.id,
                    error=str(exc),
                )

    def stop_all(self) -> None:
        """Stop all per-project WS clients (called on shutdown)."""
        for pid in list(self._clients):
            self.stop_project(pid)
