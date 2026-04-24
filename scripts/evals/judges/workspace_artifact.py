#!/usr/bin/env python3
"""Judge sandbox artifact-workflow cases by task status and workspace contents."""

from __future__ import annotations

import argparse
import base64
import importlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
SERVER_ROOT = REPO_ROOT / "server"
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))


def judge(*, case_file: Path, output_file: Path) -> dict[str, Any]:
    case = json.loads(case_file.read_text(encoding="utf-8"))
    output = json.loads(output_file.read_text(encoding="utf-8"))

    failures: list[str] = []
    allowed_statuses = _allowed_statuses(case)
    actual_status = _string_or_empty(_extract_final_status(output))
    if actual_status not in allowed_statuses:
        failures.append("unexpected_final_status")

    workspace_path = _workspace_path(output)
    if workspace_path is None or not workspace_path.exists():
        failures.append("missing_workspace_path")
    else:
        patched_workspace, patch_failures = _workspace_for_validation(
            case=case,
            output=output,
            workspace_path=workspace_path,
        )
        failures.extend(patch_failures)
        if patched_workspace is not None:
            failures.extend(_validate_workspace(case=case, workspace_path=patched_workspace))

    result = {
        "status": "passed" if not failures else "failed",
        "allowed_statuses": sorted(allowed_statuses),
        "actual_status": actual_status,
        "workspace_path": str(workspace_path) if workspace_path is not None else "",
        "artifact_expectations": _artifact_expectations(case),
        "failures": failures,
    }
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return result


def _validate_workspace(*, case: dict[str, Any], workspace_path: Path) -> list[str]:
    expectations = _artifact_expectations(case)
    failures: list[str] = []

    for relative_path in _string_list(expectations.get("required_files")):
        if not (workspace_path / relative_path).exists():
            failures.append(f"missing_required_file:{relative_path}")

    for relative_path, expected_text in _string_dict(expectations.get("exact_files")).items():
        file_path = workspace_path / relative_path
        if not file_path.exists():
            failures.append(f"missing_exact_file:{relative_path}")
            continue
        actual_text = file_path.read_text(encoding="utf-8")
        if actual_text != expected_text:
            failures.append(f"exact_file_mismatch:{relative_path}")

    for relative_path, expected_payload in _dict_dict(expectations.get("json_files")).items():
        file_path = workspace_path / relative_path
        if not file_path.exists():
            failures.append(f"missing_json_file:{relative_path}")
            continue
        actual_payload = json.loads(file_path.read_text(encoding="utf-8"))
        if actual_payload != expected_payload:
            failures.append(f"json_file_mismatch:{relative_path}")

    for relative_path, expected_payload in _dict_dict(expectations.get("yaml_files")).items():
        file_path = workspace_path / relative_path
        if not file_path.exists():
            failures.append(f"missing_yaml_file:{relative_path}")
            continue
        actual_payload = yaml.safe_load(file_path.read_text(encoding="utf-8"))
        if actual_payload != expected_payload:
            failures.append(f"yaml_file_mismatch:{relative_path}")

    for relative_path, expected_lines in _string_list_dict(expectations.get("pptx_expectations")).items():
        file_path = workspace_path / relative_path
        if not file_path.exists():
            failures.append(f"missing_pptx_file:{relative_path}")
            continue
        try:
            extracted_text, _metadata = _extract_pptx_text(file_path)
        except Exception:
            failures.append(f"pptx_extract_failed:{relative_path}")
            continue
        if _normalized_pptx_lines(extracted_text) != expected_lines:
            failures.append(f"pptx_text_mismatch:{relative_path}")

    for index, check in enumerate(_command_checks(expectations.get("command_checks")), start=1):
        completed = subprocess.run(
            check["command"],
            cwd=workspace_path / check["cwd"] if check["cwd"] else workspace_path,
            check=False,
            capture_output=True,
            text=True,
        )
        expected_returncode = check["expected_returncode"]
        if completed.returncode != expected_returncode:
            failures.append(f"command_returncode_mismatch:{index}")
        stdout_exact = check["stdout_exact"]
        if stdout_exact and completed.stdout != stdout_exact:
            failures.append(f"command_stdout_exact_mismatch:{index}")
        stdout_contains = check["stdout_contains"]
        if stdout_contains and stdout_contains not in completed.stdout:
            failures.append(f"command_stdout_missing:{index}")
        stderr_contains = check["stderr_contains"]
        if stderr_contains and stderr_contains not in completed.stderr:
            failures.append(f"command_stderr_missing:{index}")

    return failures


