from hive.runtime.subprocess_env import build_subprocess_env, is_sensitive_env_name


def test_build_subprocess_env_scrubs_sensitive_parent_keys() -> None:
    result = build_subprocess_env(
        inherit_parent_env=True,
        base_env={
            "PATH": "/bin",
            "OPENAI_API_KEY": "sk-parent-secret",
            "DATABASE_URL": "postgresql://user:pass@db/service",
            "HIVE_INTERNAL_SECRET": "internal-secret",
            "SAFE_FLAG": "1",
        },
    )

    assert result.env["PATH"] == "/bin"
    assert result.env["SAFE_FLAG"] == "1"
    assert "OPENAI_API_KEY" not in result.env
    assert "DATABASE_URL" not in result.env
    assert "HIVE_INTERNAL_SECRET" not in result.env
    assert result.blocked_parent_keys == ("DATABASE_URL", "HIVE_INTERNAL_SECRET", "OPENAI_API_KEY")


def test_build_subprocess_env_preserves_safe_base_when_not_inheriting() -> None:
    result = build_subprocess_env(
        inherit_parent_env=False,
        explicit_env={"TMPDIR": "/workspace/tmp"},
        base_env={
            "PATH": "/bin",
            "HOME": "/home/operator",
            "OPENAI_API_KEY": "sk-parent-secret",
        },
    )

    assert result.env["PATH"] == "/bin"
    assert result.env["HOME"] == "/home/operator"
    assert result.env["TMPDIR"] == "/workspace/tmp"
    assert "OPENAI_API_KEY" not in result.env
    assert result.explicit_keys == ("TMPDIR",)


def test_sensitive_env_name_policy_covers_runtime_secret_classes() -> None:
    assert is_sensitive_env_name("OPENAI_API_KEY")
    assert is_sensitive_env_name("DATABASE_URL")
    assert is_sensitive_env_name("HIVE_INTERNAL_SECRET")
    assert is_sensitive_env_name("AWS_SESSION_TOKEN")
    assert not is_sensitive_env_name("PATH")
