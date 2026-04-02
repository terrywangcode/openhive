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
        )
        return PromptAssemblyResult(
            system_prompt=system_prompt,
            messages=messages,
            metadata=metadata,
            layers=system_layers,
        )

    def _count_text_tokens(self, text: str) -> int:
        return self.llm.count_tokens([{"role": "system", "content": text}])
