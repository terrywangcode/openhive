"""HiveAgent — the single unified agent runtime.

Keeper, Scout, and Queen are all instances of this class.
All differences are injected via AgentConfig; the runtime itself is scenario-agnostic.

Design references:
- pi-mono agent-loop.ts: dual loop, overflow detection, before/after hooks
- pi-mono api-registry.ts: provider registry, unified response format
- HiClaw: full transparency, HEARTBEAT.md heartbeat pattern
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import os
import re
import time
import uuid
from datetime import UTC, datetime
from typing import cast

import structlog

from hive.agent.config import AgentConfig
from hive.agent.config import RateLimitConfig as AgentRateLimitConfig
from hive.agent.context import ContextManager
from hive.agent.hooks import (
    CompactionHookPayload,
    HookContext,
    HookManager,
    HookName,
    PromptHookPayload,
    ResponseHookPayload,
)
from hive.agent.llm import LLMClient
from hive.agent.memory import MemorySystem
from hive.agent.prompt_assembler import PromptAssembler, PromptAssemblyMetadata
from hive.agent.providers.base import TokenUsage, ToolCall
from hive.agent.run_state import (
    ModelResponseSummary,
    NormalizedMessageSnapshot,
    PendingApprovalRef,
    PendingToolCall,
    RunResumeRequest,
    RunResumeStatus,
    RunState,
    RunStateError,
    RunStateStore,
    build_completed_tool_call_record,
    build_pending_tool_call,
)
from hive.agent.runtime_policy import build_runtime_policy
from hive.agent.tool_output import microcompact_tool_results
from hive.agent.tools.orchestration import PlannedToolCall, ToolExecutionEnvelope, ToolExecutionPlan
from hive.agent.tools.registry import ToolRegistry
from hive.db.queries import get_agent_session_summary, upsert_agent_session_summary
from hive.db.scoped import ScopedDB
from hive.errors import HiveError
from hive.governance.approval_results import ToolApprovalStatus
from hive.pool.base import AgentResumeRunResult, DelegationContext
from hive.runtime.post_run_review import (
    DEFERRED_RUNTIME_CANDIDATE_TYPES,
    PostRunReviewCandidateStore,
    PostRunReviewEmitter,
    PostRunReviewInput,
)
from hive.tracing import (
    clear_run_id,
    drain_span_collector,
    flush_spans,
    get_run_id,
    get_trace_id,
    init_span_collector,
    set_run_id,
    span,
)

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
_SKILL_INVENTORY_PATTERNS = (
    re.compile(r"\blist (your |the )?(assigned |installed )?skills?\b", re.IGNORECASE),
    re.compile(r"\bwhat (skills?|capabilities) do you have\b", re.IGNORECASE),
    re.compile(r"\bwhich skills? do you have\b", re.IGNORECASE),
    re.compile(r"\bwhat are your skills\b", re.IGNORECASE),
    re.compile(r"\b(?:assigned|installed) skills?\b", re.IGNORECASE),
    re.compile(r"你.*(?:技能|能力)"),
    re.compile(r"(?:已安装|分配的).{0,4}(?:技能|能力)"),
    re.compile(r"列出.*(?:技能|能力)"),
)


def _debug_prompt_enabled() -> bool:
    """Return True when full LLM prompt logging is explicitly enabled."""
    value = os.getenv("DEBUG_PROMPT", "")
    return value.strip().lower() in {"1", "true", "yes", "on"}


class HiveAgent:
    """Unified agent runtime for Keeper, Scout, and Queen roles.

    Attributes:
        default_max_turns: fallback guard against infinite tool-call loops.
    """

    default_max_turns = 20
    _DUPLICATE_NOTIFY_PM_TOOL = "notify_pm"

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
        llm_relay=None,
        notification=None,
        evolution_plugin=None,
        session_factory=None,
        pool=None,
        rate_limit_backend=None,
        deployment_plugin=None,
    ):
        self.config = config
        self.scope = config.scope
        self.runtime_policy = build_runtime_policy(
            config.role,
            config.memory_config,
            profile_name=config.profile_name,
            delegation_config=config.delegation,
        )
        self.llm = LLMClient(
            config.llm,
            api_key=api_key,
            relay_client=llm_relay,
            rate_limit_backend=rate_limit_backend,
            rate_limit_config=self._build_llm_rate_limit_config(config.rate_limits),
            rate_limit_key_prefix=self.scope.project_id,
        )
        self.memory = MemorySystem(
            config.memory_config,
            llm_client=self.llm,
            runtime_policy=self.runtime_policy,
            scope=self.scope,
            session_factory=session_factory,
        )
        self.prompt_assembler = PromptAssembler(self.llm)
        self.context_mgr = ContextManager(self.llm, runtime_policy=self.runtime_policy)
        self.hooks = HookManager()
        self.tools: ToolRegistry | None = (
            ToolRegistry(
                config.tools,
                scope=self.scope,
                notification=notification,
                evolution_plugin=evolution_plugin,
                session_factory=session_factory,
                pool=pool,
                deployment_plugin=deployment_plugin,
                runtime_policy=self.runtime_policy,
                runtime_event_sink=self._record_skill_runtime_event,
                hook_manager=self.hooks,
                hook_context_provider=self._build_hook_context,
                skills=config.skills,
            )
            if config.tools
            else None
        )
        self.db = ScopedDB(self.scope, session_factory)
        self._last_active = time.time()
        self._session_messages: list[dict] = []  # accumulated across run() calls; used by save_on_release
        self._checkpoint_messages: list[dict] = []
        self._active_run_id: str = ""
        self._active_run_event_sequence: int = 0
        self._active_run_finished: bool = False
        self._active_run_state: RunState | None = None
        self._active_session_id: str | None = None
        self._active_delegation: DelegationContext | None = None
        self._resume_lock = asyncio.Lock()
        self._post_run_review = PostRunReviewEmitter(PostRunReviewCandidateStore(self.db))

    async def run(
        self,
        input_msg: str,
        sender: str | None = None,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> str:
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
        run_id = uuid.uuid4().hex
        self._active_run_id = run_id
        self._active_run_event_sequence = 0
        self._active_run_finished = False
        self._active_session_id = session_id
        self._active_delegation = delegation
        set_run_id(run_id)

        logger.info(
            "agent.run_started",
            agent_id=self.config.agent_id,
            input_preview=input_msg[:80],
            sender=sender,
            model=self.config.llm.model,
            profile_name=self.config.profile_name,
            llm_source=self.config.llm_source,
            tool_count=len(self.config.tools),
        )

        try:
            result = await self._run_inner(input_msg, sender)
        except Exception as exc:
            await self._finish_run_record(
                status="failed",
                usage=TokenUsage(),
                llm_calls=0,
                tool_calls=0,
                duration_ms=0,
                error_message=str(exc)[:500],
            )
            raise
        finally:
            await self._persist_session_summary()
            # Flush collected spans to DB (best-effort)
            collected = drain_span_collector()
            await flush_spans(collected, self.db._session_factory)
            clear_run_id()
            self._active_run_id = ""
            self._active_run_finished = False
            self._active_run_state = None
            self._active_session_id = None
            self._active_delegation = None

        return result

    async def resume_from_run_state(
        self,
        request: RunResumeRequest,
        *,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> AgentResumeRunResult:
        """Resume an approval-interrupted run from durable RunState."""
        async with self._resume_lock:
            return await self._resume_from_run_state_locked(
                request,
                session_id=session_id,
                delegation=delegation,
            )

    async def _resume_from_run_state_locked(
        self,
        request: RunResumeRequest,
        *,
        session_id: str | None = None,
        delegation: DelegationContext | None = None,
    ) -> AgentResumeRunResult:
        self._last_active = time.time()
        self._report_activity()
        init_span_collector()
        self._active_run_id = request.run_id
        self._active_run_event_sequence = 0
        self._active_run_finished = False
        self._active_session_id = session_id
        self._active_delegation = delegation
        set_run_id(request.run_id)
        continuation_started = False

        try:
            store = self._run_state_store()
            existing = await store.load(request.run_id)
            if existing is None:
                raise RunStateError(f"Run state {request.run_id!r} was not found for approval resume.")
            self._active_run_event_sequence = existing.event_sequence
            self._active_run_state = existing
            resume_result = await store.resume_with_approval_result(request)
            if resume_result.status is RunResumeStatus.ALREADY_RECORDED:
                return AgentResumeRunResult(status=resume_result.status, reply=resume_result.message)
            if resume_result.status not in {RunResumeStatus.RESUMED, RunResumeStatus.EXPIRED}:
                raise RunStateError(resume_result.message)
            if resume_result.state is None:
                raise RunStateError("Approval resume validation returned no run state.")
            self._active_run_state = resume_result.state
            messages = self._runtime_messages_from_snapshots(self._active_run_state.messages)
            if (
                resume_result.approval_result is not None
                and resume_result.approval_result.status is ToolApprovalStatus.APPROVED
            ):
                messages = self._restore_pending_tool_call_arguments(
                    messages=messages,
                    pending_tool_call=resume_result.pending_tool_call,
                )
                continuation_started = True
                messages = await self._append_approved_tool_result(
                    messages=messages,
                    pending_tool_call=resume_result.pending_tool_call,
                )
            else:
                continuation_started = True
            if self._active_run_state is not None and self._active_run_state.pending_approvals:
                return AgentResumeRunResult(
                    status=resume_result.status,
                    reply=self._pending_approval_resume_message(self._active_run_state),
                )
            await self._hydrate_session_summary()
            prompt_result = await self.prompt_assembler.assemble(
                role_prompt=self.config.system_prompt,
                memory_system=self.memory,
                input_msg=self._active_run_state.original_input_preview,
                sender=None,
                restored_messages=[],
                invocation_source="approval_resume",
            )
            async with span(
                "agent.run",
                project_id=self.scope.project_id,
                agent_id=self.config.agent_id,
                sender="",
                invocation_source="approval_resume",
            ):
                reply = await self._continue_loop(
                    system_prompt=prompt_result.system_prompt,
                    messages=messages,
                    prompt_metadata=prompt_result.metadata,
                    input_msg=self._active_run_state.original_input_preview,
                    start_turn=self._active_run_state.current_turn + 1,
                )
                return AgentResumeRunResult(status=resume_result.status, reply=reply)
        except Exception as exc:
            if continuation_started:
                await self._finish_run_record(
                    status="failed",
                    usage=TokenUsage(),
                    llm_calls=0,
                    tool_calls=0,
                    duration_ms=0,
                    error_message=str(exc)[:500],
                )
            raise
        finally:
            await self._persist_session_summary()
            collected = drain_span_collector()
            await flush_spans(collected, self.db._session_factory)
            clear_run_id()
            self._active_run_id = ""
            self._active_run_finished = False
            self._active_run_state = None
            self._active_session_id = None
            self._active_delegation = None

    async def _run_inner(self, input_msg: str, sender: str | None) -> str:
        """Core agent loop body, wrapped by run() for span collection."""
        invocation_source = self._infer_invocation_source(sender, delegation=self._active_delegation)
        await self._start_run_record(input_msg, sender, invocation_source)
        await self._hydrate_session_summary()
        async with span(
            "agent.run",
            project_id=self.scope.project_id,
            agent_id=self.config.agent_id,
            sender=sender or "",
            invocation_source=invocation_source,
        ):
            # Phase 1: Context Assembly
            await self._emit_hook(
                "before_prompt_assemble",
                PromptHookPayload(
                    context=self._build_hook_context(),
                    input_preview=input_msg[:200],
                    sender=sender,
                    role=self.config.role,
                ),
            )
            prompt_result = await self.prompt_assembler.assemble(
                role_prompt=self.config.system_prompt,
                memory_system=self.memory,
                input_msg=input_msg,
                sender=sender,
                restored_messages=self._checkpoint_messages,
                invocation_source=invocation_source,
            )
            system_prompt = prompt_result.system_prompt
            messages = prompt_result.messages
            await self._record_run_event(
                "prompt",
                "prompt_assembled",
                {
                    "system_layer_names": prompt_result.metadata.system_layer_names,
                    "memory_layer_names": prompt_result.metadata.memory_layer_names,
                    "token_counts": prompt_result.metadata.token_counts,
                    "runtime_context_chars": prompt_result.metadata.runtime_context_chars,
                    "restored_message_count": prompt_result.metadata.restored_message_count,
                    "auto_recall_fired": prompt_result.metadata.auto_recall_fired,
                    "auto_recall_sources": prompt_result.metadata.auto_recall_sources,
                    "auto_recall_query": prompt_result.metadata.auto_recall_query,
                },
            )
            await self._emit_hook(
                "after_prompt_assemble",
                PromptHookPayload(
                    context=self._build_hook_context(),
                    input_preview=input_msg[:200],
                    sender=sender,
                    role=self.config.role,
                    system_layer_names=tuple(prompt_result.metadata.system_layer_names),
                    message_count=len(messages),
                    auto_recall_fired=prompt_result.metadata.auto_recall_fired,
                ),
            )

            messages, preloaded_tool_calls = await self._maybe_preload_skill_inventory(
                input_msg=input_msg,
                messages=messages,
            )
            await self._record_run_state_snapshot(current_turn=0, messages=messages)

            return await self._continue_loop(
                system_prompt=system_prompt,
                messages=messages,
                prompt_metadata=prompt_result.metadata,
                input_msg=input_msg,
                start_turn=0,
                preloaded_tool_calls=preloaded_tool_calls,
            )

    async def _continue_loop(
        self,
        *,
        system_prompt: str,
        messages: list[dict],
        prompt_metadata: PromptAssemblyMetadata,
        input_msg: str,
        start_turn: int = 0,
        preloaded_tool_calls: int = 0,
    ) -> str:
        """Continue the shared LLM/tool loop for fresh or resumed runs."""
        # Phase 2: Agent Loop
        total_usage = TokenUsage()
        resp = None
        session_start = time.time()
        llm_calls = 0
        tool_calls = preloaded_tool_calls
        persisted_artifact_ids: list[str] = []

        max_turns = self.config.max_turns or self.default_max_turns
        for turn in range(start_turn, max_turns):
            fitted = self.context_mgr.fit_messages(system_prompt, messages)
            fit_trimmed = max(len(messages) - len(fitted), 0)
            logger.info(
                "agent.turn_started",
                agent_id=self.config.agent_id,
                turn=turn,
                message_count=len(fitted),
            )
            assembly_metadata = {
                "turn": turn,
                "system_layer_names": prompt_metadata.system_layer_names,
                "memory_layer_names": prompt_metadata.memory_layer_names,
                "token_counts": prompt_metadata.token_counts,
                "trimmed_message_count": fit_trimmed,
                "fitted_message_count": len(fitted),
            }

            try:
                final_messages = [{"role": "system", "content": system_prompt}] + fitted
                tool_schemas = self.tools.schemas() if self.tools else None
                if _debug_prompt_enabled():
                    logger.info(
                        "agent.full_prompt",
                        agent_id=self.config.agent_id,
                        turn=turn,
                        model=self.config.llm.model,
                        trimmed_message_count=fit_trimmed,
                        messages=final_messages,
                        tools=tool_schemas or [],
                    )
                async with span(
                    "llm.chat",
                    project_id=self.scope.project_id,
                    agent_id=self.config.agent_id,
                    prompt_layers=",".join(prompt_metadata.system_layer_names),
                    trimmed_message_count=fit_trimmed,
                ):
                    resp = await self.llm.chat(
                        final_messages,
                        tools=tool_schemas,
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
                    await self._record_run_state_snapshot(current_turn=turn, messages=messages)
                    continue
                raise

            llm_calls += 1
            self._accumulate_usage(total_usage, resp.usage)
            await self._record_llm_usage(resp.usage)
            await self._record_run_event(
                "llm",
                "llm_call_completed",
                {
                    **assembly_metadata,
                    "stop_reason": resp.stop_reason,
                    "has_tool_calls": bool(resp.tool_calls),
                    "tool_call_count": len(resp.tool_calls or []),
                    "usage": {
                        "input_tokens": resp.usage.input_tokens,
                        "output_tokens": resp.usage.output_tokens,
                    },
                },
            )
            logger.info(
                "agent.llm_call_ok",
                agent_id=self.config.agent_id,
                turn=turn,
                has_tool_calls=bool(resp.tool_calls),
                tool_call_names=[tc.name for tc in resp.tool_calls] if resp.tool_calls else [],
                reply_preview=resp.text[:80] if resp.text else "",
                stop_reason=resp.stop_reason,
            )

            if self._should_short_circuit_duplicate_notify_pm(messages, resp):
                if not resp.text:
                    resp.text = self._previous_assistant_content(messages)
                logger.warning(
                    "agent.duplicate_notify_pm_suppressed",
                    agent_id=self.config.agent_id,
                    turn=turn,
                )
                await self._record_run_event(
                    "tool",
                    "duplicate_notify_pm_suppressed",
                    {"turn": turn, "reply_preview": resp.text[:120]},
                )
                messages.append({"role": "assistant", "content": resp.text})
                await self._record_run_state_snapshot(
                    current_turn=turn,
                    messages=messages,
                    response=resp,
                )
                scratch_updated = await self.memory.refresh_session_scratch(messages)
                await self._record_run_event(
                    "memory",
                    "session_scratch_refresh",
                    {"updated": scratch_updated, "message_count": len(messages)},
                )
                break

            if not resp.tool_calls:
                messages.append({"role": "assistant", "content": resp.text})
                await self._record_run_state_snapshot(
                    current_turn=turn,
                    messages=messages,
                    response=resp,
                )
                scratch_updated = await self.memory.refresh_session_scratch(messages)
                await self._record_run_event(
                    "memory",
                    "session_scratch_refresh",
                    {"updated": scratch_updated, "message_count": len(messages)},
                )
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
            tool_plan: ToolExecutionPlan | None = None
            plan_execution = getattr(self.tools, "plan_execution", None)
            if callable(plan_execution) and not inspect.iscoroutinefunction(plan_execution):
                async with span("tool.plan", project_id=self.scope.project_id, agent_id=self.config.agent_id):
                    tool_plan = cast(
                        ToolExecutionPlan,
                        plan_execution(
                            resp.tool_calls,
                            run_id=self._active_run_id,
                            turn=turn,
                            completed_tool_call_ids=self._active_completed_tool_call_ids(),
                            approval_required_tool_names=self.runtime_policy.tools.approval_required_tool_names,
                        ),
                    )
                await self._record_run_event(
                    "tool",
                    "tool_plan_created",
                    tool_plan.to_summary(),
                )
            approval_required_calls = self._approval_required_plan_calls(tool_plan)
            if approval_required_calls:
                preinterrupt_rejections = await self._preinterrupt_approval_rejections_for_unreplayable_args(
                    turn=turn,
                    tool_calls=resp.tool_calls,
                    approval_required_calls=approval_required_calls,
                )
                if preinterrupt_rejections:
                    messages.extend(envelope.to_message() for envelope in preinterrupt_rejections)
                    await self._record_run_state_snapshot(
                        current_turn=turn,
                        messages=messages,
                        response=resp,
                    )
                    continue
                return await self._interrupt_for_tool_approval(
                    turn=turn,
                    messages=messages,
                    response=resp,
                    tool_calls=resp.tool_calls,
                    approval_required_calls=approval_required_calls,
                )
            raw_tool_envelopes = await self.tools.execute_envelopes(
                resp.tool_calls,
                plan=tool_plan,
                run_id=self._active_run_id,
                turn=turn,
                completed_tool_call_ids=self._active_completed_tool_call_ids(),
            )
            await self._record_completed_tool_calls(
                turn=turn,
                tool_calls=resp.tool_calls,
                tool_envelopes=raw_tool_envelopes,
            )
            duplicate_skip_ids = [
                envelope.tool_use_id
                for envelope in raw_tool_envelopes
                if envelope.metadata.get("resume_status") == "skipped_duplicate"
            ]
            if duplicate_skip_ids:
                await self._record_run_event(
                    "tool",
                    "tool_call_skipped_duplicate",
                    {
                        "turn": turn,
                        "tool_use_ids": duplicate_skip_ids,
                        "skipped_count": len(duplicate_skip_ids),
                    },
                )
            approval_required_ids = [
                envelope.tool_use_id
                for envelope in raw_tool_envelopes
                if envelope.metadata.get("resume_status") == "requires_approval"
            ]
            if approval_required_ids:
                await self._record_run_event(
                    "approval",
                    "tool_call_requires_approval",
                    {
                        "turn": turn,
                        "tool_use_ids": approval_required_ids,
                        "approval_count": len(approval_required_ids),
                    },
                )
            tool_result_chars = sum(envelope.raw_size_chars or len(envelope.content) for envelope in raw_tool_envelopes)
            tool_envelopes = microcompact_tool_results(raw_tool_envelopes, policy=self.runtime_policy)
            artifact_ids = await self._persist_tool_artifacts(
                original_envelopes=raw_tool_envelopes,
                compacted_envelopes=tool_envelopes,
                turn=turn,
            )
            persisted_artifact_ids.extend(artifact_ids)
            compacted_chars = sum(len(envelope.content) for envelope in tool_envelopes)
            tool_results = [envelope.to_message() for envelope in tool_envelopes]
            await self._record_run_event(
                "tool",
                "tool_batch_completed",
                {
                    "turn": turn,
                    "tool_count": len(tool_envelopes),
                    "artifact_classes": [envelope.artifact_class.value for envelope in tool_envelopes],
                    "microcompacted_count": sum(1 for envelope in tool_envelopes if envelope.compacted),
                    "persisted_artifact_count": len(artifact_ids),
                    "artifact_ids": artifact_ids,
                    "truncated_tool_use_ids": [
                        envelope.tool_use_id
                        for envelope in tool_envelopes
                        if bool(envelope.metadata.get("artifact_persisted"))
                    ],
                    "raw_chars": tool_result_chars,
                    "normalized_chars": compacted_chars,
                },
            )
            logger.info(
                "agent.tool_exec_done",
                agent_id=self.config.agent_id,
                turn=turn,
                result_count=len(tool_results),
                results_preview=[str(r.get("content") or "")[:60] for r in tool_results],
            )
            messages.extend(tool_results)
            await self._record_run_state_snapshot(
                current_turn=turn,
                messages=messages,
                response=resp,
            )
            scratch_updated = await self.memory.refresh_session_scratch(messages)
            await self._record_run_event(
                "memory",
                "session_scratch_refresh",
                {"updated": scratch_updated, "message_count": len(messages)},
            )

            # Mid-loop context compaction (passes memory_system so pre-compaction flush fires)
            pre_compaction_count = len(messages)
            pre_compaction_usage = round(self.context_mgr.estimate_usage_ratio(system_prompt, messages), 3)
            await self._emit_hook(
                "before_context_compaction",
                CompactionHookPayload(
                    context=self._build_hook_context(),
                    before_count=pre_compaction_count,
                    after_count=pre_compaction_count,
                    usage_ratio=pre_compaction_usage,
                    split_strategy="pending",
                    chunk_count=0,
                    fallback_used=False,
                    fallback_chunk_count=0,
                    old_message_count=0,
                    recent_message_count=pre_compaction_count,
                    old_dialogue_count=0,
                    old_tool_result_count=0,
                ),
            )
            messages = await self.context_mgr.compact_if_needed(system_prompt, messages, memory_system=self.memory)
            compaction = self.context_mgr.last_compaction_metadata
            compaction_metadata = compaction.to_payload()
            await self._emit_hook(
                "after_context_compaction",
                CompactionHookPayload(
                    context=self._build_hook_context(),
                    before_count=pre_compaction_count,
                    after_count=len(messages),
                    usage_ratio=compaction.usage_ratio,
                    split_strategy=compaction.split_strategy,
                    chunk_count=compaction.chunk_count,
                    fallback_used=compaction.fallback_used,
                    fallback_chunk_count=compaction.fallback_chunk_count,
                    old_message_count=compaction.old_message_count,
                    recent_message_count=compaction.recent_message_count,
                    old_dialogue_count=compaction.old_dialogue_count,
                    old_tool_result_count=compaction.old_tool_result_count,
                ),
            )
            await self._record_run_event(
                "context",
                "context_compaction",
                {
                    "before_count": pre_compaction_count,
                    "after_count": len(messages),
                    "compacted": len(messages) < pre_compaction_count,
                    **compaction_metadata,
                },
            )

            # Checkpoint: persist last 20 messages for crash recovery (best-effort)
            await self._save_checkpoint(messages)

        else:
            logger.warning(
                "agent.max_turns_reached",
                agent_id=self.config.agent_id,
                max_turns=max_turns,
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
            await self._finish_run_record(
                status="failed",
                usage=total_usage,
                llm_calls=llm_calls,
                tool_calls=tool_calls,
                duration_ms=int((time.time() - session_start) * 1000),
                error_message="max_turns_reached",
            )
            raise HiveError(
                f"Agent {self.config.agent_id!r} produced no response after "
                f"{max_turns} turns — possible infinite tool-call loop"
            )

        # Phase 3: Post-Processing
        if resp is not None:
            await self._save_checkpoint(messages)
            await self.memory.maybe_save(input_msg, resp, messages)
            # Accumulate messages for save_on_release() at pool eviction time
            self._session_messages.extend(
                [
                    {
                        **message,
                        "_run_id": self._active_run_id,
                        "_trace_id": get_trace_id(),
                        "_session_id": self._active_session_id,
                    }
                    for message in messages[-10:]
                ]
            )  # keep recent 10 per run with provenance metadata
            duration_ms = int((time.time() - session_start) * 1000)
            await self._report_metrics(total_usage, llm_calls, tool_calls, duration_ms)
            await self._finish_run_record(
                status="completed",
                usage=total_usage,
                llm_calls=llm_calls,
                tool_calls=tool_calls,
                duration_ms=duration_ms,
            )
            await self._emit_hook(
                "before_response_emit",
                ResponseHookPayload(
                    context=self._build_hook_context(),
                    turn=turn,
                    text_preview=(resp.text or "")[:200],
                    has_tool_calls=bool(resp.tool_calls),
                    stop_reason=resp.stop_reason,
                ),
            )
            await self._run_post_run_review(
                input_msg=input_msg,
                response_text=resp.text or "",
                message_count=len(messages),
                tool_artifact_ids=tuple(persisted_artifact_ids),
            )
            return resp.text

        await self._finish_run_record(
            status="failed",
            usage=total_usage,
            llm_calls=llm_calls,
            tool_calls=tool_calls,
            duration_ms=int((time.time() - session_start) * 1000),
            error_message="no_response",
        )
        raise HiveError(f"Agent {self.config.agent_id!r} produced no response after {max_turns} turns")

    def _build_hook_context(self) -> HookContext:
        return HookContext(
            project_id=self.scope.project_id,
            agent_id=self.config.agent_id,
            trace_id=get_trace_id(),
            run_id=get_run_id(),
        )

    def _run_state_store(self) -> RunStateStore:
        return RunStateStore(self.db, event_sequence_factory=self._next_run_event_sequence)

    def _next_run_event_sequence(self) -> int:
        self._active_run_event_sequence += 1
        return self._active_run_event_sequence

    def _active_completed_tool_call_ids(self) -> frozenset[str]:
        if self._active_run_state is None:
            return frozenset()
        return frozenset(self._active_run_state.completed_tool_call_ids)

    @staticmethod
    def _approval_required_plan_calls(tool_plan: object | None) -> tuple[PlannedToolCall, ...]:
        if tool_plan is None:
            return ()
        approval_calls = getattr(tool_plan, "approval_required_calls", ())
        if isinstance(approval_calls, tuple):
            return cast(tuple[PlannedToolCall, ...], approval_calls)
        if isinstance(approval_calls, list):
            return tuple(cast(list[PlannedToolCall], approval_calls))
        return ()

    @staticmethod
    def _approval_request_id(*, run_id: str, turn: int, tool_use_id: str) -> str:
        source = f"{run_id}:{turn}:{tool_use_id}:approval"
        return f"approval_{hashlib.sha256(source.encode('utf-8')).hexdigest()[:24]}"

    async def _preinterrupt_approval_rejections_for_unreplayable_args(
        self,
        *,
        turn: int,
        tool_calls: list[ToolCall],
        approval_required_calls: tuple[PlannedToolCall, ...],
    ) -> list[ToolExecutionEnvelope]:
        """Reject approval-required calls before interruption when args are not replay-safe."""
        call_by_id = {call.id: call for call in tool_calls}
        approval_ids = [planned.tool_use_id for planned in approval_required_calls]
        planned_calls = [call_by_id[tool_use_id] for tool_use_id in approval_ids if tool_use_id in call_by_id]
        if not planned_calls:
            return []

        pending_calls = [
            build_pending_tool_call(
                run_id=self._active_run_id,
                turn=turn,
                tool_use_id=call.id,
                tool_name=call.name,
                arguments=call.arguments,
                approval_request_id=self._approval_request_id(
                    run_id=self._active_run_id,
                    turn=turn,
                    tool_use_id=call.id,
                ),
            )
            for call in planned_calls
        ]
        unsafe_ids = [call.tool_use_id for call in pending_calls if call.arguments_truncated]
        if not unsafe_ids:
            return []

        await self._record_run_event(
            "approval",
            "tool_call_approval_rejected_preinterrupt",
            {
                "turn": turn,
                "tool_use_ids": [call.tool_use_id for call in pending_calls],
                "unsafe_tool_use_ids": unsafe_ids,
                "reason": "arguments_not_replay_safe",
            },
        )
        message = (
            "Tool call rejected before operator approval: its arguments could not be "
            "stored for safe replay without truncation or sanitization. Replan with "
            "bounded, non-sensitive arguments."
        )
        return [
            ToolExecutionEnvelope(
                tool_use_id=call.tool_use_id,
                tool_name=call.tool_name,
                content=message,
                is_error=True,
                raw_size_chars=len(message),
                metadata={
                    "resume_status": "rejected_preinterrupt",
                    "approval_required": True,
                    "arguments_not_replay_safe": True,
                },
            )
            for call in pending_calls
        ]

    @staticmethod
    def _runtime_messages_from_snapshots(snapshots: tuple[NormalizedMessageSnapshot, ...]) -> list[dict]:
        messages: list[dict] = []
        for snapshot in snapshots:
            message: dict[str, object] = {
                "role": snapshot.role,
                "content": snapshot.content,
            }
            if snapshot.tool_use_id is not None:
                message["tool_use_id"] = snapshot.tool_use_id
            if snapshot.tool_calls:
                message["tool_calls"] = [
                    {
                        "id": tool_call.tool_use_id,
                        "type": "function",
                        "function": {
                            "name": tool_call.tool_name,
                            "arguments": tool_call.arguments_preview or "{}",
                        },
                    }
                    for tool_call in snapshot.tool_calls
                ]
            if snapshot.is_error:
                message["is_error"] = True
            messages.append(message)
        return messages

    @staticmethod
    def _restore_pending_tool_call_arguments(
        *,
        messages: list[dict],
        pending_tool_call: PendingToolCall | None,
    ) -> list[dict]:
        """Restore approved pending-call args into replay context before provider calls."""
        if pending_tool_call is None:
            raise RunStateError("Approved resume has no pending tool call to restore.")
        if pending_tool_call.arguments_truncated:
            raise RunStateError("Approved resume cannot replay transformed pending tool-call arguments.")
        restored: list[dict] = []
        for message in messages:
            updated = dict(message)
            raw_tool_calls = updated.get("tool_calls")
            if isinstance(raw_tool_calls, list):
                tool_calls: list[object] = []
                for raw_call in raw_tool_calls:
                    if not isinstance(raw_call, dict):
                        tool_calls.append(raw_call)
                        continue
                    call = cast(dict[str, object], dict(raw_call))
                    call_id = str(call.get("id") or call.get("tool_use_id") or "")
                    if call_id == pending_tool_call.tool_use_id:
                        raw_function = call.get("function")
                        function = cast(dict[str, object], dict(raw_function)) if isinstance(raw_function, dict) else {}
                        function["name"] = pending_tool_call.tool_name
                        function["arguments"] = json.dumps(
                            pending_tool_call.arguments,
                            ensure_ascii=False,
                            sort_keys=True,
                            separators=(",", ":"),
                        )
                        call["function"] = function
                    tool_calls.append(call)
                updated["tool_calls"] = tool_calls
            restored.append(updated)
        return restored

    @staticmethod
    def _pending_approval_resume_message(state: RunState) -> str:
        tool_names = ", ".join(call.tool_name for call in state.pending_tool_calls) or "pending tools"
        approval_ids = ", ".join(approval.approval_request_id for approval in state.pending_approvals)
        return (
            "Approval decision recorded. This run is still awaiting operator approval for "
            f"{len(state.pending_approvals)} remaining tool call(s): {tool_names}. "
            f"Approval request id(s): {approval_ids}."
        )

    async def _append_approved_tool_result(
        self,
        *,
        messages: list[dict],
        pending_tool_call: PendingToolCall | None,
    ) -> list[dict]:
        if pending_tool_call is None:
            raise RunStateError("Approved resume has no pending tool call to execute.")
        if pending_tool_call.arguments_truncated:
            raise RunStateError("Approved resume cannot execute transformed pending tool-call arguments.")
        if self.tools is None:
            raise RunStateError("Approved resume requires a tool registry.")
        tool_call = ToolCall(
            id=pending_tool_call.tool_use_id,
            name=pending_tool_call.tool_name,
            arguments=dict(pending_tool_call.arguments),
        )
        raw_envelopes = await self.tools.execute_envelopes(
            [tool_call],
            run_id=self._active_run_id,
            turn=self._active_run_state.current_turn if self._active_run_state is not None else 0,
            completed_tool_call_ids=self._active_completed_tool_call_ids(),
        )
        await self._record_completed_tool_calls(
            turn=self._active_run_state.current_turn if self._active_run_state is not None else 0,
            tool_calls=[tool_call],
            tool_envelopes=raw_envelopes,
        )
        tool_envelopes = microcompact_tool_results(raw_envelopes, policy=self.runtime_policy)
        tool_results = [envelope.to_message() for envelope in tool_envelopes]
        resumed_messages = [*messages, *tool_results]
        await self._record_run_state_snapshot(
            current_turn=self._active_run_state.current_turn if self._active_run_state is not None else 0,
            messages=resumed_messages,
        )
        return resumed_messages

    async def _interrupt_for_tool_approval(
        self,
        *,
        turn: int,
        messages: list[dict],
        response: object,
        tool_calls: list[ToolCall],
        approval_required_calls: tuple[PlannedToolCall, ...],
    ) -> str:
        """Persist a HITL approval interruption without executing held tools."""
        if self._active_run_state is None:
            raise HiveError("approval-required tool call cannot interrupt without active RunState")

        call_by_id = {call.id: call for call in tool_calls}
        pending_tool_calls = []
        pending_approvals = []
        approval_request_ids: list[str] = []

        for planned in approval_required_calls:
            tool_use_id = planned.tool_use_id
            call = call_by_id.get(tool_use_id)
            if call is None:
                continue
            approval_request_id = self._approval_request_id(
                run_id=self._active_run_id,
                turn=turn,
                tool_use_id=tool_use_id,
            )
            pending_tool_calls.append(
                build_pending_tool_call(
                    run_id=self._active_run_id,
                    turn=turn,
                    tool_use_id=call.id,
                    tool_name=call.name,
                    arguments=call.arguments,
                    approval_request_id=approval_request_id,
                )
            )
            approval_request = planned.approval_request
            approval_surface = str(planned.approval_policy or "operator_required")
            decision = planned.decision
            approval_reason = str(
                getattr(approval_request, "reason", "")
                or getattr(decision, "reason", "")
                or "operator approval required"
            )
            pending_approvals.append(
                PendingApprovalRef(
                    approval_request_id=approval_request_id,
                    tool_use_id=call.id,
                    approval_surface=approval_surface,
                    reason=approval_reason,
                )
            )
            approval_request_ids.append(approval_request_id)

        if not pending_tool_calls:
            raise HiveError("approval-required tool plan did not match any model tool call")

        await self._record_run_event(
            "approval",
            "tool_call_requires_approval",
            {
                "turn": turn,
                "tool_use_ids": [call.tool_use_id for call in pending_tool_calls],
                "approval_request_ids": approval_request_ids,
                "approval_count": len(pending_tool_calls),
            },
        )
        store = self._run_state_store()
        self._active_run_state = await store.record_runtime_snapshot(
            self._active_run_state,
            current_turn=turn,
            messages=[dict(message) for message in messages],
            last_model_response=self._model_response_summary(response),
        )
        self._active_run_state = await store.interrupt(
            self._active_run_state,
            pending_tool_calls=tuple(pending_tool_calls),
            pending_approvals=tuple(pending_approvals),
            messages=self._active_run_state.messages,
            awaiting_approval=True,
        )
        tool_names = ", ".join(call.tool_name for call in pending_tool_calls)
        return (
            "This run is awaiting operator approval before executing "
            f"{len(pending_tool_calls)} tool call(s): {tool_names}. "
            f"Approval request id(s): {', '.join(approval_request_ids)}."
        )

    async def _record_run_state_snapshot(
        self,
        *,
        current_turn: int,
        messages: list[dict],
        response: object | None = None,
    ) -> None:
        if self._active_run_state is None:
            return
        summary = self._model_response_summary(response)
        self._active_run_state = await self._run_state_store().record_runtime_snapshot(
            self._active_run_state,
            current_turn=current_turn,
            messages=[dict(message) for message in messages],
            last_model_response=summary,
        )

    async def _record_completed_tool_calls(
        self,
        *,
        turn: int,
        tool_calls: list[ToolCall],
        tool_envelopes: list[ToolExecutionEnvelope],
    ) -> None:
        if self._active_run_state is None:
            return
        calls_by_id = {call.id: call for call in tool_calls}
        state = self._active_run_state
        store = self._run_state_store()
        for envelope in tool_envelopes:
            if envelope.is_error or envelope.metadata.get("resume_status"):
                continue
            call = calls_by_id.get(envelope.tool_use_id)
            if call is None:
                continue
            pending = build_pending_tool_call(
                run_id=self._active_run_id,
                turn=turn,
                tool_use_id=call.id,
                tool_name=call.name,
                arguments=call.arguments,
            )
            state = await store.add_completed_tool_call(
                state,
                build_completed_tool_call_record(
                    pending_call=pending,
                    result_content=envelope.content,
                    is_error=envelope.is_error,
                ),
            )
        self._active_run_state = state

    @staticmethod
    def _model_response_summary(response: object | None) -> ModelResponseSummary | None:
        if response is None:
            return None
        text = getattr(response, "text", "") or ""
        stop_reason = getattr(response, "stop_reason", "") or ""
        tool_calls = getattr(response, "tool_calls", None) or []
        return ModelResponseSummary(
            text_preview=str(text),
            stop_reason=str(stop_reason),
            tool_call_count=len(tool_calls),
        )

    async def _emit_hook(self, hook_name: HookName, payload: object) -> None:
        dispatch = await self.hooks.emit(hook_name, payload)
        if dispatch.callback_count == 0 and dispatch.failure_count == 0:
            return
        await self._record_run_event(
            "hook",
            "hook_dispatch",
            {
                **dispatch.to_payload(),
                "phase": hook_name,
            },
        )

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    async def _maybe_preload_skill_inventory(
        self,
        *,
        input_msg: str,
        messages: list[dict],
    ) -> tuple[list[dict], int]:
        """Preload assigned-skill inventory for direct inventory questions."""
        if not self._should_preload_skill_inventory(input_msg):
            return messages, 0
        if self.tools is None:
            return messages, 0

        tool_call = ToolCall(
            id=f"preload_assigned_skills_{uuid.uuid4().hex[:8]}",
            name="list_assigned_skills",
            arguments={},
        )
        try:
            raw_envelopes = await self.tools.execute_envelopes([tool_call])
            envelopes = microcompact_tool_results(raw_envelopes, policy=self.runtime_policy)
        except Exception as exc:
            logger.warning(
                "agent.skill_inventory_preload_failed",
                agent_id=self.config.agent_id,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            await self._record_run_event(
                "tool",
                "preloaded_skill_inventory_failed",
                {
                    "tool_name": tool_call.name,
                    "tool_use_id": tool_call.id,
                    "error_type": type(exc).__name__,
                },
            )
            return messages, 0
        if not envelopes:
            return messages, 0

        synthetic_messages = list(messages)
        synthetic_messages.append(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": tool_call.id,
                        "type": "function",
                        "function": {
                            "name": tool_call.name,
                            "arguments": json.dumps(tool_call.arguments),
                        },
                    }
                ],
            }
        )
        synthetic_messages.extend(envelope.to_message() for envelope in envelopes)
        await self._record_run_event(
            "tool",
            "preloaded_skill_inventory",
            {
                "tool_name": tool_call.name,
                "tool_use_id": tool_call.id,
                "result_count": len(envelopes),
                "normalized_chars": sum(len(envelope.content) for envelope in envelopes),
            },
        )
        return synthetic_messages, 1

    def _should_preload_skill_inventory(self, input_msg: str) -> bool:
        if self.config.role not in {"keeper", "scout"}:
            return False
        if not input_msg.strip():
            return False
        if self.tools is None:
            return False

        tool_schemas = self.tools.schemas()
        if not any(schema.get("name") == "list_assigned_skills" for schema in tool_schemas):
            return False

        lowered = input_msg.strip().lower()
        if "install skill" in lowered or "install a skill" in lowered or "install skills" in lowered:
            return False
        return any(pattern.search(input_msg) for pattern in _SKILL_INVENTORY_PATTERNS)

    async def _save_checkpoint(self, messages: list[dict]) -> None:
        """Persist the last 20 messages to agent_checkpoints for crash recovery.

        Best-effort: never raises; failures are logged as warnings.
        """
        latest_messages = [dict(message) for message in messages[-20:]]
        self._checkpoint_messages = latest_messages
        if self.db._session_factory is None:
            return
        try:
            memory_snapshot = self.memory._read_file(self.memory.path)
            await self.db.upsert(
                "agent_checkpoints",
                pk_col="agent_id",
                agent_id=self.config.agent_id,
                conversation_jsonb=latest_messages,
                memory_md_snapshot=memory_snapshot[:50_000],  # cap at 50 KB
                session_scratch_summary=self.memory.load_session_scratch()[:10_000],
            )
            await self._record_run_event(
                "checkpoint",
                "checkpoint_saved",
                {"message_count": min(len(messages), 20)},
            )
        except Exception as exc:
            logger.warning("agent.checkpoint_save_failed", agent_id=self.config.agent_id, error=str(exc))

    def _is_overflow_error(self, error: Exception) -> bool:
        return bool(OVERFLOW_RE.search(str(error)))

    def _should_short_circuit_duplicate_notify_pm(self, messages: list[dict], resp) -> bool:
        """Return True when Keeper repeats the same notify_pm call on consecutive turns."""
        tool_calls = resp.tool_calls or []
        if len(tool_calls) != 1:
            return False

        current_call = tool_calls[0]
        if current_call.name != self._DUPLICATE_NOTIFY_PM_TOOL:
            return False

        if len(messages) < 2:
            return False

        previous_tool = messages[-1]
        previous_assistant = messages[-2]
        if previous_tool.get("role") != "tool":
            return False
        if previous_assistant.get("role") != "assistant":
            return False

        previous_calls = previous_assistant.get("tool_calls") or []
        if len(previous_calls) != 1:
            return False

        previous_call = previous_calls[0]
        previous_function = previous_call.get("function", {})
        if previous_function.get("name") != self._DUPLICATE_NOTIFY_PM_TOOL:
            return False

        previous_arguments = previous_function.get("arguments", "{}")
        if isinstance(previous_arguments, str):
            try:
                previous_arguments = json.loads(previous_arguments)
            except json.JSONDecodeError:
                previous_arguments = None

        if previous_arguments != current_call.arguments:
            return False

        return True

    @staticmethod
    def _previous_assistant_content(messages: list[dict]) -> str:
        if len(messages) < 2:
            return ""
        previous_assistant = messages[-2]
        content = previous_assistant.get("content", "")
        return str(content) if content else ""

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
            await self.db.record_llm_usage(
                id=uuid.uuid4().hex,
                run_id=get_run_id() or self._active_run_id,
                trace_id=get_trace_id(),
                agent_id=self.config.agent_id,
                model=self.config.llm.model,
                provider_id=self.config.llm.provider,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_read_tokens=usage.cache_read_tokens,
                cache_write_tokens=usage.cache_write_tokens,
            )
        except Exception as exc:
            logger.warning("agent.llm_usage_write_failed", agent_id=self.config.agent_id, error=str(exc))

    async def _record_skill_runtime_event(self, event_type: str, payload: dict[str, object]) -> None:
        """Attach structured skill lifecycle events to the active run spine."""
        await self._record_run_event("skill", event_type, dict(payload))

    async def _run_post_run_review(
        self,
        *,
        input_msg: str,
        response_text: str,
        message_count: int,
        tool_artifact_ids: tuple[str, ...],
    ) -> None:
        if self.db._session_factory is None or not self._active_run_id:
            return

        try:
            execution = await self._post_run_review.emit_for_completed_run(
                PostRunReviewInput(
                    project_id=self.scope.project_id,
                    agent_id=self.config.agent_id,
                    run_id=self._active_run_id,
                    trace_id=get_trace_id() or self._active_run_id[:32],
                    input_text=input_msg[:500],
                    response_text=response_text[:500],
                    source_message_count=message_count,
                    source_tool_result_count=len(tool_artifact_ids),
                    tool_artifact_ids=tool_artifact_ids,
                )
            )
        except Exception as exc:
            logger.warning(
                "agent.post_run_review_failed",
                agent_id=self.config.agent_id,
                run_id=self._active_run_id,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            await self._record_run_event(
                "review",
                "post_run_review_failed",
                {
                    "reason": "exception",
                    "error_type": type(exc).__name__,
                },
            )
            return

        event_type = "post_run_review_completed" if execution.outcome == "emitted" else "post_run_review_skipped"
        await self._record_run_event(
            "review",
            event_type,
            {
                "reason": execution.reason,
                "emitted_count": execution.emitted_count,
                "candidate_ids": list(execution.candidate_ids),
                "candidate_types": list(execution.candidate_types),
                "deferred_candidate_types": list(DEFERRED_RUNTIME_CANDIDATE_TYPES),
            },
        )

    async def _persist_tool_artifacts(
        self,
        *,
        original_envelopes: list[ToolExecutionEnvelope],
        compacted_envelopes: list[ToolExecutionEnvelope],
        turn: int,
    ) -> list[str]:
        """Persist oversized tool outputs and attach stable references to inline summaries."""
        if self.db._session_factory is None or not self._active_run_id:
            return []

        persisted_ids: list[str] = []
        for original, compacted in zip(original_envelopes, compacted_envelopes, strict=False):
            if not compacted.compacted:
                continue

            artifact_id = uuid.uuid4().hex
            execution_context = str(original.metadata.get("execution_context", "tool"))
            execution_name = str(original.metadata.get("execution_name", original.tool_name))
            reference_line = (
                f"[Full output persisted as artifact {artifact_id} for {execution_context}:{execution_name}.]"
            )
            summary_text = f"{compacted.content}\n{reference_line}"
            raw_size_chars = original.raw_size_chars or len(original.content)

            try:
                await self.db.insert(
                    "tool_artifacts",
                    id=artifact_id,
                    run_id=self._active_run_id,
                    trace_id=get_trace_id() or "",
                    agent_id=self.config.agent_id,
                    tool_use_id=original.tool_use_id,
                    tool_name=original.tool_name,
                    execution_context=execution_context,
                    execution_name=execution_name,
                    artifact_class=original.artifact_class.value,
                    summary_text=summary_text,
                    full_content=original.content,
                    raw_size_chars=raw_size_chars,
                    content_sha256=hashlib.sha256(original.content.encode("utf-8")).hexdigest(),
                    extra={
                        "tool_metadata": dict(original.metadata),
                        "summary_chars": len(summary_text),
                    },
                )
            except Exception as exc:
                logger.warning(
                    "agent.tool_artifact_write_failed",
                    agent_id=self.config.agent_id,
                    tool_use_id=original.tool_use_id,
                    tool_name=original.tool_name,
                    error=str(exc),
                )
                continue

            compacted.content = summary_text
            compacted.metadata["artifact_id"] = artifact_id
            compacted.metadata["artifact_persisted"] = True
            persisted_ids.append(artifact_id)
            await self._record_run_event(
                "tool",
                "tool_artifact_persisted",
                {
                    "turn": turn,
                    "artifact_id": artifact_id,
                    "tool_use_id": original.tool_use_id,
                    "tool_name": original.tool_name,
                    "execution_context": execution_context,
                    "execution_name": execution_name,
                    "artifact_class": original.artifact_class.value,
                    "raw_size_chars": raw_size_chars,
                    "summary_chars": len(summary_text),
                },
            )

        return persisted_ids

    def touch(self) -> None:
        """Mark the agent as recently active (resets idle timer)."""
        self._last_active = time.time()

    @property
    def is_idle(self) -> bool:
        """True if the agent has not been active for longer than the idle timeout (15 min)."""
        return time.time() - self._last_active > 900

    def _infer_invocation_source(
        self,
        sender: str | None,
        *,
        delegation: DelegationContext | None = None,
    ) -> str:
        if delegation is not None:
            return "delegated"
        return "scheduler" if sender == "Scheduler" else "human"

    async def _start_run_record(
        self,
        input_msg: str,
        sender: str | None,
        invocation_source: str,
    ) -> None:
        if self.db._session_factory is None:
            return
        await self.db.insert(
            "agent_runs",
            id=self._active_run_id,
            trace_id=get_trace_id(),
            agent_id=self.config.agent_id,
            role=self.config.role,
            invocation_source=invocation_source,
            sender_name=sender,
            input_preview=input_msg[:500],
            status="running",
        )
        payload: dict[str, object] = {
            "sender": sender,
            "invocation_source": invocation_source,
        }
        if self._active_delegation is not None:
            payload["delegation"] = self._active_delegation.to_payload()
        await self._record_run_event("run", "run_started", payload)
        self._active_run_state = await self._run_state_store().create(
            run_id=self._active_run_id,
            agent_id=self.config.agent_id,
            trace_id=get_trace_id(),
            original_input=input_msg,
        )

    async def _finish_run_record(
        self,
        *,
        status: str,
        usage: TokenUsage,
        llm_calls: int,
        tool_calls: int,
        duration_ms: int,
        error_message: str | None = None,
    ) -> None:
        if self.db._session_factory is None or not self._active_run_id:
            return
        if self._active_run_finished:
            return
        self._active_run_finished = True
        await self._record_run_event(
            "run",
            "run_finished",
            {"status": status, "duration_ms": duration_ms, "error_message": error_message},
        )
        if self._active_run_state is not None:
            if status == "completed":
                self._active_run_state = await self._run_state_store().complete(self._active_run_state)
            else:
                self._active_run_state = await self._run_state_store().fail(
                    self._active_run_state,
                    error_message=error_message or status,
                )
        await self.db.update_one(
            "agent_runs",
            self._active_run_id,
            status=status,
            llm_calls=llm_calls,
            tool_calls=tool_calls,
            total_input_tokens=usage.input_tokens,
            total_output_tokens=usage.output_tokens,
            duration_ms=duration_ms,
            error_message=error_message,
            finished_at=datetime.now(UTC).replace(tzinfo=None),
        )

    async def _hydrate_session_summary(self) -> None:
        if self.db._session_factory is None or not self._active_session_id:
            self.memory.set_persisted_session_summary(None)
            return
        async with self.db._session_factory() as session:
            row = await get_agent_session_summary(
                session,
                project_id=self.scope.project_id,
                agent_id=self.config.agent_id,
                session_id=self._active_session_id,
            )
        self.memory.set_persisted_session_summary(getattr(row, "summary_text", None))

    async def _persist_session_summary(self) -> None:
        if self.db._session_factory is None or not self._active_session_id:
            return
        summary = self.memory.load_session_scratch().strip()
        if not summary:
            return
        async with self.db._session_factory() as session:
            await upsert_agent_session_summary(
                session,
                project_id=self.scope.project_id,
                agent_id=self.config.agent_id,
                session_id=self._active_session_id,
                summary_text=summary[:10_000],
                message_count=len(self._checkpoint_messages),
            )
            await session.commit()
        await self._record_run_event(
            "memory",
            "session_summary_persisted",
            {"session_id": self._active_session_id, "summary_chars": len(summary)},
        )

    async def _record_run_event(self, category: str, event_type: str, payload: dict) -> None:
        if self.db._session_factory is None or not self._active_run_id:
            return
        sequence_no = self._next_run_event_sequence()
        await self.db.insert(
            "agent_run_events",
            run_id=self._active_run_id,
            trace_id=get_trace_id(),
            agent_id=self.config.agent_id,
            sequence_no=sequence_no,
            category=category,
            event_type=event_type,
            payload=payload,
        )
