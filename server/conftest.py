"""Root conftest: add repo root to sys.path so packages.shared is importable."""

import sys
from pathlib import Path

# Repo root is one level up from server/
_REPO_ROOT = str(Path(__file__).parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
