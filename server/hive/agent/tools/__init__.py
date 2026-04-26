"""Tool module — base class, registry, and built-in tool bootstrap."""

from hive.agent.tools.bootstrap import load_default_tool_modules

# Import the shipped tool modules so their @register_tool decorators execute
# before any ToolRegistry is instantiated. Optional built-in capability packs
# still register as first-class tools; this split keeps their packaging intent
# explicit instead of treating them as monolithic runtime core.
load_default_tool_modules()