def _workspace_for_validation(
    *,
    case: dict[str, Any],
    output: dict[str, Any],
    workspace_path: Path,
) -> tuple[Path | None, list[str]]:
    expected_status = next(iter(_allowed_statuses(case)), "")
    if expected_status != "awaiting_approval":
        return workspace_path, []

    patch_text = _patch_text(output)
    if not patch_text:
        return None, ["missing_patch_artifact"]

    temp_root = Path(tempfile.mkdtemp(prefix="openhive-artifact-judge-"))
    candidate = temp_root / "workspace"
    shutil.copytree(workspace_path, candidate)
    if not _apply_patch(candidate=candidate, patch_text=patch_text):
        return None, ["patch_apply_failed"]
    _overlay_target_paths_from_final_workspace(case=case, output=output, candidate=candidate)
    return candidate, []


def _apply_patch(*, candidate: Path, patch_text: str) -> bool:
    git_apply = subprocess.run(
        ["git", "apply", "--whitespace=nowarn", "-"],
        input=patch_text,
        cwd=candidate,
        check=False,
        capture_output=True,
        text=True,
    )
    if git_apply.returncode == 0:
        return True

    if shutil.which("patch") is None:
        return False
    patch_apply = subprocess.run(
        ["patch", "-p1"],
        input=patch_text,
        cwd=candidate,
        check=False,
        capture_output=True,
        text=True,
    )
    return patch_apply.returncode == 0


def _overlay_target_paths_from_final_workspace(
    *,
    case: dict[str, Any],
    output: dict[str, Any],
    candidate: Path,
) -> None:
    final_workspace = _final_workspace_path(output)
    if final_workspace is None or not final_workspace.exists():
        return

    for relative_path in _target_paths(case):
        if not relative_path or Path(relative_path).is_absolute():
            continue
        _sync_target_path(
            source_root=final_workspace,
            destination_root=candidate,
            relative_path=Path(relative_path),
        )


def _sync_target_path(*, source_root: Path, destination_root: Path, relative_path: Path) -> None:
    source_path = source_root / relative_path
    destination_path = destination_root / relative_path

    if destination_path.exists() or destination_path.is_symlink():
        if destination_path.is_dir() and not destination_path.is_symlink():
            shutil.rmtree(destination_path)
        else:
            destination_path.unlink()

    if not source_path.exists():
        return

    if source_path.is_dir():
        shutil.copytree(source_path, destination_path)
        return

    destination_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_path, destination_path)


def _allowed_statuses(case: dict[str, Any]) -> set[str]:
    expected_status = _case_setting(case, "expected_status")
    if isinstance(expected_status, str) and expected_status:
        return {expected_status}
    return {"applied"}


def _artifact_expectations(case: dict[str, Any]) -> dict[str, Any]:
    direct = case.get("artifact_expectations")
    if isinstance(direct, dict):
        return direct
    source_record = case.get("source_record")
    if isinstance(source_record, dict):
        nested = source_record.get("artifact_expectations")
        if isinstance(nested, dict):
            return nested
    return {}


def _case_setting(case: dict[str, Any], key: str) -> Any:
    metadata = case.get("metadata")
    if isinstance(metadata, dict) and key in metadata:
        return metadata.get(key)
    source_record = case.get("source_record")
    if isinstance(source_record, dict) and key in source_record:
        return source_record.get(key)
    return case.get(key)


