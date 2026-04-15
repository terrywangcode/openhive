"""Shared fixtures and helpers for K8s test layers.

Layers:
  L1: Manifest YAML validation (always runs)
  L2: Kustomize build (skip when kubectl/kustomize missing)
  L3: Bootstrap script (skip on non-POSIX)
  L4: Container entrypoint integration (always runs, FastAPI TestClient)
  L5: ContainerAgentPool integration (always runs, in-process fake runtime)
  L6: Runtime contract conformance (always runs)
  L7: K8s smoke against real cluster (skip unless HIVE_K8S_SMOKE=1)
  L8: Phase 2+ acceptance gates (all skipped — placeholder for future work)
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[3]
K8S_BASE_DIR = REPO_ROOT / "deploy" / "k8s" / "base"
K8S_JOB_EXTERNAL_POSTGRES_MIGRATION_DIR = (
    REPO_ROOT / "deploy" / "k8s" / "jobs" / "external-postgres-migration"
)
K8S_OVERLAY_WHITELIST_DIR = REPO_ROOT / "deploy" / "k8s" / "overlays" / "sandbox-whitelist-example"
K8S_OVERLAY_FULL_GATEWAY_RUNTIME_DIR = (
    REPO_ROOT / "deploy" / "k8s" / "overlays" / "full-gateway-runtime"
)
K8S_OVERLAY_FULL_PLATFORM_RUNTIME_DIR = (
    REPO_ROOT / "deploy" / "k8s" / "overlays" / "full-platform-runtime"
)
BOOTSTRAP_SCRIPT = REPO_ROOT / "scripts" / "k8s" / "bootstrap-config.sh"
DEFAULTS_AGENT_DIR = REPO_ROOT / "defaults" / "agent"


# ---------------------------------------------------------------------------
# Tool availability detection
# ---------------------------------------------------------------------------


def _has_executable(name: str) -> bool:
    return shutil.which(name) is not None


KUBECTL_AVAILABLE = _has_executable("kubectl")
KUSTOMIZE_AVAILABLE = _has_executable("kustomize") or KUBECTL_AVAILABLE  # `kubectl kustomize`
SH_AVAILABLE = _has_executable("sh")
K8S_SMOKE_ENABLED = os.environ.get("HIVE_K8S_SMOKE") == "1"


# ---------------------------------------------------------------------------
# Skip decorators
# ---------------------------------------------------------------------------

skip_if_no_kustomize = pytest.mark.skipif(
    not KUSTOMIZE_AVAILABLE,
    reason="kustomize/kubectl not on PATH",
)

skip_if_no_sh = pytest.mark.skipif(
    not SH_AVAILABLE,
    reason="POSIX sh not available",
)

skip_unless_k8s_smoke = pytest.mark.skipif(
    not K8S_SMOKE_ENABLED,
    reason="HIVE_K8S_SMOKE=1 required for real-cluster smoke tests",
)
