"""Sandbox network policy helpers for dev tasks."""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import urlparse


class NetworkPolicyError(ValueError):
    """Raised when a requested outbound destination violates sandbox policy."""


_BLOCKED_VENDOR_HOSTS = frozenset(
    {
        "api.openai.com",
        "api.anthropic.com",
        "api.deepseek.com",
        "dashscope.aliyuncs.com",
        "openrouter.ai",
    }
)


def load_allowlisted_domains(env_key: str = "HIVE_SANDBOX_ALLOWLIST_DOMAINS") -> tuple[str, ...]:
    """Load a comma-separated domain allowlist from the environment."""
    raw = os.getenv(env_key, "")
    domains = [item.strip().lower() for item in raw.split(",") if item.strip()]
    return tuple(domains)


@dataclass(frozen=True)
class SandboxNetworkPolicy:
    """Task-scoped network policy with deny-by-default semantics."""

    mode: str = "disabled"
    allowlisted_domains: tuple[str, ...] = ()
    blocked_vendor_hosts: frozenset[str] = _BLOCKED_VENDOR_HOSTS

    @classmethod
    def from_mode(
        cls,
        mode: str,
        *,
        allowlisted_domains: Iterable[str] | None = None,
    ) -> SandboxNetworkPolicy:
        normalized = mode.strip().lower()
        if normalized not in {"disabled", "allowlisted"}:
            raise NetworkPolicyError(
                f"Unsupported network mode {mode!r}. Allowed: ['allowlisted', 'disabled']"
            )
        loaded = tuple(item.strip().lower() for item in (allowlisted_domains or ()) if item.strip())
        return cls(mode=normalized, allowlisted_domains=loaded)

    def validate_destination(self, destination: str) -> None:
        """Validate one outbound URL or hostname against the current policy."""
        hostname = self._extract_hostname(destination)
        if hostname in self.blocked_vendor_hosts:
            raise NetworkPolicyError(
                f"Direct vendor API egress to {hostname!r} is blocked; use the gateway relay instead."
            )
        if self.mode != "allowlisted":
            raise NetworkPolicyError(
                "Outbound network access is disabled for this task."
            )
        if not self.allowlisted_domains:
            raise NetworkPolicyError("No outbound domains are allowlisted for this task.")
        if not any(hostname == item or hostname.endswith(f".{item}") for item in self.allowlisted_domains):
            raise NetworkPolicyError(
                f"Destination {hostname!r} is not in the sandbox allowlist."
            )

    @staticmethod
    def _extract_hostname(destination: str) -> str:
        parsed = urlparse(destination if "://" in destination else f"https://{destination}")
        hostname = (parsed.hostname or "").strip().lower()
        if not hostname:
            raise NetworkPolicyError(f"Invalid outbound destination {destination!r}.")
        return hostname