def _extract_final_status(output: dict[str, Any]) -> str | None:
    final = output.get("final")
    if isinstance(final, dict):
        value = final.get("status")
        if isinstance(value, str) and value:
            return value
    return None


def _workspace_path(output: dict[str, Any]) -> Path | None:
    value = output.get("workspace_path")
    if not isinstance(value, str) or not value:
        return None
    return Path(value)


def _final_workspace_path(output: dict[str, Any]) -> Path | None:
    final = output.get("final")
    if not isinstance(final, dict):
        return None
    value = final.get("workspace_path")
    if not isinstance(value, str) or not value:
        return None
    return Path(value)


def _target_paths(case: dict[str, Any]) -> list[str]:
    source_record = case.get("source_record")
    if isinstance(source_record, dict):
        raw_target_paths = source_record.get("target_paths")
        if isinstance(raw_target_paths, list):
            return [item for item in raw_target_paths if isinstance(item, str) and item]
    raw_target_paths = case.get("target_paths")
    if isinstance(raw_target_paths, list):
        return [item for item in raw_target_paths if isinstance(item, str) and item]
    return []


def _patch_text(output: dict[str, Any]) -> str:
    artifact_contents = output.get("artifact_contents")
    if not isinstance(artifact_contents, list):
        return ""
    for item in artifact_contents:
        if not isinstance(item, dict):
            continue
        if item.get("kind") != "patch":
            continue
        content = item.get("content")
        encoding = item.get("encoding")
        if not isinstance(content, str) or not content:
            continue
        if encoding == "base64":
            return base64.b64decode(content).decode("utf-8")
        return content
    return ""


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item]


def _string_dict(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        key: item
        for key, item in value.items()
        if isinstance(key, str) and key and isinstance(item, str)
    }


def _dict_dict(value: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(value, dict):
        return {}
    return {
        key: item
        for key, item in value.items()
        if isinstance(key, str) and key and isinstance(item, dict)
    }


def _string_list_dict(value: Any) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        return {}
    result: dict[str, list[str]] = {}
    for key, raw_items in value.items():
        if not isinstance(key, str) or not key or not isinstance(raw_items, list):
            continue
        items = [item.strip() for item in raw_items if isinstance(item, str) and item.strip()]
        if items:
            result[key] = items
    return result


def _extract_pptx_text(path: Path) -> tuple[str, dict[str, Any]]:
    reader_module = importlib.import_module("skills._shared.document_readers")
    return reader_module.extract_pptx_text(path)


def _normalized_pptx_lines(extracted_text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in extracted_text.splitlines():
        line = raw_line.strip()
        if not line or (line.startswith("[Slide ") and line.endswith("]")):
            continue
        lines.append(line)
    return lines


def _command_checks(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    normalized: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        command = item.get("command")
        if not isinstance(command, list) or not command or not all(isinstance(arg, str) and arg for arg in command):
            continue
        expected_returncode = item.get("expected_returncode", 0)
        normalized.append(
            {
                "command": command,
                "cwd": item.get("cwd") if isinstance(item.get("cwd"), str) else "",
                "expected_returncode": expected_returncode if isinstance(expected_returncode, int) else 0,
                "stdout_exact": item.get("stdout_exact") if isinstance(item.get("stdout_exact"), str) else "",
                "stdout_contains": (
                    item.get("stdout_contains") if isinstance(item.get("stdout_contains"), str) else ""
                ),
                "stderr_contains": (
                    item.get("stderr_contains") if isinstance(item.get("stderr_contains"), str) else ""
                ),
            }
        )
    return normalized


def _string_or_empty(value: str | None) -> str:
    return value or ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-file", required=True)
    parser.add_argument("--output-file", required=True)
    args = parser.parse_args(argv)

    result = judge(case_file=Path(args.case_file), output_file=Path(args.output_file))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
