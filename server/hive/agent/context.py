"""ContextManager — keeps LLM messages within the context window budget."""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog

from hive.tracing import span

if TYPE_CHECKING:
    from hive.agent.llm import LLMClient

logger = structlog.get_logger("hive.agent.context")

# 20% safety buffer on all token budget calculations.
# Token estimation from character counting undercounts by 30-50% for mixed
# Chinese/English/JSON.  Shrinking the budget prevents context overflow and
# the catastrophic Layer 3 fallback (drop to last 2 messages).
SAFETY_MARGIN: float = 1.2


class ContextManager:
    """Manages context window usage for an agent's message list.

    Strategy (referencing pi-mono transformContext):
    - Layer 1 (prevent): ``fit_messages()`` trims before every LLM call.
    - Layer 2 (compress): ``compact_if_needed()`` summarises mid-loop when usage > threshold.
    - Layer 3 (fallback): caller detects overflow error and retries with only the last 2 messages.
    """

    def __init__(self, llm_client: LLMClient):
        self.llm = llm_client
        # Reserve 15 % for output tokens, then apply safety margin for estimation errors
        self.max_input_tokens: int = int(llm_client.context_window * 0.85 / SAFETY_MARGIN)
        # Track whether flush has already run in the current compaction cycle
        self._flush_done_for_current_compaction: bool = False

    def fit_messages(self, system_prompt: str, messages: list[dict]) -> list[dict]:
        """Trim ``messages`` so that system_prompt + messages fit within budget.

        Always protects the most-recent 4 messages (roughly 2 dialogue turns + current user
        message). Older history is dropped from the front when the budget is exhausted.
        """
        system_tokens = self.llm.count_tokens([{"role": "system", "content": system_prompt}])

        if len(messages) <= 4:
            return messages

        protected = messages[-4:]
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

        history = messages[:-4]
        fitted_history: list[dict] = []
        used = 0
        for msg in reversed(history):
            msg_tokens = self.llm.count_tokens([msg])
            if used + msg_tokens > remaining:
                break
            fitted_history.insert(0, msg)
            used += msg_tokens

        return fitted_history + protected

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
        total = self.llm.count_tokens(
            [{"role": "system", "content": system_prompt}] + messages
        )
        usage_ratio = total / self.max_input_tokens

        if usage_ratio < threshold:
            # Usage is back under threshold — a new compaction cycle can start.
            self._flush_done_for_current_compaction = False
            return messages

        split_point = max(int(len(messages) * 0.6), 2)
        old_messages = messages[:split_point]
        recent_messages = messages[split_point:]

        logger.info(
            "context.compact_triggered",
            usage_ratio=round(usage_ratio, 3),
            old_count=len(old_messages),
            recent_count=len(recent_messages),
        )

        # Memory flush: extract durable facts before the lossy summarisation step.
        # Runs at most once per compaction cycle so we don't hammer the LLM.
        if memory_system is not None and not self._flush_done_for_current_compaction:
            await self._memory_flush(messages, memory_system)
            self._flush_done_for_current_compaction = True

        async with span("context.compact"):
            summary = await self._summarize(old_messages)
        # _flush_done_for_current_compaction stays True until ratio drops below threshold

        return [
            {"role": "user", "content": f"[Conversation history summary]\n{summary}"},
            {"role": "assistant", "content": "Understood, I have reviewed the prior conversation."},
        ] + recent_messages

    async def _memory_flush(self, messages: list[dict], memory_system) -> None:
        """Extract durable facts from messages and append to today's memory log.

        Runs a single cheap LLM call before compaction. Any one-time critical
        information (deadlines, preferences, config decisions) is written to
        memory/YYYY-MM-DD.md so it survives the lossy summarisation step.

        Silently skips when the memory_system has no LLM client.
        """
        from datetime import date

        if not hasattr(memory_system, "_llm_client") or memory_system._llm_client is None:
            logger.debug("context.flush_skipped_no_llm")
            return

        conversation_text = "\n".join(
            f"[{m['role']}] {str(m.get('content', ''))[:400]}"
            for m in messages
            if m.get("content")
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

            today_log = memory_system.project_dir / "memory" / f"{date.today().isoformat()}.md"
            today_log.parent.mkdir(parents=True, exist_ok=True)
            with today_log.open("a", encoding="utf-8") as f:
                f.write(f"\n<!-- flush before compaction -->\n{text}\n")

            logger.info("context.memory_flushed", log=str(today_log))
        except Exception as exc:
            logger.warning("context.flush_failed", error=str(exc))

    async def _summarize(self, messages: list[dict]) -> str:
        """Ask the LLM to produce a compact summary of ``messages``."""
        conversation_text = "\n".join(
            f"[{m['role']}] {str(m.get('content', ''))[:500]}"
            for m in messages
            if m.get("content")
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

    def estimate_usage_ratio(self, system_prompt: str, messages: list[dict]) -> float:
        """Return current token usage as a fraction of the allowed input budget."""
        total = self.llm.count_tokens(
            [{"role": "system", "content": system_prompt}] + messages
        )
        return total / self.max_input_tokens
