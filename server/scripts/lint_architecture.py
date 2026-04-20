#!/usr/bin/env python3
"""Lightweight architecture lint for high-signal OpenHive invariants."""

from __future__ import annotations

import argparse
import ast
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

PYTHON_FILE_SUFFIXES = {".py"}
WEB_FILE_SUFFIXES = {".ts", ".tsx", ".js", ".jsx"}
PACKAGES_SHARED_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx"}

ALLOWED_GATEWAY_PROVIDER_FILES = {
    Path("server/hive/gateway/dev_task_relay.py"),
}
ALLOWED_CONCRETE_POOL_IMPORT_FILES = {
    Path("server/hive/main.py"),
}
ALLOWED_FETCH_FILES = {
    Path("web/src/lib/api.ts"),
}
ALLOWED_RAW_TOOL_DB_FILES = {
    Path("server/hive/agent/tools/queen_tools.py"),
}
ALLOWED_PLUGIN_DB_FILES = {
    Path("server/hive/plugins/base.py"),
}
ALLOWED_CONCRETE_PLUGIN_IMPORT_FILES = {
    Path("server/hive/plugins/evolution/factory.py"),
}

GATEWAY_PROVIDER_PREFIXES = (
    "anthropic",
    "openai",
    "hive.agent.llm",
    "hive.agent.providers",
)
CONCRETE_POOL_PREFIXES = (
    "hive.pool.local",
    "hive.pool.container",
)
SHARED_IMPORT_PREFIXES = (
    "hive",
    "server",
    "web",
)
DIRECT_DB_IMPORT_PREFIXES = (
    "sqlalchemy",
    "hive.db.models",
)
TOOL_DB_IMPORT_PREFIXES = DIRECT_DB_IMPORT_PREFIXES + (
    "hive.db.queries",
)
CONCRETE_PLUGIN_IMPORT_PREFIXES = (
    "hive.plugins.evolution.sentiment",
    "hive.plugins.notification.feishu",
    "hive.plugins.deployment.docker",
    "hive.plugins.deployment.kubernetes",
)
CORE_SKILL_NAME_LITERALS = (
    "intent-classifier-hybrid",
    "data-query-basic",
    "feedback-detector-sentiment",
)
GOVERNANCE_LEAK_LITERALS = (
    "miss_reports",
    "false_positives",
    "high_severity",
    "business_config.classification.confidence_threshold",
)


@dataclass(frozen=True)
class Violation:
    path: Path
    line: int
    rule: str
    message: str
    fix: str

    def format(self, repo_root: Path) -> str:
        rel_path = self.path.relative_to(repo_root)
        return (
            f"{rel_path}:{self.line}: {self.rule}: {self.message}\n"
            f"  Fix: {self.fix}"
        )


@dataclass(frozen=True)
class ImportRecord:
    module: str
    line: int


def _iter_files(root: Path, *, suffixes: set[str]) -> Iterable[Path]:
    for path in root.rglob("*"):
        if path.is_file() and path.suffix in suffixes:
            yield path


def _parse_python_imports(path: Path) -> list[ImportRecord]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: list[ImportRecord] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(ImportRecord(module=alias.name, line=node.lineno))
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(ImportRecord(module=node.module, line=node.lineno))
    return imports


def _line_numbers_matching(path: Path, pattern: re.Pattern[str]) -> list[int]:
    line_numbers: list[int] = []
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if pattern.search(line):
            line_numbers.append(index)
    return line_numbers


def _import_matches(module: str, prefixes: Sequence[str]) -> bool:
    return any(module == prefix or module.startswith(f"{prefix}.") for prefix in prefixes)


