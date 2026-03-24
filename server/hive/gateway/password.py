"""Password hashing and verification using scrypt (stdlib).

Stored format: ``scrypt:<hex_salt>:<hex_hash>``
"""

from __future__ import annotations

import hashlib
import hmac
import os


def hash_password(password: str) -> str:
    """Hash *password* with a random salt using scrypt."""
    salt = os.urandom(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt:{salt.hex()}:{h.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Verify *password* against a ``scrypt:<salt>:<hash>`` string."""
    parts = stored.split(":")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False
    salt = bytes.fromhex(parts[1])
    h = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return hmac.compare_digest(h.hex(), parts[2])
