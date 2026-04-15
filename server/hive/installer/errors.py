"""Typed installer exceptions with stable machine-readable error codes."""

from __future__ import annotations

from hive.errors import HiveError


class InstallerError(HiveError):
    """Installer command failure with a stable English error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code

