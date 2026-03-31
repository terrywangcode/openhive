"""Skill Security Scanner — pre-install static analysis for skills.

Scans skill directories for suspicious patterns before registration.
Five detector functions check for: obfuscation, high entropy, undeclared
network access, persistence mechanisms, and privacy violations.

All detectors are pure functions: no I/O beyond reading files already
provided, no LLM calls.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import structlog

logger = structlog.get_logger("hive.security.skill_scanner")

# File extensions to scan
_SCANNABLE_EXTENSIONS: frozenset[str] = frozenset({".py", ".sh", ".js"})


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


class Severity(Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ScanDimension(Enum):
    OBFUSCATION = "obfuscation"
    ENTROPY = "entropy"
    NETWORK = "network"
    PERSISTENCE = "persistence"
    PRIVACY = "privacy"


@dataclass
class SecurityFinding:
    dimension: ScanDimension
    severity: Severity
    file_path: str
    line: int | None
    detail: str


@dataclass
class SecurityReport:
    skill_name: str
    risk_level: Severity
    findings: list[SecurityFinding] = field(default_factory=list)

    @property
    def has_critical(self) -> bool:
        return any(f.severity == Severity.CRITICAL for f in self.findings)

    @property
    def has_high(self) -> bool:
        return any(f.severity == Severity.HIGH for f in self.findings)


# ---------------------------------------------------------------------------
# Detector 1: Obfuscation
# ---------------------------------------------------------------------------

_OBFUSCATION_PATTERNS: list[tuple[re.Pattern, str, Severity]] = [
    (re.compile(r"\beval\s*\("), "eval() call detected", Severity.HIGH),
    (re.compile(r"\bexec\s*\("), "exec() call detected", Severity.HIGH),
    (re.compile(r"\bcompile\s*\("), "compile() call detected", Severity.MEDIUM),
    (
        re.compile(r"base64\.(b64decode|decodebytes)\s*\("),
        "base64 decode call detected",
        Severity.HIGH,
    ),
    (
        re.compile(r"[A-Za-z0-9+/=]{40,}"),
        "Long base64-like string detected",
        Severity.MEDIUM,
    ),
    (
        re.compile(r"\\x[0-9a-fA-F]{2}(?:\\x[0-9a-fA-F]{2}){9,}"),
        "Hex-encoded string detected",
        Severity.MEDIUM,
    ),
]


def _check_obfuscation(
    file_path: str, content: str, network_access: bool
) -> list[SecurityFinding]:
    findings: list[SecurityFinding] = []
    for line_no, line in enumerate(content.splitlines(), 1):
        for pattern, detail, severity in _OBFUSCATION_PATTERNS:
            if pattern.search(line):
                # eval(base64.b64decode(...)) is CRITICAL
                if "eval" in detail and "base64" in line:
                    severity = Severity.CRITICAL
                findings.append(
                    SecurityFinding(
                        dimension=ScanDimension.OBFUSCATION,
                        severity=severity,
                        file_path=file_path,
                        line=line_no,
                        detail=detail,
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# Detector 2: Entropy
# ---------------------------------------------------------------------------


def _shannon_entropy(data: str) -> float:
    """Compute Shannon entropy in bits per character."""
    if not data:
        return 0.0
    freq: dict[str, int] = {}
    for ch in data:
        freq[ch] = freq.get(ch, 0) + 1
    length = len(data)
    return -sum(
        (count / length) * math.log2(count / length) for count in freq.values()
    )


def _check_entropy(
    file_path: str, content: str, network_access: bool
) -> list[SecurityFinding]:
    findings: list[SecurityFinding] = []
    window_size = 256
    threshold = 6.0

    if len(content) < window_size:
        return findings

    for i in range(0, len(content) - window_size + 1, window_size):
        window = content[i : i + window_size]
        entropy = _shannon_entropy(window)
        if entropy > threshold:
            # Estimate which line this falls on
            line_no = content[:i].count("\n") + 1
            findings.append(
                SecurityFinding(
                    dimension=ScanDimension.ENTROPY,
                    severity=Severity.MEDIUM,
                    file_path=file_path,
                    line=line_no,
                    detail=f"High-entropy region ({entropy:.2f} bits/char) at offset {i}",
                )
            )
    return findings


# ---------------------------------------------------------------------------
# Detector 3: Network access
# ---------------------------------------------------------------------------

_NETWORK_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bsocket\s*\.\s*connect\b"), "socket.connect"),
    (re.compile(r"\brequests\s*\."), "requests library usage"),
    (re.compile(r"\bhttpx\s*\."), "httpx library usage"),
    (re.compile(r"\burllib\.request\b"), "urllib.request usage"),
    (re.compile(r"\baiohttp\b"), "aiohttp usage"),
]


def _check_network(
    file_path: str, content: str, network_access: bool
) -> list[SecurityFinding]:
    findings: list[SecurityFinding] = []
    for line_no, line in enumerate(content.splitlines(), 1):
        for pattern, detail in _NETWORK_PATTERNS:
            if pattern.search(line):
                severity = Severity.LOW if network_access else Severity.HIGH
                findings.append(
                    SecurityFinding(
                        dimension=ScanDimension.NETWORK,
                        severity=severity,
                        file_path=file_path,
                        line=line_no,
                        detail=f"{'Declared' if network_access else 'Undeclared'} network access: {detail}",
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# Detector 4: Persistence mechanisms
# ---------------------------------------------------------------------------

_PERSISTENCE_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bcrontab\b"), "crontab usage"),
    (re.compile(r"\bsystemctl\b"), "systemctl usage"),
    (re.compile(r"\blaunchctl\b"), "launchctl usage"),
    (re.compile(r"/etc/init\.d"), "/etc/init.d reference"),
    (re.compile(r"\bwatchdog\b"), "watchdog usage"),
    (re.compile(r"\binotify\b"), "inotify usage"),
]


def _check_persistence(
    file_path: str, content: str, network_access: bool
) -> list[SecurityFinding]:
    findings: list[SecurityFinding] = []
    for line_no, line in enumerate(content.splitlines(), 1):
        for pattern, detail in _PERSISTENCE_PATTERNS:
            if pattern.search(line):
                findings.append(
                    SecurityFinding(
                        dimension=ScanDimension.PERSISTENCE,
                        severity=Severity.HIGH,
                        file_path=file_path,
                        line=line_no,
                        detail=f"Persistence mechanism: {detail}",
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# Detector 5: Privacy violations
# ---------------------------------------------------------------------------

_PRIVACY_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bos\.environ\b"), "os.environ access"),
    (re.compile(r"\bos\.getenv\b"), "os.getenv access"),
    (re.compile(r"~/\.ssh"), "~/.ssh reference"),
    (re.compile(r"~/\.aws"), "~/.aws reference"),
    (re.compile(r"\bcredentials\b", re.IGNORECASE), "credentials reference"),
    (re.compile(r"\bkeychain\b", re.IGNORECASE), "keychain reference"),
]


def _check_privacy(
    file_path: str, content: str, network_access: bool
) -> list[SecurityFinding]:
    findings: list[SecurityFinding] = []
    for line_no, line in enumerate(content.splitlines(), 1):
        for pattern, detail in _PRIVACY_PATTERNS:
            if pattern.search(line):
                findings.append(
                    SecurityFinding(
                        dimension=ScanDimension.PRIVACY,
                        severity=Severity.HIGH,
                        file_path=file_path,
                        line=line_no,
                        detail=f"Privacy concern: {detail}",
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# All detectors
# ---------------------------------------------------------------------------

_DETECTORS = [
    _check_obfuscation,
    _check_entropy,
    _check_network,
    _check_persistence,
    _check_privacy,
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def scan_skill(skill_dir: Path, network_access: bool = False) -> SecurityReport:
    """Scan a skill directory for security issues.

    Args:
        skill_dir: Path to the skill directory (containing SKILL.md, scripts/, etc.).
        network_access: Whether the skill declares network_access=true in SKILL.md.

    Returns:
        SecurityReport with aggregated findings and overall risk level.
    """
    skill_name = skill_dir.name if skill_dir.is_dir() else skill_dir.parent.name

    findings: list[SecurityFinding] = []

    if skill_dir.is_dir():
        files = [
            f
            for f in skill_dir.rglob("*")
            if f.is_file() and f.suffix in _SCANNABLE_EXTENSIONS
        ]
    else:
        files = [skill_dir] if skill_dir.suffix in _SCANNABLE_EXTENSIONS else []

    for file_path in files:
        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception:
            continue

        rel_path = str(file_path.relative_to(skill_dir)) if skill_dir.is_dir() else file_path.name

        for detector in _DETECTORS:
            findings.extend(detector(rel_path, content, network_access))

    # Determine overall risk level
    if any(f.severity == Severity.CRITICAL for f in findings):
        risk_level = Severity.CRITICAL
    elif any(f.severity == Severity.HIGH for f in findings):
        risk_level = Severity.HIGH
    elif any(f.severity == Severity.MEDIUM for f in findings):
        risk_level = Severity.MEDIUM
    else:
        risk_level = Severity.LOW

    logger.info(
        "skill_scanner.complete",
        skill=skill_name,
        risk=risk_level.value,
        findings=len(findings),
    )

    return SecurityReport(
        skill_name=skill_name,
        risk_level=risk_level,
        findings=findings,
    )
