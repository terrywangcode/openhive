"""Locale resolution and message catalogs for installer-facing CLI output."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from hive.installer.models import InstallerLanguage


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _read_persisted_language(repo_root: Path) -> InstallerLanguage | None:
    state_path = repo_root / ".openhive" / "install-state.json"
    if not state_path.exists():
        return None
    try:
        payload = json.loads(state_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    raw_value = str(payload.get("ui_language", "")).strip().lower()
    if raw_value in {item.value for item in InstallerLanguage}:
        return InstallerLanguage(raw_value)
    return None


def _infer_system_language() -> InstallerLanguage | None:
    locale_value = (
        os.environ.get("LC_ALL")
        or os.environ.get("LC_MESSAGES")
        or os.environ.get("LANG")
        or ""
    ).lower()
    if locale_value.startswith("zh"):
        return InstallerLanguage.ZH
    if locale_value.startswith("ja"):
        return InstallerLanguage.JA
    if locale_value.startswith("en"):
        return InstallerLanguage.EN
    return None


def resolve_language(explicit: InstallerLanguage | None, repo_root: Path) -> InstallerLanguage:
    """Resolve installer language from explicit override, state, env, locale, then English."""

    if explicit is not None:
        return explicit
    persisted = _read_persisted_language(repo_root)
    if persisted is not None:
        return persisted
    env_value = os.environ.get("OPENHIVE_LANG", "").strip().lower()
    if env_value in {item.value for item in InstallerLanguage}:
        return InstallerLanguage(env_value)
    inferred = _infer_system_language()
    if inferred is not None:
        return inferred
    return InstallerLanguage.EN


@dataclass(frozen=True)
class Translator:
    """Small JSON-backed translator with English fallback."""

    language: InstallerLanguage
    messages: dict[str, str]
    fallback_messages: dict[str, str]

    def t(self, key: str, **kwargs: object) -> str:
        template = self.messages.get(key) or self.fallback_messages.get(key) or key
        return template.format(**kwargs)


def load_translator(language: InstallerLanguage, repo_root: Path) -> Translator:
    """Load the requested locale catalog, falling back to English keys when needed."""

    catalog_root = repo_root / "scripts" / "locales"
    if not catalog_root.exists():
        catalog_root = _default_repo_root() / "scripts" / "locales"
    fallback_messages = _load_catalog(catalog_root / "en.json")
    if language == InstallerLanguage.EN:
        messages = fallback_messages
    else:
        messages = _load_catalog(catalog_root / f"{language.value}.json")
    return Translator(language=language, messages=messages, fallback_messages=fallback_messages)


def _load_catalog(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))
