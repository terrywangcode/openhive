#!/usr/bin/env python3
"""Render and apply the narrow preview Kubernetes install surface."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from string import Template

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_K8S_ROOT = REPO_ROOT / "deploy" / "k8s"

REQUIRED_KEYS = (
    "DATABASE_URL",
    "DASHBOARD_SESSION_SECRET",
    "HIVE_INTERNAL_SECRET",
    "HIVE_ADMIN_USERNAME",
    "HIVE_ADMIN_PASSWORD",
    "OPENHIVE_GATEWAY_IMAGE",
    "OPENHIVE_DASHBOARD_IMAGE",
    "OPENHIVE_AGENT_IMAGE",
    "OPENHIVE_SANDBOX_IMAGE",
    "OPENHIVE_INGRESS_HOST",
    "OPENHIVE_INGRESS_TLS_SECRET",
)


@dataclass(frozen=True)
class PreviewInstallerConfig:
    database_url: str
    dashboard_session_secret: str
    gateway_internal_secret: str
    admin_username: str
    admin_password: str
    gateway_image: str
    dashboard_image: str
    agent_image: str
    sandbox_image: str
    pipeline_image: str
    ingress_host: str
    ingress_tls_secret: str
    ingress_class: str
    cert_manager_cluster_issuer: str

    @classmethod
    def from_mapping(cls, values: dict[str, str]) -> "PreviewInstallerConfig":
        missing = [key for key in REQUIRED_KEYS if not values.get(key, "").strip()]
        if missing:
            formatted = ", ".join(sorted(missing))
            raise ValueError(f"Missing required preview installer values: {formatted}")

        pipeline_image = values.get("OPENHIVE_PIPELINE_IMAGE", "").strip() or values["OPENHIVE_SANDBOX_IMAGE"].strip()
        ingress_class = values.get("OPENHIVE_INGRESS_CLASS", "").strip() or "nginx"
        cert_manager_cluster_issuer = (
            values.get("OPENHIVE_CERT_MANAGER_CLUSTER_ISSUER", "").strip() or "letsencrypt-prod"
        )
        return cls(
            database_url=values["DATABASE_URL"].strip(),
            dashboard_session_secret=values["DASHBOARD_SESSION_SECRET"].strip(),
            gateway_internal_secret=values["HIVE_INTERNAL_SECRET"].strip(),
            admin_username=values["HIVE_ADMIN_USERNAME"].strip(),
            admin_password=values["HIVE_ADMIN_PASSWORD"].strip(),
            gateway_image=values["OPENHIVE_GATEWAY_IMAGE"].strip(),
            dashboard_image=values["OPENHIVE_DASHBOARD_IMAGE"].strip(),
            agent_image=values["OPENHIVE_AGENT_IMAGE"].strip(),
            sandbox_image=values["OPENHIVE_SANDBOX_IMAGE"].strip(),
            pipeline_image=pipeline_image,
            ingress_host=values["OPENHIVE_INGRESS_HOST"].strip(),
            ingress_tls_secret=values["OPENHIVE_INGRESS_TLS_SECRET"].strip(),
            ingress_class=ingress_class,
            cert_manager_cluster_issuer=cert_manager_cluster_issuer,
        )

    def template_mapping(self) -> dict[str, str]:
        return {
            "DATABASE_URL": self.database_url,
            "DASHBOARD_SESSION_SECRET": self.dashboard_session_secret,
            "HIVE_INTERNAL_SECRET": self.gateway_internal_secret,
            "HIVE_ADMIN_USERNAME": self.admin_username,
            "HIVE_ADMIN_PASSWORD": self.admin_password,
            "OPENHIVE_GATEWAY_IMAGE": self.gateway_image,
            "OPENHIVE_DASHBOARD_IMAGE": self.dashboard_image,
            "OPENHIVE_AGENT_IMAGE": self.agent_image,
            "OPENHIVE_SANDBOX_IMAGE": self.sandbox_image,
            "OPENHIVE_PIPELINE_IMAGE": self.pipeline_image,
            "OPENHIVE_INGRESS_HOST": self.ingress_host,
            "OPENHIVE_INGRESS_TLS_SECRET": self.ingress_tls_secret,
            "OPENHIVE_INGRESS_CLASS": self.ingress_class,
            "OPENHIVE_CERT_MANAGER_CLUSTER_ISSUER": self.cert_manager_cluster_issuer,
        }


@dataclass(frozen=True)
class RenderedPreviewLayout:
    root: Path
    secret_manifest: Path
    migration_kustomization_dir: Path
    runtime_kustomization_dir: Path

    @property
    def namespace_manifests(self) -> list[Path]:
        base_dir = self.root / "deploy" / "k8s" / "base"
        return [
            base_dir / "namespace-openhive.yaml",
            base_dir / "namespace-hive-agents.yaml",
            base_dir / "namespace-hive-sandbox.yaml",
        ]


def _parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            raise ValueError(f"Invalid env file line: {raw_line!r}")
        key, raw_value = line.split("=", 1)
        key = key.strip()
        value = raw_value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key] = value
    return values


def _load_config(env_file: Path) -> PreviewInstallerConfig:
    values = _parse_env_file(env_file)
    for key, value in os.environ.items():
        if (key in REQUIRED_KEYS or key.startswith("OPENHIVE_") or key.startswith("HIVE_")) and not values.get(
            key, ""
        ).strip():
            values[key] = value
    return PreviewInstallerConfig.from_mapping(values)


def _render_templates(config: PreviewInstallerConfig, *, output_dir: Path) -> RenderedPreviewLayout:
    if output_dir.exists():
        raise FileExistsError(f"Refusing to overwrite existing render output: {output_dir}")

    deploy_root = output_dir / "deploy" / "k8s"
    shutil.copytree(DEPLOY_K8S_ROOT, deploy_root)
    mapping = config.template_mapping()
    preview_root = deploy_root / "preview-installer"
    for template_path in preview_root.rglob("*.tmpl"):
        rendered_path = template_path.with_suffix("")
        template = Template(template_path.read_text(encoding="utf-8"))
        rendered_path.write_text(template.substitute(mapping), encoding="utf-8")

    return RenderedPreviewLayout(
        root=output_dir,
        secret_manifest=preview_root / "runtime" / "platform-secret.yaml",
        migration_kustomization_dir=preview_root / "migration",
        runtime_kustomization_dir=preview_root / "runtime",
    )


def _build_install_commands(layout: RenderedPreviewLayout) -> list[list[str]]:
    commands: list[list[str]] = []
    for namespace_manifest in layout.namespace_manifests:
        commands.append(["kubectl", "apply", "-f", str(namespace_manifest)])
    commands.extend(
        [
            ["kubectl", "apply", "-f", str(layout.secret_manifest)],
            ["kubectl", "delete", "job", "openhive-db-migrate", "-n", "openhive", "--ignore-not-found=true"],
            ["kubectl", "apply", "-k", str(layout.migration_kustomization_dir)],
            [
                "kubectl",
                "wait",
                "-n",
                "openhive",
                "--for=condition=complete",
                "job/openhive-db-migrate",
                "--timeout=180s",
            ],
            ["kubectl", "logs", "-n", "openhive", "job/openhive-db-migrate"],
            ["kubectl", "apply", "-k", str(layout.runtime_kustomization_dir)],
            ["kubectl", "rollout", "status", "deployment/hive-gateway", "-n", "openhive", "--timeout=180s"],
            ["kubectl", "rollout", "status", "deployment/hive-dashboard", "-n", "openhive", "--timeout=180s"],
            ["kubectl", "rollout", "status", "deployment/hive-agent", "-n", "hive-agents", "--timeout=180s"],
            ["kubectl", "rollout", "status", "deployment/hive-sandbox", "-n", "hive-sandbox", "--timeout=180s"],
        ]
    )
    return commands


def _run_commands(commands: list[list[str]], *, execute: bool) -> None:
    for command in commands:
        print("$ " + " ".join(command))
        if not execute:
            continue
        completed = subprocess.run(command, cwd=REPO_ROOT, check=False)
        if completed.returncode != 0:
            raise RuntimeError(f"Command failed with exit code {completed.returncode}: {' '.join(command)}")


def _cmd_render(args: argparse.Namespace) -> int:
    config = _load_config(Path(args.env_file))
    layout = _render_templates(config, output_dir=Path(args.output_dir).resolve())
    print(f"Rendered preview installer assets to {layout.root}")
    print(f"Secret manifest: {layout.secret_manifest}")
    print(f"Migration kustomization: {layout.migration_kustomization_dir}")
    print(f"Runtime kustomization: {layout.runtime_kustomization_dir}")
    return 0


def _cmd_plan_or_install(args: argparse.Namespace, *, execute: bool) -> int:
    config = _load_config(Path(args.env_file))
    temp_dir_cm = tempfile.TemporaryDirectory(prefix="openhive-k8s-preview-")
    cleanup = True
    if args.output_dir:
        output_dir = Path(args.output_dir).resolve()
        cleanup = False
        temp_dir_cm.cleanup()
    else:
        output_dir = Path(temp_dir_cm.name).resolve() / "rendered"

    try:
        layout = _render_templates(config, output_dir=output_dir)
        print(f"Rendered preview installer assets to {layout.root}")
        _run_commands(_build_install_commands(layout), execute=execute)
        if not execute:
            print("Dry run only; no kubectl commands were executed.")
        return 0
    finally:
        if cleanup:
            temp_dir_cm.cleanup()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    render_parser = subparsers.add_parser("render", help="Render the preview installer assets into one directory.")
    render_parser.add_argument("--env-file", required=True, help="Path to the preview installer env file.")
    render_parser.add_argument("--output-dir", required=True, help="Output directory for rendered assets.")

    plan_parser = subparsers.add_parser("plan", help="Render assets and print the kubectl install plan.")
    plan_parser.add_argument("--env-file", required=True, help="Path to the preview installer env file.")
    plan_parser.add_argument(
        "--output-dir",
        required=False,
        help="Optional render directory to keep after planning. Defaults to a temporary directory.",
    )

    install_parser = subparsers.add_parser("install", help="Render assets and execute the preview install plan.")
    install_parser.add_argument("--env-file", required=True, help="Path to the preview installer env file.")
    install_parser.add_argument(
        "--output-dir",
        required=False,
        help="Optional render directory to keep after install. Defaults to a temporary directory.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "render":
            return _cmd_render(args)
        if args.command == "plan":
            return _cmd_plan_or_install(args, execute=False)
        if args.command == "install":
            return _cmd_plan_or_install(args, execute=True)
        parser.error(f"Unsupported command: {args.command}")
    except (FileExistsError, RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
