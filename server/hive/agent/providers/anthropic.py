"""Anthropic Claude provider implementation."""

import json

import anthropic as anthropic_sdk
import structlog

from hive.agent.providers import MODEL_REGISTRY
from hive.agent.providers.base import LLMProvider, LLMResponse, TokenUsage, ToolCall
from hive.errors import ProviderError

logger = structlog.get_logger("hive.agent.providers.anthropic")


class AnthropicProvider(LLMProvider):
    """Anthropic Claude series (claude-sonnet-4-6, claude-haiku-4-5-20251001, etc.)."""

    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None):
        self.model = model
        self.client = anthropic_sdk.AsyncAnthropic(api_key=api_key)
        self._info: dict = MODEL_REGISTRY[model]

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        # Separate system prompt from conversation
        system_prompt = ""
        conversation: list[dict] = []
        for msg in messages:
            if msg["role"] == "system":
                system_prompt = msg["content"]
            else:
                conversation.append(self._convert_message(msg))

        kwargs: dict = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": conversation,
        }
        if system_prompt:
            kwargs["system"] = system_prompt
        if tools:
            kwargs["tools"] = self._convert_tools(tools)

        msg_roles = [m["role"] for m in conversation]
        logger.info(
            "provider.chat_request",
            model=self.model,
            message_roles=msg_roles,
            tool_count=len(tools) if tools else 0,
        )

        try:
            response = await self.client.messages.create(**kwargs)
        except anthropic_sdk.APIStatusError as exc:
            logger.error("provider.api_error", model=self.model, status_code=exc.status_code, error=str(exc))
            raise ProviderError(f"Anthropic API error: {exc}", status_code=exc.status_code) from exc
        except (anthropic_sdk.APIConnectionError, anthropic_sdk.APITimeoutError) as exc:
            logger.error("provider.api_error", model=self.model, error_type=type(exc).__name__, error=str(exc))
            raise ProviderError(f"Anthropic connection/timeout error: {exc}") from exc
        except anthropic_sdk.APIError as exc:
            logger.error("provider.api_error", model=self.model, error=str(exc))
            raise ProviderError(f"Anthropic API error: {exc}") from exc

        result = self._to_llm_response(response)
        logger.info(
            "provider.chat_response",
            model=self.model,
            has_tool_calls=bool(result.tool_calls),
            stop_reason=result.stop_reason,
            text_length=len(result.text),
        )
        return result

    def _convert_message(self, msg: dict) -> dict:
        """Convert unified message format to Anthropic format."""
        if msg["role"] == "tool":
            return {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": msg["tool_use_id"],
                        "content": msg["content"],
                    }
                ],
            }
        if msg.get("tool_calls"):
            content: list[dict] = []
            if msg.get("content"):
                content.append({"type": "text", "text": msg["content"]})
            for tc in msg["tool_calls"]:
                # Runtime stores tool_calls in OpenAI wire format:
                # {"id", "type", "function": {"name", "arguments"(JSON str)}}
                fn = tc.get("function", {})
                raw_args = fn.get("arguments", "{}")
                content.append(
                    {
                        "type": "tool_use",
                        "id": tc["id"],
                        "name": fn["name"],
                        "input": json.loads(raw_args) if isinstance(raw_args, str) else raw_args,
                    }
                )
            return {"role": "assistant", "content": content}
        return msg

    def _convert_tools(self, tools: list[dict]) -> list[dict]:
        """Convert unified tool schema to Anthropic format."""
        return [
            {
                "name": t["name"],
                "description": t["description"],
                "input_schema": t["input_schema"],
            }
            for t in tools
        ]

    def _to_llm_response(self, response) -> LLMResponse:
        """Convert Anthropic response to unified LLMResponse."""
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []

        for block in response.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=block.id,
                        name=block.name,
                        arguments=block.input,
                    )
                )

        return LLMResponse(
            text="\n".join(text_parts),
            tool_calls=tool_calls if tool_calls else None,
            usage=TokenUsage(
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
                cache_read_tokens=getattr(response.usage, "cache_read_input_tokens", 0),
                cache_write_tokens=getattr(response.usage, "cache_creation_input_tokens", 0),
            ),
            stop_reason="tool_use" if tool_calls else "stop",
            raw=response.model_dump(),
        )

    def count_tokens(self, messages: list[dict]) -> int:
        total_chars = sum(len(str(m.get("content", ""))) for m in messages)
        return int(total_chars / 3)  # mixed Chinese/English: ~3 chars per token

    @property
    def context_window(self) -> int:
        return self._info["context_window"]

    @property
    def max_output_tokens(self) -> int:
        return self._info.get("max_output", 4096)
