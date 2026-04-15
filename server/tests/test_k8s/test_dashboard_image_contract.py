"""L1 — Dashboard image packaging checks for the K8s runtime path."""

from __future__ import annotations

from .conftest import REPO_ROOT


def test_dashboard_image_uses_next_standalone_output_and_runtime_server():
    dockerfile = (REPO_ROOT / "Dockerfile.web").read_text(encoding="utf-8")
    assert "COPY --from=builder /app/web/.next/standalone ./" in dockerfile
    assert 'CMD ["node", "server.js"]' in dockerfile

    next_config = (REPO_ROOT / "web" / "next.config.ts").read_text(encoding="utf-8")
    assert 'output: "standalone"' in next_config
