"""CLI entry point for the preview-local OpenHive installer lifecycle."""

from __future__ import annotations

import argparse
import sys
from getpass import getpass
from pathlib import Path

from hive.installer.errors import InstallerError
from hive.installer.i18n import load_translator, resolve_language
from hive.installer.models import (
    ConfigCategory,
    ConfigOptions,
    InstallerLanguage,
    ReconfigureOptions,
    SetupOptions,
)
from hive.installer.service import InstallerService


def _language(value: str) -> InstallerLanguage:
    try:
        return InstallerLanguage(value)
    except ValueError as exc:  # pragma: no cover - argparse guards the choices
        raise argparse.ArgumentTypeError(f"Unsupported language: {value}") from exc


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="OpenHive preview-local installer lifecycle")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd(), help="Path to the OpenHive repo root")
    parser.add_argument("--lang", type=_language, choices=[item.value for item in InstallerLanguage], default=None)
    subparsers = parser.add_subparsers(dest="command", required=True)

    setup = subparsers.add_parser("setup", help="Run first-time preview-local setup")
    setup.add_argument("--admin-username", default="admin")
    setup.add_argument("--admin-password")
    setup.add_argument("--dashboard-port", type=int, default=3000)
    setup.add_argument("--api-port", type=int, default=8080)
    setup.add_argument("--postgres-port", type=int, default=5432)
    setup.add_argument("--db-password")
    setup.add_argument("--anthropic-api-key", default="")
    setup.add_argument("--openai-api-key", default="")
    setup.add_argument("--deepseek-api-key", default="")
    setup.add_argument("--qwen-api-key", default="")
    setup.add_argument("--feishu-app-id", default="")
    setup.add_argument("--feishu-app-secret", default="")
    setup.add_argument("--feishu-verification-token", default="")
    setup.add_argument("--feishu-encrypt-key", default="")
    setup.add_argument("--skip-postgres-start", action="store_true")
    setup.add_argument("--skip-migrate", action="store_true")

    config = subparsers.add_parser("config", help="Apply a partial config update")
    config.add_argument("--category", required=True, choices=[item.value for item in ConfigCategory])
    config.add_argument("--admin-username")
    config.add_argument("--admin-password")
    config.add_argument("--admin-feishu-user-id")
    config.add_argument("--dashboard-port", type=int)
    config.add_argument("--api-port", type=int)
    config.add_argument("--postgres-port", type=int)
    config.add_argument("--db-password")
    config.add_argument("--anthropic-api-key")
    config.add_argument("--openai-api-key")
    config.add_argument("--deepseek-api-key")
    config.add_argument("--qwen-api-key")
    config.add_argument("--feishu-app-id")
    config.add_argument("--feishu-app-secret")
    config.add_argument("--feishu-verification-token")
    config.add_argument("--feishu-encrypt-key")
    config.add_argument("--hive-workspace")
    config.add_argument("--hive-max-active-agents", type=int)
    config.add_argument("--hive-agent-idle-timeout", type=int)
    config.add_argument("--hive-internal-secret")
    config.add_argument("--dashboard-base-url")
    config.add_argument("--dashboard-session-secret")
    config.add_argument("--yes", action="store_true", help="Confirm risky config changes")
    config.add_argument("--dry-run", action="store_true", help="Show the config diff without writing files")

    reconfigure = subparsers.add_parser("reconfigure", help="Replay setup using current values as defaults")
    reconfigure.add_argument("--admin-username")
    reconfigure.add_argument("--admin-password")
    reconfigure.add_argument("--admin-feishu-user-id")
    reconfigure.add_argument("--dashboard-port", type=int)
    reconfigure.add_argument("--api-port", type=int)
    reconfigure.add_argument("--postgres-port", type=int)
    reconfigure.add_argument("--db-password")
    reconfigure.add_argument("--anthropic-api-key")
    reconfigure.add_argument("--openai-api-key")
    reconfigure.add_argument("--deepseek-api-key")
    reconfigure.add_argument("--qwen-api-key")
    reconfigure.add_argument("--feishu-app-id")
    reconfigure.add_argument("--feishu-app-secret")
    reconfigure.add_argument("--feishu-verification-token")
    reconfigure.add_argument("--feishu-encrypt-key")
    reconfigure.add_argument("--hive-workspace")
    reconfigure.add_argument("--hive-max-active-agents", type=int)
    reconfigure.add_argument("--hive-agent-idle-timeout", type=int)
    reconfigure.add_argument("--hive-internal-secret")
    reconfigure.add_argument("--dashboard-base-url")
    reconfigure.add_argument("--api-base-url")
    reconfigure.add_argument("--dashboard-session-secret")
    reconfigure.add_argument("--yes", action="store_true", help="Confirm the full setup replay")
    reconfigure.add_argument("--dry-run", action="store_true", help="Show the reconfigure diff without writing files")
    reconfigure.add_argument("--skip-postgres-start", action="store_true")
    reconfigure.add_argument("--skip-migrate", action="store_true")

    subparsers.add_parser("status", help="Show a read-only install snapshot")
    subparsers.add_parser("doctor", help="Run read-only diagnostics")
    update = subparsers.add_parser("update", help="Run the conservative preview-local update flow")
    update.add_argument("--yes", action="store_true", help="Confirm the update flow")
    update.add_argument("--skip-migrate", action="store_true")

    uninstall = subparsers.add_parser("uninstall", help="Mark the install inactive and preserve data by default")
    uninstall.add_argument("--yes", action="store_true", help="Confirm the uninstall flow")

    purge = subparsers.add_parser("purge", help="Remove only managed local resources after typed confirmation")
    purge.add_argument(
        "--confirm",
        default="",
        help="Typed confirmation string. Must equal 'PURGE OPENHIVE'.",
    )
    return parser


