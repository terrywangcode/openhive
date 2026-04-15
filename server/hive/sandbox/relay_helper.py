"""Minimal relay-capable sandbox helper for experimental gateway-backed tasks."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

import httpx

from hive.sandbox.types import SandboxRelayBootstrap

_DEFAULT_MAX_TOKENS = 4096
_DEFAULT_TEMPERATURE = 0.3
_BOOTSTRAP_ENV_KEY = "OPENHIVE_SANDBOX_RELAY_BOOTSTRAP"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Relay one sandbox prompt through the gateway chat relay.")
    parser.add_argument("--model", required=True)
    parser.add_argument("--task-file", required=True)
    parser.add_argument("--max-tokens", type=int, default=_DEFAULT_MAX_TOKENS)
    parser.add_argument("--temperature", type=float, default=_DEFAULT_TEMPERATURE)
    return parser.parse_args()


def _load_bootstrap(path: Path) -> SandboxRelayBootstrap:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return SandboxRelayBootstrap(
        gateway_url=str(payload["gateway_url"]),
        relay_chat_url=str(payload["relay_chat_url"]),
        token=str(payload["token"]),
        expires_at=str(payload["expires_at"]),
        task_id=str(payload["task_id"]),
        project_id=str(payload["project_id"]),
        backend=str(payload["backend"]),
        allowed_models=[str(item) for item in payload.get("allowed_models", [])],
    )


def _load_prompt(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


async def _run() -> int:
    args = _parse_args()
    raw_bootstrap_path = os.getenv(_BOOTSTRAP_ENV_KEY, "").strip()
    if not raw_bootstrap_path:
        raise RuntimeError(f"Missing {_BOOTSTRAP_ENV_KEY} environment variable.")
    bootstrap = _load_bootstrap(Path(raw_bootstrap_path))
    if bootstrap.allowed_models and args.model not in bootstrap.allowed_models:
        raise RuntimeError(f"Model {args.model!r} is not allowed for relay task {bootstrap.task_id!r}.")

    prompt = _load_prompt(Path(args.task_file))
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            bootstrap.relay_chat_url,
            headers={"Authorization": f"Bearer {bootstrap.token}"},
            json={
                "model": args.model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": args.max_tokens,
                "temperature": args.temperature,
                "tools": None,
            },
        )
        response.raise_for_status()
        body = response.json()
    sys.stdout.write(str(body.get("text", "")))
    if not str(body.get("text", "")).endswith("\n"):
        sys.stdout.write("\n")
    return 0


def main() -> int:
    try:
        return asyncio.run(_run())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
