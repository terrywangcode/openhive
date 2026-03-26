"""Tests for SlidingWindowLimiter and GatewayRateLimiter."""

from __future__ import annotations

import time

from hive.gateway.rate_limiter import GatewayRateLimiter, SlidingWindowLimiter

# ---------------------------------------------------------------------------
# SlidingWindowLimiter
# ---------------------------------------------------------------------------


def test_sliding_window_allows_up_to_limit():
    limiter = SlidingWindowLimiter(limit=3, window_seconds=60)
    assert limiter.is_allowed("user1") is True
    assert limiter.is_allowed("user1") is True
    assert limiter.is_allowed("user1") is True
    # 4th request should be denied
    assert limiter.is_allowed("user1") is False


def test_sliding_window_different_keys_are_independent():
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60)
    assert limiter.is_allowed("alice") is True
    assert limiter.is_allowed("alice") is False
    # Different key is unaffected
    assert limiter.is_allowed("bob") is True


def test_sliding_window_entries_expire_after_window(monkeypatch):
    limiter = SlidingWindowLimiter(limit=2, window_seconds=10)

    # Fill the window
    assert limiter.is_allowed("k") is True
    assert limiter.is_allowed("k") is True
    assert limiter.is_allowed("k") is False  # limit reached

    # Advance clock beyond window
    original_monotonic = time.monotonic
    monkeypatch.setattr(time, "monotonic", lambda: original_monotonic() + 11)

    # Entries have expired — allowed again
    assert limiter.is_allowed("k") is True


def test_sliding_window_retry_after_is_positive_when_limited():
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60)
    limiter.is_allowed("user")
    limiter.is_allowed("user")  # now limited
    assert limiter.retry_after("user") > 0


def test_sliding_window_retry_after_unknown_key_is_zero():
    limiter = SlidingWindowLimiter(limit=5, window_seconds=60)
    assert limiter.retry_after("unknown") == 0


def test_sliding_window_zero_limit_always_denies():
    limiter = SlidingWindowLimiter(limit=0, window_seconds=60)
    assert limiter.is_allowed("any") is False


# ---------------------------------------------------------------------------
# GatewayRateLimiter
# ---------------------------------------------------------------------------


def test_gateway_limiter_per_user():
    gl = GatewayRateLimiter(user_limit=2, group_limit=100)
    assert gl.check_user("sender_1") is True
    assert gl.check_user("sender_1") is True
    assert gl.check_user("sender_1") is False


def test_gateway_limiter_per_group():
    gl = GatewayRateLimiter(user_limit=100, group_limit=2)
    assert gl.check_group("oc_chat1") is True
    assert gl.check_group("oc_chat1") is True
    assert gl.check_group("oc_chat1") is False


def test_gateway_limiter_user_and_group_independent():
    gl = GatewayRateLimiter(user_limit=1, group_limit=1)
    assert gl.check_user("u1") is True
    assert gl.check_user("u1") is False  # user exhausted
    # Group is independent
    assert gl.check_group("g1") is True
    assert gl.check_group("g1") is False


def test_gateway_limiter_retry_after():
    gl = GatewayRateLimiter(user_limit=1, group_limit=1)
    gl.check_user("u1")
    assert gl.user_retry_after("u1") > 0
    gl.check_group("g1")
    assert gl.group_retry_after("g1") > 0
