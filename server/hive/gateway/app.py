"""FastAPI application — Feishu webhook endpoint + health check.

All Feishu events arrive here via HTTP POST /webhook/feishu.
"""

from __future__ import annotations

from pathlib import Path

import structlog
from fastapi import FastAPI, Header, HTTPException, Request, Response

from hive.errors import AuthorizationError

logger = structlog.get_logger("hive.gateway.app")


def create_app(
    pool,
    gateway_bot,
    auth,
    feishu_webhook,
    feishu_client,
    session_factory,
    workspace: Path | None = None,
) -> FastAPI:
    """Factory that wires together all Gateway dependencies into a FastAPI app.

    Args:
        pool: AgentPool instance (LocalAgentPool in MVP).
        gateway_bot: GatewayBot instance.
        auth: AuthChecker instance.
        feishu_webhook: FeishuWebhook instance (verifier + parser).
        feishu_client: FeishuClient instance (sender).
        session_factory: Async SQLAlchemy session factory.
        workspace: Path to the ``projects/`` directory.

    Returns:
        A configured FastAPI application ready for uvicorn.
    """
    from hive.gateway.router import route_message

    app = FastAPI(title="Hive Gateway", version="0.1.0")

    @app.get("/healthz")
    async def health() -> dict:
        return {"status": "ok"}

    @app.post("/webhook/feishu")
    async def feishu_webhook_handler(
        request: Request,
        x_lark_signature: str = Header(default=""),
        x_lark_request_timestamp: str = Header(default=""),
        x_lark_request_nonce: str = Header(default=""),
    ) -> Response:
        body = await request.body()

        # Verify HMAC signature
        try:
            feishu_webhook.verify_signature(
                timestamp=x_lark_request_timestamp,
                nonce=x_lark_request_nonce,
                body=body,
                signature=x_lark_signature,
            )
        except AuthorizationError as exc:
            logger.warning("webhook.signature_failed", error=str(exc))
            raise HTTPException(status_code=401, detail="Invalid signature")

        import json

        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON") from exc

        # Handle URL-verification challenge
        challenge_resp = feishu_webhook.handle_challenge(payload)
        if challenge_resp is not None:
            return Response(
                content=json.dumps(challenge_resp),
                media_type="application/json",
            )

        # Parse and dispatch message
        msg = feishu_webhook.parse_message(payload)
        if msg is not None:
            import asyncio

            asyncio.create_task(
                route_message(
                    msg=msg,
                    pool=pool,
                    gateway_bot=gateway_bot,
                    auth=auth,
                    feishu=feishu_client,
                    session_factory=session_factory,
                    workspace=workspace,
                )
            )

        return Response(content=json.dumps({"ok": True}), media_type="application/json")

    return app
