"""Root conftest: add repo root to sys.path so packages.shared is importable."""

import sys
import warnings
from pathlib import Path

# Repo root is one level up from server/
_REPO_ROOT = str(Path(__file__).parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

warnings.filterwarnings(
    "ignore",
    message=r".*datetime\.datetime\.utcfromtimestamp\(\) is deprecated.*",
    category=DeprecationWarning,
)
warnings.filterwarnings(
    "ignore",
    message=r".*There is no current event loop.*",
    category=DeprecationWarning,
)
warnings.filterwarnings(
    "ignore",
    message=r".*websockets\.InvalidStatusCode is deprecated.*",
    category=DeprecationWarning,
)
warnings.filterwarnings(
    "ignore",
    message=r".*websockets\.legacy is deprecated.*",
    category=DeprecationWarning,
)
