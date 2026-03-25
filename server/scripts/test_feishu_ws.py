"""Test script for Feishu WebSocket event reception.

Usage:
    FEISHU_TEST_APP_ID=cli_xxx FEISHU_TEST_APP_SECRET=xxx uv run python scripts/test_feishu_ws.py
"""

import os
import sys

import lark_oapi as lark


def do_p2_im_message_receive_v1(data: lark.im.v1.P2ImMessageReceiveV1) -> None:
    print(f"[ do_p2_im_message_receive_v1 access ], data: {lark.JSON.marshal(data, indent=4)}")


def main():
    app_id = os.environ.get("FEISHU_TEST_APP_ID", "")
    app_secret = os.environ.get("FEISHU_TEST_APP_SECRET", "")

    if not app_id or not app_secret:
        print("Error: set FEISHU_TEST_APP_ID and FEISHU_TEST_APP_SECRET env vars")
        sys.exit(1)

    event_handler = (
        lark.EventDispatcherHandler.builder("", "")
        .register_p2_im_message_receive_v1(do_p2_im_message_receive_v1)
        .build()
    )

    cli = lark.ws.Client(
        app_id,
        app_secret,
        event_handler=event_handler,
        log_level=lark.LogLevel.DEBUG,
    )

    print(f"Starting WS client for app_id={app_id[:10]}...")
    cli.start()


if __name__ == "__main__":
    main()
