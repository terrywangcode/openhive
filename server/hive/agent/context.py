"""ContextManager — keeps LLM messages within the context window budget."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import structlog

from hive.agent.runtime_policy import ContextRuntimePolicy, RuntimePolicy, build_runtime_policy
from hive.tracing import span

if TYPE_CHECKING:
    from hive.agent.llm import LLMClient

logger = structlog.get_logger("hive.agent.context")

# Backwards-compatible alias for the shared context safety margin.
SAFETY_MARGIN: float = ContextRuntimePolicy().token_safety_margin


@dataclass(slots=True)
class ContextLayers:
    protected: list[dict]
    recent_dialogue: list[dict]
    recent_tool_results: list[dict]


@dataclass(slots=True)
class DialogueCompactionResult:
    summary: str
    split_strategy: str
    chunk_count: int
    fallback_used: bool
    fallback_chunk_count: int


@dataclass(slots=True)
class CompactionMetadata:
    triggered: bool
    usage_ratio: float
    split_strategy: str
    chunk_count: int
    fallback_used: bool
    fallback_chunk_count: int
    old_message_count: int
    recent_message_count: int
    old_dialogue_count: int
    old_tool_result_count: int

    def to_payload(self) -> dict[str, object]:
        return {
            "usage_ratio": self.usage_ratio,
            "split_strategy": self.split_strategy,
            "chunk_count": self.chunk_count,
            "fallback_used": self.fallback_used,
            "fallback_chunk_count": self.fallback_chunk_count,
            "old_message_count": self.old_message_count,
            "recent_message_count": self.recent_message_count,
            "old_dialogue_count": self.old_dialogue_count,
            "old_tool_result_count": self.old_tool_result_count,
            "triggered": self.triggered,
        }


class ContextManager:
    """Manages context window usage for an agent's message list.

    Strategy (referencing pi-mono transformContext):
    - Layer 1 (prevent): ``fit_messages()`` trims before every LLM call.
    - Layer 2 (compress): ``compact_if_needed()`` summarises old dialogue and compacts
      old tool history separately when usage > threshold.
    - Layer 3 (fallback): caller detects overflow error and retries with only the last 2 messages.

    The layered policy is deliberate:
    - recent dialogue has higher retention priority than older tool output
    - old tool results are treated as a different compaction target from conversation
    - durable memory extraction and session scratch memory operate outside this class
    """

    def __init__(self, llm_client: LLMClient, *, runtime_policy: RuntimePolicy | None = None):
        self.llm = llm_client
        self.runtime_policy = runtime_policy or build_runtime_policy()
        self.policy: ContextRuntimePolicy = self.runtime_policy.context
        # Reserve output budget, then shrink for mixed-language token-estimation error.
        self.max_input_tokens = int(
            llm_client.context_window * (1 - self.policy.output_token_reserve_ratio) / self.policy.token_safety_margin
        )
        # Track whether flush has already run in the current compaction cycle
        self._flush_done_for_current_compaction: bool = False
        self.last_compaction_metadata = CompactionMetadata(
            triggered=False,
            usage_ratio=0.0,
            split_strategy="none",
            chunk_count=0,
            fallback_used=False,
            fallback_chunk_count=0,
            old_message_count=0,
            recent_message_count=0,
            old_dialogue_count=0,
            old_tool_result_count=0,
        )

    def fit_messages(self, system_prompt: str, messages: list[dict]) -> list[dict]:
        """Trim ``messages`` so that system_prompt + messages fit within budget.

        Always protects the most-recent 4 messages (roughly 2 dialogue turns + current user
        message). Older history is dropped from the front when the budget is exhausted.
        """
        system_tokens = self.llm.count_tokens([{"role": "system", "content": system_prompt}])

        if len(messages) <= self.policy.protected_message_count:
            return messages

        protected = messages[-self.policy.protected_message_count :]
        protected_tokens = self.llm.count_tokens(protected)

        remaining = self.max_input_tokens - system_tokens - protected_tokens
        if remaining <= 0:
            logger.warning(
                "context.protected_zone_overflow",
                max_input=self.max_input_tokens,
                system=system_tokens,
                protected=protected_tokens,
            )
            return messages[-1:]

        history = messages[: -self.policy.protected_message_count]
        dialogue_history = [msg for msg in history if msg.get("role") != "tool"]
        tool_history = [msg for msg in history if msg.get("role") == "tool"]

        recent_dialogue, used_dialogue = self._take_recent_messages(dialogue_history, remaining)
        remaining_after_dialogue = remaining - used_dialogue
        recent_tool_results, used_tools = self._take_recent_messages(
            tool_history,
            remaining_after_dialogue,
        )

        layered = self._merge_layers(
            history,
            ContextLayers(
                protected=protected,
                recent_dialogue=recent_dialogue,
                recent_tool_results=recent_tool_results,
            ),
        )

        return self._repair_tool_call_sequences(layered + protected)

    async def compact_if_needed(
        self,
        system_prompt: str,
        messages: list[dict],
        threshold: float = 0.75,
        memory_system=None,
    ) -> list[dict]:
        """Summarise the oldest 60 % of messages when token usage exceeds ``threshold``.

        Called inside the agent loop after each tool round to avoid mid-conversation overflow.

        Args:
            memory_system: Optional MemorySystem instance.  When provided, a memory
                flush is performed once per compaction cycle before summarisation —
                extracting durable facts to memory/YYYY-MM-DD.md so they survive
                the lossy compaction step.
        """
        total = self.llm.count_tokens([{"role": "system", "content": system_prompt}] + messages)
        usage_ratio = total / self.max_input_tokens

        if not self.policy.compaction_required(usage_ratio, threshold=threshold):
            # Usage is back under threshold — a new compaction cycle can start.
            self._flush_done_for_current_compaction = False
            self.last_compaction_metadata = CompactionMetadata(
                triggered=False,
                usage_ratio=round(usage_ratio, 3),
                split_strategy="none",
                chunk_count=0,
                fallback_used=False,
                fallback_chunk_count=0,
                old_message_count=0,
                recent_message_count=len(messages),
                old_dialogue_count=0,
                old_tool_result_count=0,
            )
            return messages

        split_point = max(int(len(messages) * self.policy.dialogue_split_ratio), 2)
        old_messages = messages[:split_point]
        recent_messages = messages[split_point:]
        old_dialogue = [msg for msg in old_messages if msg.get("role") != "tool"]
        old_tool_results = [msg for msg in old_messages if msg.get("role") == "tool"]

        logger.info(
            "context.compact_triggered",
            usage_ratio=round(usage_ratio, 3),
            old_count=len(old_messages),
            recent_count=len(recent_messages),
            policy="layered",
        )

        # Memory flush: extract durable facts before the lossy summarisation step.
        # Runs at most once per compaction cycle so we don't hammer the LLM.
        if (
            memory_system is not None
            and self.policy.flush_durable_memory_before_compaction
            and not self._flush_done_for_current_compaction
        ):
            await self._memory_flush(messages, memory_system)
            self._flush_done_for_current_compaction = True

        summary_messages: list[dict] = []
        dialogue_result: DialogueCompactionResult | None = None
        async with span("context.compact"):
            if old_dialogue:
                dialogue_result = await self._summarize_dialogue_staged(old_dialogue)
                summary_messages.extend(
                    [
                        {"role": "user", "content": f"[Conversation history summary]\n{dialogue_result.summary}"},
                        {
                            "role": "assistant",
                            "content": "Understood, I have reviewed the prior conversation.",
                        },
                    ]
                )
        if old_tool_results:
            summary_messages.append(
                {
                    "role": "user",
                    "content": self._compact_tool_history(old_tool_results),
                }
            )
        # _flush_done_for_current_compaction stays True until ratio drops below threshold

        self.last_compaction_metadata = CompactionMetadata(
            triggered=True,
            usage_ratio=round(usage_ratio, 3),
            split_strategy=dialogue_result.split_strategy if dialogue_result is not None else "tool_history_only",
            chunk_count=dialogue_result.chunk_count if dialogue_result is not None else 0,
            fallback_used=dialogue_result.fallback_used if dialogue_result is not None else False,
            fallback_chunk_count=dialogue_result.fallback_chunk_count if dialogue_result is not None else 0,
            old_message_count=len(old_messages),
            recent_message_count=len(recent_messages),
            old_dialogue_count=len(old_dialogue),
            old_tool_result_count=len(old_tool_results),
        )

        return self._repair_tool_call_sequences(summary_messages + recent_messages)

    async def _memory_flush(self, messages: list[dict], memory_system) -> None:
        """Extract durable facts from messages and append to today's memory log.

        Runs a single cheap LLM call before compaction. Any one-time critical
        information (deadlines, preferences, config decisions) is written to
        memory/YYYY-MM-DD.md so it survives the lossy summarisation step.

        Silently skips when the memory_system has no LLM client.
        """
        if not hasattr(memory_system, "_llm_client") or memory_system._llm_client is None:
            logger.debug("context.flush_skipped_no_llm")
            return

        conversation_text = "\n".join(
            f"[{m['role']}] {str(m.get('content', ''))[:400]}" for m in messages if m.get("content")
        )
        try:
            resp = await memory_system._llm_client.chat(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a memory extraction assistant. "
                            "Context is about to be compressed. Review ALL messages below and "
                            "extract any critical facts worth preserving: key decisions, deadlines, "
                            "customer preferences, configuration choices, action items. "
                            "Output: bullet list, one sentence each. "
                            "Reply with exactly '<NOTHING>' if nothing is worth preserving."
                        ),
                    },
                    {"role": "user", "content": conversation_text},
                ]
            )
            text = resp.text.strip()
            if "<NOTHING>" in text:
                return

            today_log = await memory_system.append_log_block(
                text,
                marker="flush before compaction",
            )

            logger.info("context.memory_flushed", log=str(today_log))
        except Exception as exc:
            logger.warning("context.flush_failed", error=str(exc))

    async def _summarize(self, messages: list[dict]) -> str:
        """Ask the LLM to produce a compact summary of ``messages``."""
        conversation_text = "\n".join(
            f"[{m['role']}] {str(m.get('content', ''))[:500]}" for m in messages if m.get("content")
        )
        resp = await self.llm.chat(
            [
                {
                    "role": "system",
                    "content": (
                        "You are a conversation summariser. Condense the conversation below "
                        "into a concise bullet-point summary.\n"
                        "Must keep: key decisions, configuration changes, action items, user preferences.\n"
                        "Must keep: agent identity adjustments, personality or style changes requested by the user.\n"
                        "Must keep: all opaque identifiers exactly as written — "
                        "project IDs, group IDs, user IDs, commit hashes, file paths, URLs "
                        "(never paraphrase or abbreviate these).\n"
                        "May omit: pleasantries, repeated confirmations, intermediate reasoning steps.\n"
                        "Output format: bullet list, one sentence each."
                    ),
                },
                {"role": "user", "content": conversation_text},
            ]
        )
        return resp.text

    async def _summarize_dialogue_staged(self, messages: list[dict]) -> DialogueCompactionResult:
        """Summarize dialogue in one pass or in bounded chunks with fallback."""
        chunk_size = max(self.policy.dialogue_chunk_message_count, 1)
        if len(messages) <= chunk_size:
            try:
                summary = await self._summarize(messages)
                return DialogueCompactionResult(
                    summary=summary,
                    split_strategy="single_pass",
                    chunk_count=1,
                    fallback_used=False,
                    fallback_chunk_count=0,
                )
            except Exception as exc:
                logger.warning("context.compact_single_pass_fallback", error=str(exc))
                return DialogueCompactionResult(
                    summary=self._fallback_dialogue_summary(messages),
                    split_strategy="single_pass_fallback",
                    chunk_count=1,
                    fallback_used=True,
                    fallback_chunk_count=1,
                )

        chunks = [messages[index : index + chunk_size] for index in range(0, len(messages), chunk_size)]
        chunk_summaries: list[str] = []
        fallback_chunk_count = 0

        for chunk_index, chunk in enumerate(chunks, start=1):
            try:
                chunk_summary = await self._summarize(chunk)
            except Exception as exc:
                fallback_chunk_count += 1
                logger.warning(
                    "context.compact_chunk_fallback",
                    chunk_index=chunk_index,
                    error=str(exc),
                )
                chunk_summary = self._fallback_dialogue_summary(chunk)
            chunk_summaries.append(f"[Chunk {chunk_index}]\n{chunk_summary}")

        try:
            final_summary = await self._summarize_chunk_summaries(chunk_summaries)
            return DialogueCompactionResult(
                summary=final_summary,
                split_strategy="chunked_dialogue",
                chunk_count=len(chunks),
                fallback_used=fallback_chunk_count > 0,
                fallback_chunk_count=fallback_chunk_count,
            )
        except Exception as exc:
            logger.warning("context.compact_final_fallback", error=str(exc))
            return DialogueCompactionResult(
                summary=self._fallback_chunk_synthesis(chunk_summaries),
                split_strategy="chunked_dialogue_fallback",
                chunk_count=len(chunks),
                fallback_used=True,
                fallback_chunk_count=max(fallback_chunk_count, 1),
            )

    async def _summarize_chunk_summaries(self, chunk_summaries: list[str]) -> str:
        """Synthesize chunk summaries into one final bounded summary."""
        joined_summaries = "\n\n".join(chunk_summaries)
        resp = await self.llm.chat(
            [
                {
                    "role": "system",
                    "content": (
                        "You are a conversation summariser. Combine the chunk summaries below into one "
                        "compact bullet summary.\n"
                        "Must keep: key decisions, configuration changes, action items, user preferences.\n"
                        "Must keep: opaque identifiers exactly as written — project IDs, group IDs, user IDs, "
                        "commit hashes, file paths, URLs, task IDs, and other state references.\n"
                        "Output format: bullet list, one sentence each."
                    ),
                },
                {"role": "user", "content": joined_summaries},
            ]
        )
        return resp.text

    def _fallback_dialogue_summary(self, messages: list[dict]) -> str:
        """Return a deterministic bounded summary when LLM summarization fails."""
        bullets = ["- [Fallback summary] Preserved recent dialogue excerpts because summarization failed."]
        limit = self.policy.fallback_summary_message_count
        max_chars = self.policy.fallback_summary_max_chars

        for message in messages[-limit:]:
            content = " ".join(str(message.get("content", "")).split())
            if not content:
                continue
            bullets.append(f"- {message.get('role', 'unknown')}: {content[:max_chars]}")

        return "\n".join(bullets)

    def _fallback_chunk_synthesis(self, chunk_summaries: list[str]) -> str:
        """Collapse chunk summaries deterministically when final synthesis fails."""
        bullets = ["- [Fallback summary] Combined chunk summaries directly because final synthesis failed."]
        for chunk_summary in chunk_summaries:
            flattened = " ".join(chunk_summary.split())
            bullets.append(f"- {flattened[: self.policy.fallback_summary_max_chars]}")
        return "\n".join(bullets)

    def _compact_tool_history(self, messages: list[dict]) -> str:
        """Return a deterministic summary of older tool activity."""
        lines = [f"[Earlier tool activity]\n- {len(messages)} older tool result(s) omitted from full history."]
        for msg in messages[-5:]:
            tool_use_id = msg.get("tool_use_id", "unknown")
            content = str(msg.get("content", "")).replace("\n", " ")[:160]
            lines.append(f"- tool_use_id={tool_use_id}: {content}")
        return "\n".join(lines)

    def _take_recent_messages(
        self,
        messages: list[dict],
        budget: int,
    ) -> tuple[list[dict], int]:
        if budget <= 0:
            return [], 0

        fitted: list[dict] = []
        used = 0
        for msg in reversed(messages):
            msg_tokens = self.llm.count_tokens([msg])
            if used + msg_tokens > budget:
                continue
            fitted.insert(0, msg)
            used += msg_tokens
        return fitted, used

    def _merge_layers(self, history: list[dict], layers: ContextLayers) -> list[dict]:
        selected_ids = {id(msg) for msg in layers.recent_dialogue + layers.recent_tool_results}
        return [msg for msg in history if id(msg) in selected_ids]

    def _repair_tool_call_sequences(self, messages: list[dict]) -> list[dict]:
        """Drop incomplete tool-call bundles so OpenAI-compatible APIs receive valid history."""
        repaired: list[dict] = []
        idx = 0

        while idx < len(messages):
            msg = messages[idx]

            if msg.get("role") == "tool":
                idx += 1
                continue

            tool_calls = msg.get("tool_calls")
            if not tool_calls:
                repaired.append(msg)
                idx += 1
                continue

            tool_results: list[dict] = []
            tool_result_ids: set[str] = set()
            cursor = idx + 1
            while cursor < len(messages) and messages[cursor].get("role") == "tool":
                tool_msg = messages[cursor]
                tool_results.append(tool_msg)
                tool_use_id = tool_msg.get("tool_use_id")
                if isinstance(tool_use_id, str):
                    tool_result_ids.add(tool_use_id)
                cursor += 1

            expected_ids = {tc["id"] for tc in tool_calls if isinstance(tc, dict) and isinstance(tc.get("id"), str)}
            if expected_ids and expected_ids.issubset(tool_result_ids):
                repaired.append(msg)
                repaired.extend(tool_results)

            idx = cursor

        return repaired

    def estimate_usage_ratio(self, system_prompt: str, messages: list[dict]) -> float:
        """Return current token usage as a fraction of the allowed input budget."""
        total = self.llm.count_tokens([{"role": "system", "content": system_prompt}] + messages)
        return total / self.max_input_tokens