def check_gateway_provider_boundary(repo_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    gateway_root = repo_root / "server/hive/gateway"
    for path in _iter_files(gateway_root, suffixes=PYTHON_FILE_SUFFIXES):
        rel_path = path.relative_to(repo_root)
        if rel_path in ALLOWED_GATEWAY_PROVIDER_FILES:
            continue
        for record in _parse_python_imports(path):
            if _import_matches(record.module, GATEWAY_PROVIDER_PREFIXES):
                violations.append(
                    Violation(
                        path=path,
                        line=record.line,
                        rule="gateway-llm-boundary",
                        message=(
                            f"Gateway module imports {record.module!r}, but gateway code must stay "
                            "LLM-free outside the dev-task relay."
                        ),
                        fix=(
                            "Move the provider interaction into the agent runtime or the sandbox relay path."
                        ),
                    )
                )
    return violations


def check_concrete_pool_boundary(repo_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    hive_root = repo_root / "server/hive"
    pool_root = repo_root / "server/hive/pool"
    for path in _iter_files(hive_root, suffixes=PYTHON_FILE_SUFFIXES):
        if path == pool_root or pool_root in path.parents:
            continue
        rel_path = path.relative_to(repo_root)
        if rel_path in ALLOWED_CONCRETE_POOL_IMPORT_FILES:
            continue
        for record in _parse_python_imports(path):
            if _import_matches(record.module, CONCRETE_POOL_PREFIXES):
                violations.append(
                    Violation(
                        path=path,
                        line=record.line,
                        rule="agent-pool-abstraction",
                        message=(
                            f"Module imports concrete pool implementation {record.module!r} instead of "
                            "depending on the AgentPool abstraction."
                        ),
                        fix=(
                            "Depend on hive.pool.base.AgentPool or move the composition logic into "
                            "server/hive/main.py."
                        ),
                    )
                )
    return violations


def check_shared_contract_boundary(repo_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    shared_root = repo_root / "packages/shared"
    for path in _iter_files(shared_root, suffixes=PACKAGES_SHARED_SUFFIXES):
        if path.suffix == ".py":
            for record in _parse_python_imports(path):
                if _import_matches(record.module, SHARED_IMPORT_PREFIXES):
                    violations.append(
                        Violation(
                            path=path,
                            line=record.line,
                            rule="shared-contract-independence",
                            message=(
                                f"Shared contract file imports {record.module!r}, but packages/shared must "
                                "not depend on application modules."
                            ),
                            fix=(
                                "Keep packages/shared limited to language/runtime primitives and shared schema types."
                            ),
                        )
                    )
            continue

        pattern = re.compile(
            r'^\s*import\s+["\'](?P<target>[^"\']+)["\']'
            r'|^\s*export\s+\*\s+from\s+["\'](?P<export>[^"\']+)["\']'
            r'|^\s*import\s+.+?\s+from\s+["\'](?P<from>[^"\']+)["\']'
        )
        for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            match = pattern.search(line)
            if not match:
                continue
            target = next((value for value in match.groupdict().values() if value), "")
            if target.startswith("@/") or "server/" in target or "web/" in target or target.startswith("../web"):
                violations.append(
                    Violation(
                        path=path,
                        line=index,
                        rule="shared-contract-independence",
                        message=(
                            f"Shared contract file imports {target!r}, but packages/shared must not depend "
                            "on backend or frontend application code."
                        ),
                        fix=(
                            "Move the dependency out of packages/shared or convert it into a pure schema-level type."
                        ),
                    )
                )
    return violations


def check_web_fetch_boundary(repo_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    web_root = repo_root / "web/src"
    fetch_pattern = re.compile(r"\bfetch\s*\(")
    for path in _iter_files(web_root, suffixes=WEB_FILE_SUFFIXES):
        rel_path = path.relative_to(repo_root)
        if rel_path in ALLOWED_FETCH_FILES:
            continue
        for line_number in _line_numbers_matching(path, fetch_pattern):
            violations.append(
                Violation(
                    path=path,
                    line=line_number,
                    rule="frontend-api-layer",
                    message=(
                        "Dashboard code calls fetch() directly outside the shared API layer."
                    ),
                    fix=(
                        "Route the request through web/src/lib/api.ts so typing and error handling stay centralized."
                    ),
                )
            )
    return violations


def check_tool_scoped_db_boundary(repo_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    tools_root = repo_root / "server/hive/agent/tools"
    for path in _iter_files(tools_root, suffixes=PYTHON_FILE_SUFFIXES):
        rel_path = path.relative_to(repo_root)
        if rel_path in ALLOWED_RAW_TOOL_DB_FILES:
            continue
        for record in _parse_python_imports(path):
            if _import_matches(record.module, TOOL_DB_IMPORT_PREFIXES):
                violations.append(
                    Violation(
                        path=path,
                        line=record.line,
                        rule="tool-scoped-db-boundary",
                        message=(
                            f"Tool module imports {record.module!r}, but tool DB access must flow through "
                            "scope-bound ScopedDB."
                        ),
                        fix=(
                            "Use hive.db.scoped.ScopedDB from the tool scope, or keep the platform-wide "
                            "exception isolated to queen_tools.py."
                        ),
                    )
                )
    return violations


def check_plugin_db_boundary(repo_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    plugins_root = repo_root / "server/hive/plugins"
    for path in _iter_files(plugins_root, suffixes=PYTHON_FILE_SUFFIXES):
        rel_path = path.relative_to(repo_root)
        if rel_path in ALLOWED_PLUGIN_DB_FILES:
            continue
        for record in _parse_python_imports(path):
            if _import_matches(record.module, DIRECT_DB_IMPORT_PREFIXES):
                violations.append(
                    Violation(
                        path=path,
                        line=record.line,
                        rule="plugin-db-boundary",
                        message=(
                            f"Plugin module imports {record.module!r}, but plugins must not operate "
                            "database models or SQLAlchemy statements directly."
                        ),
                        fix=(
                            "Move the DB interaction into ScopedDB or a helper in hive.db.queries, and keep "
                            "the plugin focused on business behavior."
                        ),
                    )
                )
    return violations


def check_core_plugin_import_boundary(repo_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    hive_root = repo_root / "server/hive"
    plugins_root = repo_root / "server/hive/plugins"
    for path in _iter_files(hive_root, suffixes=PYTHON_FILE_SUFFIXES):
        if path == plugins_root or plugins_root in path.parents:
            continue
        rel_path = path.relative_to(repo_root)
        if rel_path in ALLOWED_CONCRETE_PLUGIN_IMPORT_FILES:
            continue
        for record in _parse_python_imports(path):
            if _import_matches(record.module, CONCRETE_PLUGIN_IMPORT_PREFIXES):
                violations.append(
                    Violation(
                        path=path,
                        line=record.line,
                        rule="core-plugin-boundary",
                        message=(
                            f"Core runtime imports concrete plugin implementation {record.module!r} instead of "
                            "receiving business behavior through composition or config."
                        ),
                        fix=(
                            "Move concrete plugin selection into a composition root or plugin factory and keep "
                            "server/hive runtime code dependent on abstractions only."
                        ),
                    )
                )
    return violations


def check_core_skill_name_defaults(repo_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    core_skills_root = repo_root / "server/skills/core"
    for path in core_skills_root.rglob("*"):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for literal in CORE_SKILL_NAME_LITERALS:
            for index, line in enumerate(text.splitlines(), start=1):
                if literal not in line:
                    continue
                violations.append(
                    Violation(
                        path=path,
                        line=index,
                        rule="core-skill-neutrality",
                        message=(
                            f"Core skill file hardcodes concrete business skill name {literal!r}."
                        ),
                        fix=(
                            "Use explicit config overrides or capability-based routing metadata instead of a "
                            "repo-specific default skill name."
                        ),
                    )
                )
    return violations


def check_governance_business_defaults(repo_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    governance_path = repo_root / "server/hive/governance/change_control.py"
    if not governance_path.exists():
        return violations
    for literal in GOVERNANCE_LEAK_LITERALS:
        pattern = re.compile(re.escape(literal))
        for line_number in _line_numbers_matching(governance_path, pattern):
            violations.append(
                Violation(
                    path=governance_path,
                    line=line_number,
                    rule="governance-neutrality",
                    message=(
                        f"Generic governance code hardcodes business-specific value {literal!r}."
                    ),
                    fix=(
                        "Require explicit application metadata from proposal producers instead of embedding "
                        "scenario-specific triggers or config paths in generic governance."
                    ),
                )
            )
    return violations


def check_debug_output(repo_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    targets = [
        repo_root / "server/hive",
        repo_root / "web/src",
        repo_root / "packages/shared",
    ]
    pattern = re.compile(r"(^|[^A-Za-z0-9_])(print\s*\(|console\.log\s*\()")
    for base in targets:
        suffixes = PYTHON_FILE_SUFFIXES if base.parts[-1] != "src" else WEB_FILE_SUFFIXES
        if base.name == "shared":
            suffixes = PACKAGES_SHARED_SUFFIXES
        for path in _iter_files(base, suffixes=suffixes):
            for line_number in _line_numbers_matching(path, pattern):
                violations.append(
                    Violation(
                        path=path,
                        line=line_number,
                        rule="debug-output",
                        message="Repository application code should not use print() or console.log().",
                        fix="Use structured logging or the existing project logging helpers instead.",
                    )
                )
    return violations


def run_lint(repo_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    violations.extend(check_gateway_provider_boundary(repo_root))
    violations.extend(check_concrete_pool_boundary(repo_root))
    violations.extend(check_shared_contract_boundary(repo_root))
    violations.extend(check_web_fetch_boundary(repo_root))
    violations.extend(check_tool_scoped_db_boundary(repo_root))
    violations.extend(check_plugin_db_boundary(repo_root))
    violations.extend(check_core_plugin_import_boundary(repo_root))
    violations.extend(check_core_skill_name_defaults(repo_root))
    violations.extend(check_governance_business_defaults(repo_root))
    violations.extend(check_debug_output(repo_root))
    return sorted(violations, key=lambda item: (str(item.path), item.line, item.rule))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[2]
    violations = run_lint(repo_root)
    if not violations:
        print("Architecture lint passed.")
        return 0

    print(f"Architecture lint found {len(violations)} violation(s):")
    for violation in violations:
        print()
        print(violation.format(repo_root))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
