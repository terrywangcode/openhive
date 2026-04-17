#!/usr/bin/env python3
"""Lightweight live API smoke verification for OpenHive."""

from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional, Sequence, Tuple


RequestFn = Callable[[str, Optional[str]], Tuple[int, object]]


@dataclass(frozen=True)
class SmokeIssue:
    name: str
    detail: str


def request_json(url: str, session_token: str | None, timeout: float) -> tuple[int, object]:
    headers = {"Accept": "application/json"}
    if session_token:
        headers["Cookie"] = f"session_token={session_token}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
            return response.status, json.loads(payload) if payload else {}
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8")
        try:
            body: object = json.loads(payload) if payload else {}
        except json.JSONDecodeError:
            body = payload
        return exc.code, body


def evaluate_smoke(
    *,
    server_url: str,
    admin_token: str | None,
    request_fn: RequestFn,
) -> list[SmokeIssue]:
    issues: list[SmokeIssue] = []

    status, payload = request_fn(f"{server_url}/healthz", None)
    if status != 200 or not isinstance(payload, dict) or payload.get("status") != "ok":
        issues.append(
            SmokeIssue(
                name="healthz",
                detail=f"Expected 200/{{status: ok}}, got {status}/{payload!r}",
            )
        )

    status, payload = request_fn(f"{server_url}/api/auth/me", None)
    if status != 401:
        issues.append(
            SmokeIssue(
                name="auth-unauthenticated",
                detail=f"Expected 401 for anonymous /api/auth/me, got {status}/{payload!r}",
            )
        )

    if admin_token:
        status, payload = request_fn(f"{server_url}/api/auth/me", admin_token)
        if status != 200 or not isinstance(payload, dict) or payload.get("role") != "admin":
            issues.append(
                SmokeIssue(
                    name="auth-admin",
                    detail=f"Expected admin-authenticated /api/auth/me, got {status}/{payload!r}",
                )
            )

        status, payload = request_fn(f"{server_url}/api/projects", admin_token)
        if status != 200 or not isinstance(payload, list):
            issues.append(
                SmokeIssue(
                    name="projects-list",
                    detail=f"Expected 200/list for /api/projects, got {status}/{payload!r}",
                )
            )

        status, payload = request_fn(f"{server_url}/api/extensions/catalog", admin_token)
        items = payload.get("items") if isinstance(payload, dict) else None
        has_builtin = isinstance(items, list) and any(
            isinstance(item, dict) and item.get("source_id") == "builtin" for item in items
        )
        if status != 200 or not isinstance(payload, dict) or not isinstance(items, list) or not has_builtin:
            issues.append(
                SmokeIssue(
                    name="extensions-catalog",
                    detail=(
                        "Expected 200/object-with-items including a builtin entry for "
                        "/api/extensions/catalog, "
                        f"got {status}/{payload!r}"
                    ),
                )
            )

        status, payload = request_fn(f"{server_url}/api/extensions/installed", admin_token)
        if status != 200 or not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            issues.append(
                SmokeIssue(
                    name="extensions-installed",
                    detail=(
                        "Expected 200/object-with-items for /api/extensions/installed, "
                        f"got {status}/{payload!r}"
                    ),
                )
            )

    return issues


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server-url", default=os.environ.get("SERVER_URL", "http://localhost:8080"))
    parser.add_argument("--admin-token", default=os.environ.get("TEST_ADMIN_TOKEN", ""))
    parser.add_argument("--timeout", type=float, default=5.0)
    args = parser.parse_args(argv)

    server_url = args.server_url.rstrip("/")
    issues = evaluate_smoke(
        server_url=server_url,
        admin_token=args.admin_token or None,
        request_fn=lambda url, token: request_json(url, token, args.timeout),
    )
    if not issues:
        admin_status = "enabled" if args.admin_token else "skipped"
        print(
            f"API smoke verification passed for {server_url} "
            f"(admin checks: {admin_status})."
        )
        return 0

    print(f"API smoke verification found {len(issues)} issue(s):")
    for issue in issues:
        print()
        print(f"{issue.name}: {issue.detail}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
