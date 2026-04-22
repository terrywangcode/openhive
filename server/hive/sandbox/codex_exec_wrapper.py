"""Retry wrapper for sandbox-local Codex CLI executions."""

from __future__ import annotations

import argparse
import subprocess
import sys
import time

_TRANSIENT_FAILURE_PATTERNS = (
    "stream disconnected before completion",
    "token expired and refresh failed",
)


def is_transient_codex_failure(output: str) -> bool:
    """Return whether Codex output looks like a transient provider-side failure."""
    normalized = output.casefold()
    return any(pattern in normalized for pattern in _TRANSIENT_FAILURE_PATTERNS)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-attempts", type=int, default=3)
    parser.add_argument("--retry-delay-sec", type=float, default=2.0)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)

    command = list(args.command)
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        raise SystemExit("Expected a Codex command after `--`.")

    max_attempts = max(args.max_attempts, 1)
    retry_delay_sec = max(args.retry_delay_sec, 0.0)
    for attempt in range(1, max_attempts + 1):
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        if completed.stdout:
            sys.stdout.write(completed.stdout)
            sys.stdout.flush()
        if completed.stderr:
            sys.stderr.write(completed.stderr)
            sys.stderr.flush()
        if completed.returncode == 0:
            return 0

        combined_output = "\n".join(part for part in (completed.stdout, completed.stderr) if part)
        if attempt >= max_attempts or not is_transient_codex_failure(combined_output):
            return completed.returncode if completed.returncode != 0 else 1

        print(
            f"[openhive] Retrying Codex after transient provider failure ({attempt}/{max_attempts})...",
            file=sys.stderr,
            flush=True,
        )
        time.sleep(retry_delay_sec)

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
