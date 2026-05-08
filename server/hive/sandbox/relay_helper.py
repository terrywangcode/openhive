"""Minimal relay-capable sandbox helper for experimental gateway-backed tasks."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path

import httpx

from hive.sandbox.types import SandboxRelayBootstrap

_DEFAULT_MAX_TOKENS = 4096
_DEFAULT_TEMPERATURE = 0.3
_DEFAULT_TIMEOUT_SECONDS = 30.0
_BOOTSTRAP_ENV_KEY = "OPENHIVE_SANDBOX_RELAY_BOOTSTRAP"
_HEREDOC_RE = re.compile(
    r"cat\s*>\s*(?P<path>['\"]?[^'\"\s]+['\"]?)\s*<<\s*['\"]?(?P<tag>[A-Za-z0-9_-]+)['\"]?\n"
    r"(?P<body>.*?)\n(?P=tag)(?:\n|$)",
    re.DOTALL,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Relay one sandbox prompt through the gateway chat relay.")
    parser.add_argument("--model", required=True)
    parser.add_argument("--task-file", required=True)
    parser.add_argument("--max-tokens", type=int, default=_DEFAULT_MAX_TOKENS)
    parser.add_argument("--temperature", type=float, default=_DEFAULT_TEMPERATURE)
    parser.add_argument("--timeout-seconds", type=float, default=_DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--target-path", action="append", default=[])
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
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(args.timeout_seconds)) as client:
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
    except httpx.TimeoutException as exc:
        raise RuntimeError(
            _format_relay_error(
                error_type="timeout",
                summary=f"LLM relay did not return before the {args.timeout_seconds:.1f}s request deadline.",
                retryable=True,
            )
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            _format_relay_error(
                error_type="http_status",
                summary=f"LLM relay returned HTTP {exc.response.status_code}.",
                retryable=500 <= exc.response.status_code < 600,
            )
        ) from exc
    except httpx.RequestError as exc:
        raise RuntimeError(
            _format_relay_error(
                error_type="request_error",
                summary=f"LLM relay request failed: {exc.__class__.__name__}.",
                retryable=True,
            )
        ) from exc
    if not isinstance(body, dict):
        raise RuntimeError(
            _format_relay_error(
                error_type="invalid_response",
                summary="LLM relay returned a non-object response.",
                retryable=False,
            )
        )
    text = str(body.get("text", ""))
    if not text.strip():
        raise RuntimeError(
            _format_relay_error(
                error_type="empty_response",
                summary="LLM relay returned an empty text response.",
                retryable=True,
            )
        )
    _materialize_allowed_file_edits(text, cwd=Path.cwd(), target_paths=args.target_path)
    sys.stdout.write(text)
    if not text.endswith("\n"):
        sys.stdout.write("\n")
    return 0


def _format_relay_error(*, error_type: str, summary: str, retryable: bool) -> str:
    """Return a log-friendly relay error block that artifact collection can parse."""
    return "\n".join(
        [
            f"relay_error_type={error_type}",
            f"relay_error_summary={summary}",
            f"relay_retryable={str(retryable).lower()}",
        ]
    )


def _materialize_allowed_file_edits(text: str, *, cwd: Path, target_paths: list[str]) -> list[Path]:
    """Apply fenced heredoc file writes only when they target explicit task paths."""
    allowed_targets = {_normalize_relative_target(item) for item in target_paths}
    allowed_targets.discard(None)
    if not allowed_targets:
        return []

    changed: list[Path] = []
    for match in _HEREDOC_RE.finditer(text):
        raw_path = match.group("path").strip().strip("'\"")
        normalized = _normalize_relative_target(raw_path)
        if normalized is None or normalized not in allowed_targets:
            continue
        target = (cwd / normalized).resolve()
        try:
            target.relative_to(cwd.resolve())
        except ValueError:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        body = match.group("body")
        target.write_text(body if body.endswith("\n") else f"{body}\n", encoding="utf-8")
        changed.append(target)
    return changed


def _normalize_relative_target(value: str) -> str | None:
    path = Path(value)
    if path.is_absolute() or any(part == ".." for part in path.parts):
        return None
    normalized = path.as_posix().strip()
    return normalized or None


def main() -> int:
    try:
        return asyncio.run(_run())
    except Exception as exc:
        sys.stderr.write(f"{exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
