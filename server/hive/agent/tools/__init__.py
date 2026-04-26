"""Tool module — base class, registry, and role-specific tool implementations."""

# Import all tool modules so their @register_tool decorators execute and
# populate TOOL_REGISTRY before any ToolRegistry is instantiated.
from hive.agent.tools import browser_tools as _bt  # noqa: F401
from hive.agent.tools import keeper_tools as _kt  # noqa: F401
from hive.agent.tools import queen_tools as _qt  # noqa: F401
from hive.agent.tools import scout_tools as _st  # noqa: F401
from hive.agent.tools import search_tools as _srt  # noqa: F401
from hive.agent.tools import system_tools as _syt  # noqa: F401
