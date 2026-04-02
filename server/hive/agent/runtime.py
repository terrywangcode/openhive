"""HiveAgent — the single unified agent runtime.

Keeper, Scout, and Queen are all instances of this class.
All differences are injected via AgentConfig; the runtime itself is scenario-agnostic.

Design references:
- pi-mono agent-loop.ts: dual loop, overflow detection, before/after hooks
- pi-mono api-registry.ts: provider registry, unified response format
- HiClaw: full transparency, HEARTBEAT.md heartbeat pattern
"""

from __future__ import annotations

import json
import re
import time
import uuid

import structlog

from hive.agent.config import AgentConfig
from hive.agent.config import RateLimitConfig as AgentRateLimitConfig
from hive.agent.context import ContextManager
from hive.agent.llm import LLMClient
from hive.agent.memory import MemorySystem
from hive.agent.providers.base import TokenUsage
from hive.agent.tool_output import microcompact_tool_results
from hive.agent.tools.registry import ToolRegistry
from hive.db.scoped import ScopedDB
from hive.errors import HiveError
from hive.tracing import drain_span_collector, flush_spans, get_trace_id, init_span_collector, span

logger = structlog.get_logger("hive.agent")

# Context overflow error patterns (referencing pi-mono overflow.ts)
_OVERFLOW_PATTERNS = [
    r"maximum context length",
    r"context_length_exceeded",
    r"prompt is too long",
    r"exceeds the model.*context",
    r"Request too large",
    r"too many tokens",
    r"input.*too long",
]
OVERFLOW_RE = re.compile("|".join(_OVERFLOW_PATTERNS), re.IGNORECASE)


