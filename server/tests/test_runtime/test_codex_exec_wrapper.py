from __future__ import annotations

import subprocess

from hive.sandbox import codex_exec_wrapper


def test_is_transient_codex_failure_matches_known_provider_errors() -> None:
    assert codex_exec_wrapper.is_transient_codex_failure("ERROR: stream disconnected before completion")
    assert codex_exec_wrapper.is_transient_codex_failure("Token expired and refresh failed")
    assert not codex_exec_wrapper.is_transient_codex_failure("syntax error in prompt")


def test_codex_exec_wrapper_retries_transient_failure(monkeypatch) -> None:
    responses = iter(
        [
            subprocess.CompletedProcess(
                args=["codex"],
                returncode=1,
                stdout="",
                stderr="ERROR: stream disconnected before completion",
            ),
            subprocess.CompletedProcess(
                args=["codex"],
                returncode=0,
                stdout="done",
                stderr="",
            ),
        ]
    )
    sleep_calls: list[float] = []

    monkeypatch.setattr(codex_exec_wrapper.subprocess, "run", lambda *args, **kwargs: next(responses))
    monkeypatch.setattr(codex_exec_wrapper.time, "sleep", sleep_calls.append)

    result = codex_exec_wrapper.main(["--max-attempts", "2", "--retry-delay-sec", "0.5", "--", "codex", "exec"])

    assert result == 0
    assert sleep_calls == [0.5]


def test_codex_exec_wrapper_does_not_retry_non_transient_failure(monkeypatch) -> None:
    calls = 0

    def _run(*args, **kwargs):
        nonlocal calls
        calls += 1
        return subprocess.CompletedProcess(
            args=["codex"],
            returncode=1,
            stdout="",
            stderr="fatal: prompt file missing",
        )

    monkeypatch.setattr(codex_exec_wrapper.subprocess, "run", _run)
    monkeypatch.setattr(codex_exec_wrapper.time, "sleep", lambda *_: None)

    result = codex_exec_wrapper.main(["--max-attempts", "3", "--retry-delay-sec", "0.5", "--", "codex", "exec"])

    assert result == 1
    assert calls == 1
