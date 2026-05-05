"""MemorySanitizer — strip credentials from MEMORY.md before sending to cloud LLM.

Maintains two memory files:
  MEMORY.md       — Cloud-safe: sanitized, sent to LLM context
  MEMORY-FULL.md  — Complete: original content, local audit only

Sanitization rules (all regex-based, < 1 ms):
  - Strip ${ENV_VAR} placeholders (never expose env var names to cloud)
  - Strip API key patterns (sk-, AKIA, ghp_, JWT headers)
  - Strip URLs containing credentials (user:pass@host)
  - Strip DB connection strings with passwords

Business content (project names, IDs, descriptions) is preserved.

Inspired by EdgeClaw's dual-track memory (ADR-31).
"""

from __future__ import annotations

import re

import structlog

logger = structlog.get_logger("hive.security.memory_sanitizer")

_REDACTED = "[REDACTED]"

_PATTERNS: list[tuple[re.Pattern, str]] = [
    # ${ENV_VAR} placeholders
    (re.compile(r"\$\{[A-Z0-9_]+\}"), _REDACTED),
    # API keys: sk-*, AKIA*, ghp_*
    (re.compile(r"\bsk-[a-zA-Z0-9\-_]{16,}"), _REDACTED),
    (re.compile(r"\bsk_live_[a-zA-Z0-9\-_]{8,}"), _REDACTED),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), _REDACTED),
    (re.compile(r"\bghp_[a-zA-Z0-9]{36}\b"), _REDACTED),
    # JWT tokens (eyJ header)
    (re.compile(r"\beyJ[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]{10,}"), _REDACTED),
    # URLs with embedded credentials (user:pass@)
    (re.compile(r"[a-zA-Z][a-zA-Z0-9+\-.]*://[^\s@]*:[^\s@]*@[^\s]+"), _REDACTED),
    # Standalone password= / secret= / api_key= patterns
    (re.compile(r"\b(password|passwd|secret|api_key|apikey|token)=[^\s&]{4,}", re.IGNORECASE), _REDACTED),
]


class MemorySanitizer:
    """Strip credentials from memory content before sending to cloud LLM."""

    def sanitize(self, text: str) -> str:
        """Return *text* with all credential patterns replaced by ``[REDACTED]``.

        Business content (names, IDs, descriptions) is preserved.
        """
        result = text
        for pattern, replacement in _PATTERNS:
            new_result, count = pattern.subn(replacement, result)
            if count:
                result = new_result
                logger.debug(
                    "memory_sanitizer.redacted",
                    pattern=pattern.pattern[:40],
                    count=count,
                )
        return result