class HiveAgent:
    """Unified agent runtime for Keeper, Scout, and Queen roles.

    Attributes:
        MAX_TURNS: guard against infinite tool-call loops.
    """

    MAX_TURNS = 20

    @staticmethod
    def _build_llm_rate_limit_config(config: AgentRateLimitConfig | None):
        """Convert agent config rate limits into the shared gateway config shape."""
        if config is None:
            return None

        from hive.gateway.rate_limiter import RateLimitConfig, RateLimitPolicy

        per_model = {
            model: RateLimitPolicy(
                requests_per_minute=model_cfg.get("requests_per_minute", config.default_rpm),
                tokens_per_hour=model_cfg.get("tokens_per_hour", config.default_tph),
            )
            for model, model_cfg in config.per_model.items()
        }
        return RateLimitConfig(
            default=RateLimitPolicy(
                requests_per_minute=config.default_rpm,
                tokens_per_hour=config.default_tph,
            ),
            per_model=per_model,
        )

    def __init__(
        self,
        config: AgentConfig,
        api_key: str | None = None,
        notification=None,
        session_factory=None,
        pool=None,
        rate_limit_backend=None,
    ):
        self.config = config
        self.scope = config.scope
        self.llm = LLMClient(
            config.llm,
            api_key=api_key,
            rate_limit_backend=rate_limit_backend,
            rate_limit_config=self._build_llm_rate_limit_config(config.rate_limits),
            rate_limit_key_prefix=self.scope.project_id,
        )
        self.memory = MemorySystem(config.memory_config, llm_client=self.llm)
        self.context_mgr = ContextManager(self.llm)
        self.tools: ToolRegistry | None = (
            ToolRegistry(
                config.tools,
                scope=self.scope,
                notification=notification,
                session_factory=session_factory,
                pool=pool,
            )
            if config.tools
            else None
        )
        self.db = ScopedDB(self.scope, session_factory)
        self._last_active = time.time()
        self._session_messages: list[dict] = []  # accumulated across run() calls; used by save_on_release

    async def run(self, input_msg: str, sender: str | None = None) -> str:
        """Core agent loop shared by all roles.

        Phases:
        1. Context assembly: load memory + build system prompt.
        2. Agent loop: LLM call → tool execution → repeat until no tool calls.
        3. Post-processing: persist memory, log metrics.

        Args:
            input_msg: The user message or scheduled prompt to process.
            sender: Display name of the sender (prepended to the user message if provided).

        Returns:
            The final text reply from the LLM.

        Raises:
            HiveError: on domain-level failures propagated from tools or DB.
            Exception: on unexpected LLM / infrastructure errors (caller must handle).
        """
        self._last_active = time.time()
        self._report_activity()
        init_span_collector()

        logger.info(
            "agent.run_started",
            agent_id=self.config.agent_id,
            input_preview=input_msg[:80],
            sender=sender,
            model=self.config.llm.model,
            tool_count=len(self.config.tools),
        )

        try:
            result = await self._run_inner(input_msg, sender)
        finally:
            # Flush collected spans to DB (best-effort)
            collected = drain_span_collector()
            await flush_spans(collected, self.db._session_factory)

        return result

    async def _run_inner(self, input_msg: str, sender: str | None) -> str:
        """Core agent loop body, wrapped by run() for span collection."""
        async with span(
            "agent.run",
            project_id=self.scope.project_id,
            agent_id=self.config.agent_id,
            sender=sender or "",
        ):
            # Phase 1: Context Assembly
            memory_context = await self.memory.load()
            system_prompt = self.config.system_prompt
            if memory_context:
                system_prompt = f"{system_prompt}\n\n{memory_context}"

            messages = self._init_messages(input_msg, sender)

            # Phase 2: Agent Loop
            total_usage = TokenUsage()
            resp = None
            session_start = time.time()
            llm_calls = 0
            tool_calls = 0

            for turn in range(self.MAX_TURNS):
                fitted = self.context_mgr.fit_messages(system_prompt, messages)
                logger.info(
                    "agent.turn_started",
                    agent_id=self.config.agent_id,
                    turn=turn,
                    message_count=len(fitted),
                )

                try:
                    resp = await self.llm.chat(
                        [{"role": "system", "content": system_prompt}] + fitted,
                        tools=self.tools.schemas() if self.tools else None,
                    )
                except Exception as exc:
                    logger.error(
                        "agent.llm_call_failed",
                        agent_id=self.config.agent_id,
                        turn=turn,
                        error_type=type(exc).__name__,
                        error=str(exc),
                    )
                    if self._is_overflow_error(exc):
                        logger.warning(
                            "agent.overflow_retry",
                            agent_id=self.config.agent_id,
                            turn=turn,
                        )
                        messages = messages[-2:]
                        continue
                    raise

                llm_calls += 1
                self._accumulate_usage(total_usage, resp.usage)
                await self._record_llm_usage(resp.usage)
                logger.info(
                    "agent.llm_call_ok",
                    agent_id=self.config.agent_id,
                    turn=turn,
                    has_tool_calls=bool(resp.tool_calls),
                    tool_call_names=[tc.name for tc in resp.tool_calls] if resp.tool_calls else [],
                    reply_preview=resp.text[:80] if resp.text else "",
                    stop_reason=resp.stop_reason,
                )

                if not resp.tool_calls:
                    messages.append({"role": "assistant", "content": resp.text})
                    await self.memory.refresh_session_scratch(messages)
                    break

                # Record assistant message with tool calls in OpenAI wire format
                messages.append(
                    {
                        "role": "assistant",
                        "content": resp.text or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.name,
                                    "arguments": json.dumps(tc.arguments),
                                },
                            }
                            for tc in resp.tool_calls
                        ],
                    }
                )

                # Execute tools
                if self.tools is None:
                    logger.error(
                        "agent.tool_call_without_registry",
                        agent_id=self.config.agent_id,
                    )
                    break
                tool_calls += len(resp.tool_calls)
                logger.info(
                    "agent.tool_exec_started",
                    agent_id=self.config.agent_id,
                    turn=turn,
                    tools=[tc.name for tc in resp.tool_calls],
                )
                tool_envelopes = await self.tools.execute_envelopes(resp.tool_calls)
                tool_envelopes = microcompact_tool_results(tool_envelopes)
                tool_results = [envelope.to_message() for envelope in tool_envelopes]
                logger.info(
                    "agent.tool_exec_done",
                    agent_id=self.config.agent_id,
                    turn=turn,
                    result_count=len(tool_results),
                    results_preview=[r.get("content", "")[:60] for r in tool_results],
                )
                messages.extend(tool_results)
                await self.memory.refresh_session_scratch(messages)

                # Mid-loop context compaction (passes memory_system so pre-compaction flush fires)
                messages = await self.context_mgr.compact_if_needed(
                    system_prompt, messages, memory_system=self.memory
                )

                # Checkpoint: persist last 20 messages for crash recovery (best-effort)
                await self._save_checkpoint(messages)

            else:
                logger.warning(
                    "agent.max_turns_reached",
                    agent_id=self.config.agent_id,
                    max_turns=self.MAX_TURNS,
                )
                # Phase 3 (error path): persist whatever partial response we have before raising
                if resp is not None:
                    try:
                        await self.memory.maybe_save(input_msg, resp, messages)
                    except Exception as save_exc:
                        logger.warning(
                            "agent.memory_save_failed_on_error",
                            agent_id=self.config.agent_id,
                            error=str(save_exc),
                        )
                raise HiveError(
                    f"Agent {self.config.agent_id!r} produced no response after "
                    f"{self.MAX_TURNS} turns — possible infinite tool-call loop"
                )

            # Phase 3: Post-Processing
            if resp is not None:
                await self.memory.maybe_save(input_msg, resp, messages)
                # Accumulate messages for save_on_release() at pool eviction time
                self._session_messages.extend(messages[-10:])  # keep recent 10 per run
                duration_ms = int((time.time() - session_start) * 1000)
                await self._report_metrics(total_usage, llm_calls, tool_calls, duration_ms)
                return resp.text

            raise HiveError(
                f"Agent {self.config.agent_id!r} produced no response after {self.MAX_TURNS} turns"
            )

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    async def _save_checkpoint(self, messages: list[dict]) -> None:
        """Persist the last 20 messages to agent_checkpoints for crash recovery.

        Best-effort: never raises; failures are logged as warnings.
        """
        if self.db._session_factory is None:
            return
        try:
            memory_snapshot = self.memory._read_file(self.memory.path)
            await self.db.upsert(
                "agent_checkpoints",
                pk_col="agent_id",
                agent_id=self.config.agent_id,
                conversation_jsonb=messages[-20:],
                memory_md_snapshot=memory_snapshot[:50_000],  # cap at 50 KB
            )
        except Exception as exc:
            logger.warning("agent.checkpoint_save_failed", agent_id=self.config.agent_id, error=str(exc))

    def _init_messages(self, input_msg: str, sender: str | None) -> list[dict]:
        user_content = f"[From: {sender}] {input_msg}" if sender else input_msg
        return [{"role": "user", "content": user_content}]

    def _is_overflow_error(self, error: Exception) -> bool:
        return bool(OVERFLOW_RE.search(str(error)))

    def _accumulate_usage(self, total: TokenUsage, delta: TokenUsage) -> None:
        total.input_tokens += delta.input_tokens
        total.output_tokens += delta.output_tokens
        total.cache_read_tokens += delta.cache_read_tokens
        total.cache_write_tokens += delta.cache_write_tokens

    def _report_activity(self) -> None:
        logger.info(
            "agent.activity",
            agent_id=self.config.agent_id,
            role=self.config.role,
        )

    async def _report_metrics(
        self,
        usage: TokenUsage,
        llm_calls: int,
        tool_calls: int,
        duration_ms: int,
    ) -> None:
        logger.info(
            "agent.run_complete",
            agent_id=self.config.agent_id,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            total_tokens=usage.total_tokens,
            llm_calls=llm_calls,
            tool_calls=tool_calls,
            duration_ms=duration_ms,
        )
        if self.db._session_factory is not None:
            try:
                await self.db.insert(
                    "agent_metrics",
                    agent_id=self.config.agent_id,
                    metric_type="session",
                    value={
                        "session_total_tokens": usage.total_tokens,
                        "session_input_tokens": usage.input_tokens,
                        "session_output_tokens": usage.output_tokens,
                        "session_llm_calls": llm_calls,
                        "session_tool_calls": tool_calls,
                        "session_duration_ms": duration_ms,
                    },
                )
            except Exception as exc:
                logger.warning(
                    "agent.metrics_write_failed",
                    agent_id=self.config.agent_id,
                    error=str(exc),
                )

    async def _record_llm_usage(self, usage: TokenUsage) -> None:
        """Persist one LLM call's token counts to llm_usage. Best-effort; never raises."""
        if self.db._session_factory is None:
            return
        try:
            await self.db.insert(
                "llm_usage",
                id=uuid.uuid4().hex,
                trace_id=get_trace_id(),
                agent_id=self.config.agent_id,
                model=self.config.llm.model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
            )
        except Exception as exc:
            logger.warning("agent.llm_usage_write_failed", agent_id=self.config.agent_id, error=str(exc))

    def touch(self) -> None:
        """Mark the agent as recently active (resets idle timer)."""
        self._last_active = time.time()

    @property
    def is_idle(self) -> bool:
        """True if the agent has not been active for longer than the idle timeout (15 min)."""
        return time.time() - self._last_active > 900
