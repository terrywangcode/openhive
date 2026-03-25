"""Tests for Fernet-based secret encryption/decryption."""

import pytest

from hive.errors import ConfigError
from hive.gateway.crypto import decrypt_secret, encrypt_secret


def test_encrypt_decrypt_roundtrip():
    """Encrypted text decrypts back to original."""
    key = "test-encryption-key"
    plaintext = "my_super_secret_value"
    token = encrypt_secret(plaintext, key)
    assert token != plaintext  # must be different
    assert decrypt_secret(token, key) == plaintext


def test_decrypt_wrong_key_raises():
    """Decrypting with a different key raises ConfigError."""
    token = encrypt_secret("secret", "correct-key")
    with pytest.raises(ConfigError, match="key mismatch"):
        decrypt_secret(token, "wrong-key")


def test_decrypt_corrupted_token_raises():
    """Corrupted token raises ConfigError."""
    with pytest.raises(ConfigError):
        decrypt_secret("not-a-valid-fernet-token", "any-key")


def test_different_keys_produce_different_tokens():
    """Same plaintext encrypted with different keys yields different tokens."""
    t1 = encrypt_secret("secret", "key-a")
    t2 = encrypt_secret("secret", "key-b")
    assert t1 != t2
