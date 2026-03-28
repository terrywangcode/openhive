"""MessageClassifier — rule-based S1/S2/S3 message sensitivity gate.

Classifies incoming group messages before they enter the Scout's LLM context.
All rules are regex-based, evaluated in < 1 ms, with no external calls.

Levels:
  S1 (safe)       — No sensitive patterns; message passes through unchanged.
  S2 (has PII)    — Phone numbers, email addresses, or ID numbers detected;
                    message is sanitized (PII replaced with [REDACTED]) before
                    being forwarded to Scout.
  S3 (sensitive)  — API keys, secrets, DB credentials, certificates detected;
                    message is rejected entirely and PM is notified.

S3 takes precedence over S2 when both patterns are present.

Inspired by EdgeClaw's two-phase detection engine (ADR-31).
Phase 2 (LLM-based semantic detection) is deferred to v2.0.
"""

from __future__ import annotations

import re

import structlog

logger = structlog.get_logger("hive.security.message_classifier")

# ---------------------------------------------------------------------------
# S3 — Sensitive patterns (reject outright)
# ---------------------------------------------------------------------------

_S3_PATTERNS: list[re.Pattern] = [
    # OpenAI / Anthropic / generic sk- API keys
    re.compile(r"\bsk-[a-zA-Z0-9\-_]{16,}", re.IGNORECASE),
    # AWS access key IDs
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    # JWT tokens (three base64url segments)
    re.compile(r"eyJ[a-zA-Z0-9_-]+\.eyJ[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+"),
    # PostgreSQL / MySQL / generic DB connection strings
    re.compile(
        r"(postgresql|postgres|mysql|mongodb|redis|sqlite)://[^\s]{5,}",
        re.IGNORECASE,
    ),
    # PEM certificate / private key headers
    re.compile(r"-----BEGIN [A-Z ]+-----"),
    # Generic "password=value" or "secret=value" patterns (in URLs or configs)
    re.compile(r"\b(password|passwd|secret|api_key|apikey|token)=[^\s&]{4,}", re.IGNORECASE),
    # GitHub PAT tokens
    re.compile(r"\bghp_[a-zA-Z0-9]{36}\b"),
]

# ---------------------------------------------------------------------------
# S2 — PII patterns (sanitize and forward)
# ---------------------------------------------------------------------------

_S2_PATTERNS: list[tuple[re.Pattern, str]] = [
    # Chinese mobile phone (1xx-xxxx-xxxx or 1xxxxxxxxxx)
    (re.compile(r"1[3-9]\d[-\s]?\d{4}[-\s]?\d{4}"), "[REDACTED-PHONE]"),
    # Email addresses
    (re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"), "[REDACTED-EMAIL]"),
    # Chinese national ID (18 digits, last may be X)
    (re.compile(r"\b\d{17}[\dXx]\b"), "[REDACTED-ID]"),
    # International phone numbers (E.164 style)
    (re.compile(r"\+\d{1,3}[\s\-]?\d{6,14}"), "[REDACTED-PHONE]"),
]


class MessageClassifier:
    """Classify a single message text into S1 / S2 / S3."""

    def classify(self, text: str) -> tuple[str, str]:
        """Classify *text* and return (level, sanitized_text).

        Returns:
            (level, sanitized): where level is 'S1', 'S2', or 'S3'.
            For S1: sanitized == text (unchanged).
            For S2: sanitized has PII replaced with [REDACTED-*] tokens.
            For S3: sanitized == '' (caller must not use the content).
        """
        # S3 check first (highest priority)
        for pattern in _S3_PATTERNS:
            if pattern.search(text):
                logger.warning(
                    "classifier.s3_blocked",
                    pattern=pattern.pattern[:40],
                    text_preview=text[:60],
                )
                return "S3", ""

        # S2 check — collect all PII substitutions
        sanitized = text
        found_pii = False
        for pattern, replacement in _S2_PATTERNS:
            new_text, count = pattern.subn(replacement, sanitized)
            if count:
                sanitized = new_text
                found_pii = True

        if found_pii:
            logger.info("classifier.s2_sanitized", text_preview=text[:60])
            return "S2", sanitized

        return "S1", text
