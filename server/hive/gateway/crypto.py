"""Symmetric encryption for secrets stored at rest (e.g. Feishu app_secret).

Uses Fernet (AES-128-CBC + HMAC-SHA256) from the `cryptography` package.
The key is derived from the DASHBOARD_SESSION_SECRET via SHA-256 so no
additional env var is required for basic deployments.
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from hive.errors import ConfigError


def _derive_fernet_key(secret: str) -> bytes:
    """Derive a 32-byte URL-safe base64 key from an arbitrary string."""
    digest = hashlib.sha256(secret.encode()).digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_secret(plaintext: str, encryption_key: str) -> str:
    """Encrypt *plaintext* and return a URL-safe base64 token."""
    f = Fernet(_derive_fernet_key(encryption_key))
    return f.encrypt(plaintext.encode()).decode()


def decrypt_secret(token: str, encryption_key: str) -> str:
    """Decrypt a token previously produced by :func:`encrypt_secret`.

    Raises:
        ConfigError: if the token is invalid or was encrypted with a different key.
    """
    f = Fernet(_derive_fernet_key(encryption_key))
    try:
        return f.decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise ConfigError("Failed to decrypt secret — key mismatch or corrupted token") from exc
