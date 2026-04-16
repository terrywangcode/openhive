"""Root conftest: add repo root to sys.path so packages.shared is importable."""

import sys
import warnings
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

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

_ORIG_ASYNCMOCK_GET_CHILD = AsyncMock._get_child_mock


def _patched_asyncmock_get_child_mock(self, /, **kwargs):
    """Keep SQLAlchemy-style result helpers synchronous on bare AsyncMock sessions.

    Several tests intentionally use lightweight ``AsyncMock()`` sessions. When a
    test forgets to stub ``session.execute.return_value``, chained SQLAlchemy
    result helpers like ``scalar_one_or_none()`` become AsyncMocks by default and
    later emit unawaited-coroutine warnings even though those APIs are
    synchronous on real result objects.
    """

    name = kwargs.get("name")
    parent_repr = repr(self)
    if name in {"scalar_one_or_none", "scalar"} and ".execute()" in parent_repr:
        return MagicMock(**kwargs)
    if name == "scalars" and ".execute()" in parent_repr:
        return MagicMock(**kwargs)
    return _ORIG_ASYNCMOCK_GET_CHILD(self, **kwargs)


AsyncMock._get_child_mock = _patched_asyncmock_get_child_mock
