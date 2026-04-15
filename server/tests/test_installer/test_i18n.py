from __future__ import annotations

import json
from pathlib import Path

from hive.installer.i18n import load_translator, resolve_language
from hive.installer.models import InstallerLanguage


def test_resolve_language_prefers_explicit_then_state_then_env(monkeypatch, tmp_path: Path) -> None:
    repo_root = tmp_path
    (repo_root / ".openhive").mkdir()
    (repo_root / ".openhive" / "install-state.json").write_text(
        json.dumps({"ui_language": "ja"}),
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENHIVE_LANG", "zh")

    assert resolve_language(InstallerLanguage.EN, repo_root) == InstallerLanguage.EN
    assert resolve_language(None, repo_root) == InstallerLanguage.JA


def test_resolve_language_falls_back_to_env_then_system(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.delenv("LC_MESSAGES", raising=False)
    monkeypatch.setenv("OPENHIVE_LANG", "zh")
    monkeypatch.setenv("LANG", "ja_JP.UTF-8")
    assert resolve_language(None, tmp_path) == InstallerLanguage.ZH

    monkeypatch.delenv("OPENHIVE_LANG")
    assert resolve_language(None, tmp_path) == InstallerLanguage.JA


def test_load_translator_uses_locale_catalogs() -> None:
    translator = load_translator(InstallerLanguage.ZH, Path.cwd())
    assert translator.t("setup.completed").startswith("OpenHive preview_local")
