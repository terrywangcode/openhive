"""Helpers for reading and rewriting the managed subset of `.env` safely."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_ENV_ASSIGNMENT_RE = re.compile(r"^(?P<prefix>\s*(?:export\s+)?)?(?P<key>[A-Za-z_][A-Za-z0-9_]*)=(?P<value>.*)$")

MANAGED_ENV_KEYS: tuple[str, ...] = (
    "DATABASE_URL",
    "DB_PASSWORD",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "DEEPSEEK_API_KEY",
    "QWEN_API_KEY",
    "FEISHU_APP_ID",
    "FEISHU_APP_SECRET",
    "FEISHU_VERIFICATION_TOKEN",
    "FEISHU_ENCRYPT_KEY",
    "HIVE_WORKSPACE",
    "HIVE_MAX_ACTIVE_AGENTS",
    "HIVE_AGENT_IDLE_TIMEOUT",
    "HIVE_INTERNAL_SECRET",
    "DASHBOARD_SESSION_SECRET",
    "DASHBOARD_BASE_URL",
    "HIVE_ADMIN_USERNAME",
    "HIVE_ADMIN_PASSWORD",
    "HIVE_ADMIN_FEISHU_USER_ID",
    "OPENHIVE_INSTALL_MANAGED",
)


@dataclass(frozen=True)
class EnvLine:
    """One parsed line from an env file."""

    raw: str
    key: str | None = None
    prefix: str = ""


def _strip_quotes(value: str) -> str:
    stripped = value.strip()
    if len(stripped) >= 2 and stripped[0] == stripped[-1] and stripped[0] in {'"', "'"}:
        return stripped[1:-1]
    return stripped


def _quote(value: str) -> str:
    if value == "":
        return '""'
    if re.fullmatch(r"[A-Za-z0-9_./:@%-]+", value):
        return value
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


class EnvDocument:
    """An env file that can rewrite only the installer-managed subset."""

    def __init__(self, lines: list[EnvLine]) -> None:
        self._lines = lines
        self.values = self._build_values(lines)

    @staticmethod
    def _build_values(lines: list[EnvLine]) -> dict[str, str]:
        values: dict[str, str] = {}
        for line in lines:
            if line.key is None:
                continue
            match = _ENV_ASSIGNMENT_RE.match(line.raw)
            if match is None:
                continue
            values[line.key] = _strip_quotes(match.group("value"))
        return values

    @classmethod
    def from_path(cls, path: Path) -> EnvDocument:
        if not path.exists():
            return cls([])
        lines = [
            cls._parse_line(raw_line)
            for raw_line in path.read_text(encoding="utf-8").splitlines()
        ]
        return cls(lines)

    @staticmethod
    def _parse_line(raw_line: str) -> EnvLine:
        match = _ENV_ASSIGNMENT_RE.match(raw_line)
        if match is None:
            return EnvLine(raw=raw_line)
        return EnvLine(
            raw=raw_line,
            key=match.group("key"),
            prefix=match.group("prefix") or "",
        )

    def render(self, updates: dict[str, str]) -> str:
        output: list[str] = []
        seen: set[str] = set()
        for line in self._lines:
            if line.key is None or line.key not in updates:
                output.append(line.raw)
                continue
            output.append(f"{line.prefix}{line.key}={_quote(updates[line.key])}")
            seen.add(line.key)

        missing = [key for key in updates if key not in seen]
        if missing:
            if output and output[-1] != "":
                output.append("")
            output.append("# Managed by OpenHive installer")
            for key in missing:
                output.append(f"{key}={_quote(updates[key])}")
        return "\n".join(output) + "\n"

    def write(self, path: Path, updates: dict[str, str]) -> None:
        path.write_text(self.render(updates), encoding="utf-8")
