"""Feishu (Lark) NotificationPlugin implementation."""

from __future__ import annotations

import structlog

from hive.db.queries import get_project_by_pm_user
from hive.plugins.base import NotificationPlugin

logger = structlog.get_logger("hive.plugins.notification.feishu")


class FeishuNotificationPlugin(NotificationPlugin):
    """Send notifications via Feishu using the shared FeishuClient."""

    def __init__(self, feishu_client, session_factory):
        """
        Args:
            feishu_client: ``FeishuClient`` instance (from hive.gateway.feishu).
            session_factory: Async SQLAlchemy session factory for DB lookups.
        """
        self._feishu = feishu_client
        self._session_factory = session_factory

    async def notify_pm(
        self,
        project_id: str,
        message: str,
        buttons: list[dict] | None = None,
    ) -> str:
        """Look up the PM's Feishu user ID from the project record and send a DM."""
        async with self._session_factory() as session:
            project = await session.get_one_or_none(project_id)  # type: ignore[attr-defined]
            if project is None:
                # Fall back: load via query helper
                from sqlalchemy import select
                from hive.db.models import Project
                result = await session.execute(
                    select(Project).where(Project.id == project_id)
                )
                project = result.scalars().first()

        if project is None or not project.pm_feishu_user_id:
            logger.warning(
                "notification.pm_not_found", project_id=project_id
            )
            return ""

        # Feishu DM: use the user's open_id as chat_id for p2p messages
        pm_user_id = project.pm_feishu_user_id
        try:
            await self._feishu.send_text(pm_user_id, message)
            logger.info(
                "notification.pm_notified",
                project_id=project_id,
                user_id=pm_user_id,
            )
            return pm_user_id
        except Exception as exc:
            logger.error(
                "notification.send_failed",
                project_id=project_id,
                error=str(exc),
            )
            return ""

    async def send_to_group(self, group_id: str, message: str) -> None:
        """Send a plain-text message to a Feishu group chat."""
        try:
            await self._feishu.send_text(group_id, message)
        except Exception as exc:
            logger.error(
                "notification.group_send_failed",
                group_id=group_id,
                error=str(exc),
            )
