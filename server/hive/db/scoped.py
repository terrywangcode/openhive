"""ScopedDB — All DB operations are constrained by scope."""

from hive.agent.scope import AgentScope


class ScopedDB:

    def __init__(self, scope: AgentScope):
        self.scope = scope

    async def query(self, table: str, **kwargs):
        # TODO: implement — auto-inject project_id/group_id filters
        raise NotImplementedError

    async def insert(self, table: str, **data):
        # TODO: implement — auto-inject project_id/group_id
        raise NotImplementedError
