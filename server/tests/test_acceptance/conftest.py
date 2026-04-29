"""Shared fixtures for acceptance / E2E scenario tests.

The three core fixtures:
  1. ScriptedLLMProvider — deterministic LLM substitute (pre-arranged responses)
  2. mock_session_factory — async session mock for DB assertions
  3. agent_factory — builds a real HiveAgent with real ToolRegistry, wired to
     ScriptedLLMProvider and mock DB

Layer 1 (tool-level) fixtures:
  4. StatefulDBMock — in-memory DB mock that tracks inserts/queries
  5. tool_factory — creates tools directly with tmp_path workspace + StatefulDBMock

These are designed so the *real* agent runtime loop runs (message assembly,
tool orchestration, memory persistence, tracing), with only the LLM network
call and DB engine replaced.
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

from hive.agent.config import AgentConfig, DelegationConfig, LLMConfig, MemoryConfig
from hive.agent.memory_search import _embed_text
from hive.agent.providers.base import LLMProvider, LLMResponse, TokenUsage, ToolCall
from hive.agent.runtime import HiveAgent
from hive.agent.scope import AgentScope
from hive.skills.assignments import normalize_skill_assignments

# ---------------------------------------------------------------------------
# 1. ScriptedLLMProvider
# ---------------------------------------------------------------------------


@dataclass
class ScriptedLLMProvider(LLMProvider):
    """Returns pre-arranged ``LLMResponse`` objects in order.

    Attributes:
        script: Ordered list of responses the provider will return.
        call_log: Captured ``(messages, tools)`` tuples from each call — useful
                  for asserting what the agent actually sent to the LLM.
    """

    script: list[LLMResponse] = field(default_factory=list)
    call_log: list[dict[str, Any]] = field(default_factory=list, repr=False)
    _cursor: int = field(default=0, repr=False)

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        self.call_log.append({"messages": list(messages), "tools": tools})
        if self._cursor >= len(self.script):
            raise RuntimeError(
                f"ScriptedLLMProvider exhausted: {len(self.script)} responses "
                f"scripted but call #{self._cursor + 1} received"
            )
        resp = self.script[self._cursor]
        self._cursor += 1
        return resp

    def count_tokens(self, messages: list[dict]) -> int:
        return sum(len(json.dumps(m)) for m in messages)

    @property
    def context_window(self) -> int:
        return 128_000

    @property
    def max_output_tokens(self) -> int:
        return 4096


# ---------------------------------------------------------------------------
# Response builders (syntactic sugar)
# ---------------------------------------------------------------------------


def text_response(text: str) -> LLMResponse:
    """LLM response with only text (no tool calls)."""
    return LLMResponse(
        text=text,
        tool_calls=None,
        usage=TokenUsage(input_tokens=50, output_tokens=20),
        stop_reason="stop",
    )


def tool_response(
    *calls: tuple[str, dict],
    text: str = "",
) -> LLMResponse:
    """LLM response containing one or more tool calls.

    Each ``call`` is ``(tool_name, arguments_dict)``.
    """
    tool_calls = [ToolCall(id=f"call_{uuid.uuid4().hex[:8]}", name=name, arguments=args) for name, args in calls]
    return LLMResponse(
        text=text,
        tool_calls=tool_calls,
        usage=TokenUsage(input_tokens=60, output_tokens=30),
        stop_reason="tool_use",
    )


def disable_runtime_tool_approvals(agent: HiveAgent) -> None:
    """Keep legacy acceptance scripts focused on direct tool-chain behavior."""
    agent.runtime_policy = replace(
        agent.runtime_policy,
        tools=replace(agent.runtime_policy.tools, approval_required_tool_names=frozenset()),
    )


# ---------------------------------------------------------------------------
# 2. Mock session factory
# ---------------------------------------------------------------------------


def _stub_execute_result() -> MagicMock:
    """Return an execute result that behaves like a real DB row exists.

    - ``scalar_one_or_none`` → None (for queries expecting optional single value)
    - ``scalars().all()`` → empty list (for collection queries)
    - ``scalars().first()`` → a stub object (so update_one doesn't raise NotFoundError)
    """
    stub_row = MagicMock()  # acts as a found DB row
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    result.scalars.return_value.all.return_value = []
    result.scalars.return_value.first.return_value = stub_row
    return result


@pytest.fixture()
def mock_session_factory():
    """Return a callable that produces async context-manager sessions.

    The session mock simulates enough DB behavior for the agent runtime:
    - ``execute()`` returns results where ``.scalars().first()`` finds a row
      (prevents NotFoundError in update_one)
    - ``add()``, ``commit()`` are no-ops
    """
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    session.add = MagicMock()
    session.execute = AsyncMock(return_value=_stub_execute_result())
    session.commit = AsyncMock()
    factory = MagicMock(return_value=session)
    factory._session = session  # convenient handle for assertions
    return factory


# ---------------------------------------------------------------------------
# 3. Agent factory
# ---------------------------------------------------------------------------


@pytest.fixture()
def agent_factory(tmp_path: Path, mock_session_factory):
    """Build a real ``HiveAgent`` wired to a ``ScriptedLLMProvider``.

    Usage::

        agent, provider = agent_factory(
            role="keeper",
            tools=["create_scout", "install_skill"],
            llm_script=[
                tool_response(("create_scout", {...})),
                text_response("Done."),
            ],
        )
        result = await agent.run("create a scout")
    """

    def _make(
        *,
        role: str = "keeper",
        agent_id: str | None = None,
        project_id: str = "test_project",
        group_id: str | None = None,
        system_prompt: str = "You are a test agent.",
        tools: list[str] | None = None,
        installed_skills: list[object] | None = None,
        llm_script: list[LLMResponse] | None = None,
        compact_enabled: bool = False,
        max_turns: int = 20,
        delegation: DelegationConfig | None = None,
        pool=None,
    ) -> tuple[HiveAgent, ScriptedLLMProvider]:
        resolved_id = agent_id or f"{role}:{project_id}"

        # Prepare memory file
        memory_dir = tmp_path / "projects" / project_id
        if group_id:
            memory_dir = memory_dir / "groups" / group_id
        memory_dir.mkdir(parents=True, exist_ok=True)
        memory_path = memory_dir / "MEMORY.md"
        if not memory_path.exists():
            memory_path.write_text("", encoding="utf-8")

        config = AgentConfig(
            agent_id=resolved_id,
            role=role,
            system_prompt=system_prompt,
            scope=AgentScope(
                project_id=project_id,
                group_id=group_id,
                agent_id=resolved_id,
            ),
            memory_config=MemoryConfig(
                path=str(memory_path),
                compact_enabled=compact_enabled,
                session_scratch_enabled=False,
            ),
            llm=LLMConfig(model="qwen3-max"),
            tools=tools or [],
            skills=normalize_skill_assignments(installed_skills),
            max_turns=max_turns,
            delegation=delegation or DelegationConfig(),
        )

        provider = ScriptedLLMProvider(script=llm_script or [])

        # Patch create_provider so HiveAgent.__init__ doesn't need a real
        # API key or network access.  We swap in ScriptedLLMProvider immediately
        # after construction.
        with patch("hive.agent.llm.create_provider", return_value=provider):
            agent = HiveAgent(
                config,
                session_factory=mock_session_factory,
                pool=pool,
            )
        memory_search = agent.memory._get_memory_search()
        if memory_search is not None:
            memory_search._embedder.embed = AsyncMock(side_effect=lambda text: _embed_text(text))

        return agent, provider

    return _make


# ---------------------------------------------------------------------------
# 4. StatefulDBMock — in-memory DB mock for tool-level tests
# ---------------------------------------------------------------------------


class StatefulDBMock:
    """In-memory DB mock that tracks inserts and returns them on query.

    Simulates enough ScopedDB behavior for tool sequences to work
    (e.g., create_scout inserts a group, then install_skill can query it).
    """

    def __init__(self, scope: AgentScope):
        self._tables: dict[str, list[dict]] = defaultdict(list)
        self.scope = scope
        self._id_counter = 0

    async def insert(self, table: str, **data: Any) -> dict:
        """Append to in-memory table, return data with auto-generated id."""
        self._id_counter += 1
        if "id" not in data:
            data["id"] = self._id_counter
        data["project_id"] = self.scope.project_id
        self._tables[table].append(data)
        return data

    async def query(self, table: str, **filters: Any) -> list[dict]:
        """Filter in-memory table by exact match on all filters."""
        rows = self._tables.get(table, [])
        if not filters:
            return list(rows)
        return [row for row in rows if all(row.get(k) == v for k, v in filters.items())]

    async def update_one(self, table: str, row_id: Any, **data: Any) -> dict | None:
        """Find row by id, update in place."""
        for row in self._tables.get(table, []):
            if row.get("id") == row_id:
                row.update(data)
                return row
        return None

    async def get_by_id(self, table: str, row_id: Any) -> dict | None:
        """Find single row by id."""
        for row in self._tables.get(table, []):
            if row.get("id") == row_id:
                return row
        return None

    def seed(self, table: str, rows: list[dict]) -> None:
        """Seed table with initial data (for test setup)."""
        for row in rows:
            self._tables[table].append(dict(row))

    @property
    def tables(self) -> dict[str, list[dict]]:
        """Direct access to in-memory state for assertions."""
        return self._tables


# ---------------------------------------------------------------------------
# 5. Tool factory
# ---------------------------------------------------------------------------


def _scope(project_id: str = "test_proj", group_id: str | None = None) -> AgentScope:
    role = "scout" if group_id else "keeper"
    return AgentScope(
        project_id=project_id,
        group_id=group_id,
        agent_id=f"{role}:{project_id}",
    )


@pytest.fixture()
def tool_scope():
    """Return a default keeper scope for tool tests."""
    return _scope()


@pytest.fixture()
def stateful_db(tool_scope):
    """Return a StatefulDBMock for the default tool scope."""
    return StatefulDBMock(tool_scope)


# ---------------------------------------------------------------------------
# 6. Project workspace scaffold
# ---------------------------------------------------------------------------


@pytest.fixture()
def project_workspace(tmp_path: Path):
    """Create a realistic project workspace directory tree.

    Returns (workspace_root, project_id) so tests can assert filesystem state.
    """
    project_id = "openhive-internal"
    root = tmp_path / "projects" / project_id
    root.mkdir(parents=True)

    # Core files
    (root / "IDENTITY.md").write_text(
        "You are the Keeper of the OpenHive Internal project.\n",
        encoding="utf-8",
    )
    (root / "MEMORY.md").write_text("", encoding="utf-8")
    (root / "SCOUTS_REGISTRY.md").write_text("# Scouts\n", encoding="utf-8")
    (root / "HEARTBEAT.md").write_text("All agents healthy.\n", encoding="utf-8")

    config = {
        "project": {"name": "OpenHive Internal", "id": project_id},
        "installed_skills": [],
    }
    (root / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")

    # Memory dir
    (root / "memory").mkdir()

    # Groups dir
    (root / "groups").mkdir()

    # Skills dirs
    (root / "skills" / "promoted").mkdir(parents=True)
    (root / "skills" / "drafts").mkdir(parents=True)

    return root, project_id


def create_group_dir(
    workspace_root: Path,
    chat_id: str,
    group_type: str = "internal",
    installed_skills: list[str] | None = None,
) -> Path:
    """Create a group sub-directory with config.yaml and MEMORY.md."""
    group_dir = workspace_root / "groups" / chat_id
    group_dir.mkdir(parents=True, exist_ok=True)

    config = {
        "group": {"chat_id": chat_id, "type": group_type},
        "installed_skills": [{"name": s, "version": "1.0.0"} for s in (installed_skills or [])],
    }
    (group_dir / "config.yaml").write_text(yaml.dump(config), encoding="utf-8")
    (group_dir / "MEMORY.md").write_text("", encoding="utf-8")
    return group_dir


# ---------------------------------------------------------------------------
# 7. Skill stub helpers
# ---------------------------------------------------------------------------

SKILL_STUBS_DIR = Path(__file__).parent / "skills"


def install_skill_stub(
    workspace_root: Path,
    skill_name: str,
    *,
    version: str = "1.0.0",
    network_access: bool = False,
    stub_dir: Path | None = None,
) -> Path:
    """Copy a skill stub into the workspace promoted/ dir.

    If ``stub_dir`` is None, looks for a matching directory under
    ``tests/test_acceptance/skills/{skill_name}/``.
    """
    src = stub_dir or (SKILL_STUBS_DIR / skill_name)
    dest = workspace_root / "skills" / "promoted" / skill_name
    if dest.exists():
        import shutil

        shutil.rmtree(dest)
    dest.mkdir(parents=True)

    # SKILL.md
    skill_md = f"""---
name: {skill_name}
version: "{version}"
skill_type: handler
network_access: {str(network_access).lower()}
timeout_seconds: 10
---

# {skill_name}

Test skill stub for acceptance tests.
"""
    (dest / "SKILL.md").write_text(skill_md, encoding="utf-8")

    # scripts/run.py — copy from stubs dir if exists, else write a pass-through
    scripts_dir = dest / "scripts"
    scripts_dir.mkdir()
    stub_script = src / "scripts" / "run.py"
    if stub_script.exists():
        (scripts_dir / "run.py").write_text(stub_script.read_text(encoding="utf-8"), encoding="utf-8")
    else:
        (scripts_dir / "run.py").write_text(_DEFAULT_STUB_SCRIPT, encoding="utf-8")

    return dest


_DEFAULT_STUB_SCRIPT = """\
#!/usr/bin/env python3
\"\"\"Default pass-through skill stub.\"\"\"
import json, sys

data = json.load(sys.stdin)
json.dump({"result": data, "error": None}, sys.stdout)
"""
