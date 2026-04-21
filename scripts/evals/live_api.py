#!/usr/bin/env python3
"""Small live-API helper used by OpenHive eval runners."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LiveResponse:
    status: int
    body: Any
    cookie: str | None = None


class LiveApiClient:
    """Minimal cookie-backed client for the dashboard API."""

    def __init__(
        self,
        *,
        base_url: str,
        username: str,
        password: str,
        timeout_sec: float = 10.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._username = username
        self._password = password
        self._timeout_sec = timeout_sec
        self._cookie: str | None = None

    def login(self) -> dict[str, Any]:
        response = self.request_json(
            "POST",
            "/api/auth/login",
            payload={"username": self._username, "password": self._password},
            include_cookie=False,
        )
        if response.status != 200:
            raise RuntimeError(f"Login failed: {response.status} {response.body!r}")
        self._cookie = response.cookie
        if not self._cookie:
            raise RuntimeError("Login succeeded but no session cookie was returned.")
        return _expect_dict(response.body, "login response body")

    def request_json(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        include_cookie: bool = True,
    ) -> LiveResponse:
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if include_cookie and self._cookie:
            headers["Cookie"] = self._cookie
        request = urllib.request.Request(
            f"{self._base_url}{path}",
            headers=headers,
            method=method,
            data=data,
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_sec) as response:
                text = response.read().decode("utf-8")
                return LiveResponse(
                    status=response.status,
                    body=json.loads(text) if text else {},
                    cookie=_cookie_from_headers(response.headers),
                )
        except urllib.error.HTTPError as exc:
            text = exc.read().decode("utf-8")
            try:
                body: Any = json.loads(text) if text else {}
            except json.JSONDecodeError:
                body = text
            return LiveResponse(
                status=exc.code,
                body=body,
                cookie=_cookie_from_headers(exc.headers),
            )


def expect_success(response: LiveResponse, *, context: str) -> dict[str, Any]:
    if response.status < 200 or response.status >= 300:
        raise RuntimeError(f"{context} failed: {response.status} {response.body!r}")
    return _expect_dict(response.body, context)


def expect_list(response: LiveResponse, *, context: str) -> list[dict[str, Any]]:
    if response.status < 200 or response.status >= 300:
        raise RuntimeError(f"{context} failed: {response.status} {response.body!r}")
    if not isinstance(response.body, list):
        raise RuntimeError(f"{context} returned non-list body: {response.body!r}")
    for index, item in enumerate(response.body):
        if not isinstance(item, dict):
            raise RuntimeError(f"{context} row {index} is not an object: {item!r}")
    return response.body


def _expect_dict(value: Any, field_name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise RuntimeError(f"Expected object for {field_name}, got {value!r}")
    return value


def _cookie_from_headers(headers) -> str | None:
    if headers is None:
        return None
    if hasattr(headers, "get_all"):
        values = headers.get_all("Set-Cookie") or []
    else:
        single = headers.get("Set-Cookie")
        values = [single] if single else []
    cookies = [value.split(";", 1)[0] for value in values if value]
    return "; ".join(cookies) if cookies else None

