from hive.runtime.command_output import summarize_command_output


def test_summarize_command_output_bounds_large_streams() -> None:
    stdout = "start\n" + ("x" * 2_000) + "\nend"
    summary = summarize_command_output(
        run_id="run_1",
        state="failed",
        exit_code=1,
        stdout=stdout,
        stderr="",
        max_preview_chars=120,
        edge_chars=40,
    )

    metadata = summary.as_metadata()
    stdout_metadata = metadata["stdout"]
    assert isinstance(stdout_metadata, dict)
    assert stdout_metadata["size_chars"] == len(stdout)
    assert stdout_metadata["truncated"] is True
    assert stdout_metadata["omitted_chars"] == len(stdout) - 80
    assert "start" in str(stdout_metadata["preview"])
    assert "end" in str(stdout_metadata["preview"])
    assert len(str(stdout_metadata["preview"])) < 160


def test_summarize_command_output_redacts_secret_like_values() -> None:
    sentinel = "sk-openhive-sentinel-secret-1234567890"
    summary = summarize_command_output(
        run_id="run_2",
        state="failed",
        exit_code=1,
        stdout=f"token={sentinel}",
        stderr=f"secret={sentinel}",
    )
    rendered = repr(summary.as_metadata())

    assert sentinel not in rendered
    assert "[REDACTED]" in rendered