def _resolve_admin_password(args: argparse.Namespace) -> str:
    if args.admin_password:
        return args.admin_password
    if not sys.stdin.isatty():
        raise InstallerError(
            "OH-SETUP-006",
            "Missing admin password. Pass `--admin-password` when running non-interactively.",
        )
    return getpass("Admin password: ")


def _emit(message: str) -> None:
    sys.stdout.write(f"{message}\n")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    service = InstallerService()
    repo_root = args.repo_root.resolve()
    resolved_language = resolve_language(args.lang, repo_root)
    translator = load_translator(resolved_language, repo_root)
    try:
        if args.command == "setup":
            result = service.setup(
                SetupOptions(
                    repo_root=repo_root,
                    ui_language=resolved_language,
                    admin_username=args.admin_username,
                    admin_password=_resolve_admin_password(args),
                    dashboard_port=args.dashboard_port,
                    api_port=args.api_port,
                    postgres_port=args.postgres_port,
                    db_password=args.db_password,
                    anthropic_api_key=args.anthropic_api_key,
                    openai_api_key=args.openai_api_key,
                    deepseek_api_key=args.deepseek_api_key,
                    qwen_api_key=args.qwen_api_key,
                    feishu_app_id=args.feishu_app_id,
                    feishu_app_secret=args.feishu_app_secret,
                    feishu_verification_token=args.feishu_verification_token,
                    feishu_encrypt_key=args.feishu_encrypt_key,
                    skip_postgres_start=args.skip_postgres_start,
                    skip_migrate=args.skip_migrate,
                )
            )
            _emit(translator.t("setup.completed"))
            _emit(translator.t("setup.dashboard_url", url=result.install_state.dashboard_url))
            _emit(translator.t("setup.api_url", url=result.install_state.api_url))
            if result.warnings:
                _emit(translator.t("common.warnings"))
                for warning in result.warnings:
                    _emit(f"- {warning}")
            _emit(translator.t("common.next_steps"))
            for step in result.next_steps:
                _emit(f"- {step}")
            return 0
        if args.command == "config":
            result = service.configure(
                ConfigOptions(
                    repo_root=repo_root,
                    category=ConfigCategory(args.category),
                    ui_language=(
                        InstallerLanguage(args.lang)
                        if args.category == ConfigCategory.LANGUAGE and args.lang
                        else None
                    ),
                    admin_username=args.admin_username,
                    admin_password=args.admin_password,
                    admin_feishu_user_id=args.admin_feishu_user_id,
                    dashboard_port=args.dashboard_port,
                    api_port=args.api_port,
                    postgres_port=args.postgres_port,
                    anthropic_api_key=args.anthropic_api_key,
                    openai_api_key=args.openai_api_key,
                    deepseek_api_key=args.deepseek_api_key,
                    qwen_api_key=args.qwen_api_key,
                    feishu_app_id=args.feishu_app_id,
                    feishu_app_secret=args.feishu_app_secret,
                    feishu_verification_token=args.feishu_verification_token,
                    feishu_encrypt_key=args.feishu_encrypt_key,
                    hive_workspace=args.hive_workspace,
                    hive_max_active_agents=args.hive_max_active_agents,
                    hive_agent_idle_timeout=args.hive_agent_idle_timeout,
                    hive_internal_secret=args.hive_internal_secret,
                    dashboard_base_url=args.dashboard_base_url,
                    dashboard_session_secret=args.dashboard_session_secret,
                    assume_yes=args.yes,
                    dry_run=args.dry_run,
                )
            )
            if result.diff_lines:
                _emit(translator.t("common.diff"))
                for line in result.diff_lines:
                    _emit(line)
            if not result.changed_fields:
                _emit(translator.t("common.no_config_changes"))
                return 0
            _emit(translator.t("config.updated") if result.applied else translator.t("config.diff_only"))
            _emit(translator.t("common.changed_fields"))
            for field in result.changed_fields:
                _emit(f"- {field}")
            if result.backups:
                _emit(translator.t("common.backups"))
                for backup in result.backups:
                    _emit(f"- {backup.source} -> {backup.backup}")
            return 0
        if args.command == "reconfigure":
            result = service.reconfigure(
                ReconfigureOptions(
                    repo_root=repo_root,
                    ui_language=InstallerLanguage(args.lang) if args.lang else None,
                    admin_username=args.admin_username,
                    admin_password=args.admin_password,
                    admin_feishu_user_id=args.admin_feishu_user_id,
                    dashboard_port=args.dashboard_port,
                    api_port=args.api_port,
                    postgres_port=args.postgres_port,
                    db_password=args.db_password,
                    anthropic_api_key=args.anthropic_api_key,
                    openai_api_key=args.openai_api_key,
                    deepseek_api_key=args.deepseek_api_key,
                    qwen_api_key=args.qwen_api_key,
                    feishu_app_id=args.feishu_app_id,
                    feishu_app_secret=args.feishu_app_secret,
                    feishu_verification_token=args.feishu_verification_token,
                    feishu_encrypt_key=args.feishu_encrypt_key,
                    hive_workspace=args.hive_workspace,
                    hive_max_active_agents=args.hive_max_active_agents,
                    hive_agent_idle_timeout=args.hive_agent_idle_timeout,
                    hive_internal_secret=args.hive_internal_secret,
                    dashboard_base_url=args.dashboard_base_url,
                    api_base_url=args.api_base_url,
                    dashboard_session_secret=args.dashboard_session_secret,
                    assume_yes=args.yes,
                    dry_run=args.dry_run,
                    skip_postgres_start=args.skip_postgres_start,
                    skip_migrate=args.skip_migrate,
                )
            )
            if result.diff_lines:
                _emit(translator.t("common.diff"))
                for line in result.diff_lines:
                    _emit(line)
            if not result.changed_fields:
                _emit(translator.t("common.no_reconfigure_changes"))
                return 0
            _emit(
                translator.t("reconfigure.updated")
                if result.applied
                else translator.t("reconfigure.diff_only")
            )
            _emit(translator.t("common.changed_fields"))
            for field in result.changed_fields:
                _emit(f"- {field}")
            if result.backups:
                _emit(translator.t("common.backups"))
                for backup in result.backups:
                    _emit(f"- {backup.source} -> {backup.backup}")
            return 0
        if args.command == "status":
            result = service.status(repo_root)
            _emit(translator.t("status.title"))
            _emit(translator.t("status.installed", value=result.installed))
            _emit(translator.t("status.install_mode", value=result.install_mode))
            _emit(translator.t("status.database_mode", value=result.database_mode))
            _emit(translator.t("status.dashboard", value=result.dashboard_url or "not configured"))
            _emit(translator.t("status.api", value=result.api_url or "not configured"))
            _emit(
                translator.t(
                    "status.readiness",
                    postgres=result.readiness.postgres,
                    api=result.readiness.api,
                    dashboard=result.readiness.dashboard,
                )
            )
            _emit(
                translator.t(
                    "status.config",
                    llm=result.config.llm_configured,
                    feishu=result.config.feishu_configured,
                    language=result.config.language,
                )
            )
            if result.warnings:
                _emit(translator.t("common.warnings"))
                for warning in result.warnings:
                    _emit(f"- {warning}")
            if result.next_steps:
                _emit(translator.t("common.next_steps"))
                for step in result.next_steps:
                    _emit(f"- {step}")
            return 0
        if args.command == "doctor":
            result = service.doctor(repo_root)
            _emit(translator.t("doctor.title"))
            for check in result.checks:
                line = f"- [{check.status}] {check.check_id}: {check.summary}"
                if check.remediation:
                    line += f" Next: {check.remediation}"
                _emit(line)
            return 1 if result.has_errors else 0
        if args.command == "update":
            result = service.update_installation(repo_root, assume_yes=args.yes, skip_migrate=args.skip_migrate)
            _emit(translator.t("update.completed"))
            if result.backups:
                _emit(translator.t("common.backups"))
                for backup in result.backups:
                    _emit(f"- {backup.source} -> {backup.backup}")
            _emit(translator.t("common.actions"))
            for action in result.actions:
                _emit(f"- {action}")
            return 0
        if args.command == "uninstall":
            result = service.uninstall_installation(repo_root, assume_yes=args.yes)
            _emit(translator.t("uninstall.completed"))
            if result.backups:
                _emit(translator.t("common.backups"))
                for backup in result.backups:
                    _emit(f"- {backup.source} -> {backup.backup}")
            _emit(translator.t("common.actions"))
            for action in result.actions:
                _emit(f"- {action}")
            return 0
        if args.command == "purge":
            result = service.purge_installation(repo_root, confirmation=args.confirm)
            _emit(translator.t("purge.completed"))
            if result.backups:
                _emit(translator.t("common.backups"))
                for backup in result.backups:
                    _emit(f"- {backup.source} -> {backup.backup}")
            _emit(translator.t("common.actions"))
            for action in result.actions:
                _emit(f"- {action}")
            return 0
        parser.error(f"Unsupported command: {args.command}")
    except InstallerError as exc:
        _emit(f"{translator.t('common.error')} [{exc.code}] {exc}")
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
