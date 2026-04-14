"""Prompt assembly for HiveAgent runtime."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from hive.agent.memory import MemorySystem


@dataclass(slots=True)
class RuntimeContext:
    current_date: str
    invocation_source: str
    sender: str | None = None
    restored_message_count: int = 0

    def render(self) -> str:
        lines = [
            f"- Current date: {self.current_date}",
            f"- Invocation source: {self.invocation_source}",
        ]
        if self.sender:
            lines.append(f"- Sender: {self.sender}")
        if self.restored_message_count:
            lines.append(f"- Restored session messages: {self.restored_message_count}")
        return "\n".join(lines)


@dataclass(slots=True)
class PromptLayer:
    name: str
    role: str
    content: str
    token_count: int


@dataclass(slots=True)
class PromptAssemblyMetadata:
    system_layer_names: list[str]
    memory_layer_names: list[str]
    token_counts: dict[str, int]
    runtime_context_chars: int
    restored_message_count: int
    auto_recall_fired: bool = False
    auto_recall_sources: list[str] = field(default_factory=list)
    auto_recall_query: str = ""


@dataclass(slots=True)
class PromptAssemblyResult:
    system_prompt: str
    messages: list[dict]
    metadata: PromptAssemblyMetadata
    layers: list[PromptLayer] = field(default_factory=list)


class PromptAssembler:
    """Builds the final LLM-facing prompt shape from structured runtime inputs."""

    def __init__(self, llm_client):
        self.llm = llm_client

    async def assemble(
        self,
        *,
        role_prompt: str,
        memory_system: MemorySystem,
        input_msg: str,
        sender: str | None,
        restored_messages: list[dict] | None = None,
        invocation_source: str = "human",
    ) -> PromptAssemblyResult:
        memory_layers = await memory_system.load_layers()
        retrieved_memory_layer, auto_recall_sources, auto_recall_query = await self._build_retrieved_memory_layer(
            memory_system=memory_system,
            input_msg=input_msg,
            restored_messages=restored_messages or [],
            existing_memory_layers=memory_layers,
        )
        runtime_context = RuntimeContext(
            current_date=date.today().isoformat(),
            invocation_source=invocation_source,
            sender=sender,
            restored_message_count=len(restored_messages or []),
        )
        runtime_layer = PromptLayer(
            name="runtime_context",
            role="system",
            content=f"## Runtime Context\n{runtime_context.render()}",
            token_count=self._count_text_tokens(f"## Runtime Context\n{runtime_context.render()}"),
        )
        role_layer = PromptLayer(
            name="role_prompt",
            role="system",
            content=role_prompt,
            token_count=self._count_text_tokens(role_prompt),
        )
        memory_prompt_layers = [
            PromptLayer(
                name=layer.name,
                role="system",
                content=layer.render(),
                token_count=layer.token_cost,
            )
            for layer in memory_layers
        ]
        if retrieved_memory_layer is not None:
            memory_prompt_layers.append(retrieved_memory_layer)
        system_layers = [role_layer, runtime_layer, *memory_prompt_layers]
        system_prompt = "\n\n".join(layer.content for layer in system_layers if layer.content)
        user_content = f"[From: {sender}] {input_msg}" if sender else input_msg
        messages = [dict(message) for message in (restored_messages or [])[-20:]]
        messages.append({"role": "user", "content": user_content})

        token_counts = {layer.name: layer.token_count for layer in system_layers}
        token_counts["system_total"] = sum(token_counts.values())
        metadata = PromptAssemblyMetadata(
            system_layer_names=[layer.name for layer in system_layers],
            memory_layer_names=[layer.name for layer in memory_prompt_layers],
            token_counts=token_counts,
            runtime_context_chars=len(runtime_layer.content),
            restored_message_count=len(restored_messages or []),
            auto_recall_fired=retrieved_memory_layer is not None,
            auto_recall_sources=auto_recall_sources,
            auto_recall_query=auto_recall_query,
        )
        return PromptAssemblyResult(
            system_prompt=system_prompt,
            messages=messages,
            metadata=metadata,
            layers=system_layers,
        )

    def _count_text_tokens(self, text: str) -> int:
        return self.llm.count_tokens([{"role": "system", "content": text}])

    async def _build_retrieved_memory_layer(
        self,
        *,
        memory_system: MemorySystem,
        input_msg: str,
        restored_messages: list[dict],
        existing_memory_layers,
    ) -> tuple[PromptLayer | None, list[str], str]:
        policy = memory_system.memory_policy
        query = input_msg.strip()
        if not policy.auto_recall_enabled or not query:
            return None, [], ""
        if len(query) < policy.auto_recall_min_query_chars and not restored_messages:
            return None, [], ""

        remaining_budget = max(
            memory_system.config.max_tokens - sum(layer.token_cost for layer in existing_memory_layers),
            0,
        )
        layer_budget = min(policy.auto_recall_max_tokens, remaining_budget)
        if layer_budget <= 0:
            return None, [], ""

        results = await memory_system.search_relevant_memory(
            query,
            top_k=policy.auto_recall_top_k,
        )
        if not results or results[0].score < policy.auto_recall_min_score:
            return None, [], ""

        selected_lines: list[str] = []
        selected_sources: list[str] = []
        for result in results:
            snippet = self._normalize_retrieved_snippet(
                result.chunk_text,
                max_chars=policy.auto_recall_snippet_max_chars,
            )
            if not snippet:
                continue
            candidate_line = f"- [{result.source_file}] {snippet}"
            candidate_content = "## Retrieved Memory\n" + "\n".join([*selected_lines, candidate_line])
            if self._count_text_tokens(candidate_content) > layer_budget:
                if selected_lines:
                    break
                continue
            selected_lines.append(candidate_line)
            selected_sources.append(result.source_file)

        if not selected_lines:
            return None, [], ""

        content = "## Retrieved Memory\n" + "\n".join(selected_lines)
        return (
            PromptLayer(
                name="retrieved_memory",
                role="system",
                content=content,
                token_count=self._count_text_tokens(content),
            ),
            selected_sources,
            query,
        )

    @staticmethod
    def _normalize_retrieved_snippet(text: str, *, max_chars: int) -> str:
        collapsed = " ".join(text.split())
        if len(collapsed) <= max_chars:
            return collapsed
        return f"{collapsed[: max_chars - 1].rstrip()}…"
