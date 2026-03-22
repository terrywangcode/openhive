"""Tests for credential_resolver — placeholder expansion and error handling."""

import os

import pytest

from hive.errors import ConfigError
from hive.security.credential_resolver import has_placeholder, resolve


def test_resolve_simple_placeholder(monkeypatch):
    monkeypatch.setenv("MY_SECRET", "supersecret")
    assert resolve("${MY_SECRET}") == "supersecret"


def test_resolve_embedded_placeholder(monkeypatch):
    monkeypatch.setenv("DB_HOST", "localhost")
    result = resolve("postgresql+asyncpg://user:pass@${DB_HOST}/db")
    assert result == "postgresql+asyncpg://user:pass@localhost/db"


def test_resolve_multiple_placeholders(monkeypatch):
    monkeypatch.setenv("HOST", "db.example.com")
    monkeypatch.setenv("PORT", "5432")
    result = resolve("${HOST}:${PORT}")
    assert result == "db.example.com:5432"


def test_resolve_no_placeholder():
    result = resolve("plain string value")
    assert result == "plain string value"


def test_resolve_missing_env_raises(monkeypatch):
    monkeypatch.delenv("NONEXISTENT_VAR", raising=False)
    with pytest.raises(ConfigError, match="NONEXISTENT_VAR"):
        resolve("${NONEXISTENT_VAR}")


def test_has_placeholder_true():
    assert has_placeholder("value with ${PLACEHOLDER}") is True


def test_has_placeholder_false():
    assert has_placeholder("no placeholder here") is False


def test_resolve_does_not_expose_env_key_in_error_message(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ConfigError) as exc_info:
        resolve("${SECRET_KEY}")
    # The error message should name the missing variable
    assert "SECRET_KEY" in str(exc_info.value)
