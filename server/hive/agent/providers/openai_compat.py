"""OpenAI-compatible provider (OpenAI, DeepSeek, Qwen, Ollama, Azure, Groq, etc.)."""

import json

import openai
import structlog

from hive.agent.providers import MODEL_REGISTRY
from hive.agent.providers.base import LLMProvider, LLMResponse, TokenUsage, ToolCall
from hive.errors import ProviderError

logger = structlog.get_logger("hive.agent.providers.openai_compat")


class OpenAICompatibleProvider(LLMProvider):
    """OpenAI API and any OpenAI-compatible endpoint.

    Covers: OpenAI, DeepSeek, Qwen (DashScope), Ollama, Azure, Groq, xAI, etc.
    Pass ``base_url`` to redirect to a non-OpenAI endpoint.
    """

    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None):
        self.model = model
        self.client = openai.AsyncOpenAI(api_key=api_key or "none", base_url=base_url)
        self._info: dict = MODEL_REGISTRY.get(model, {})

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        converted = [self._convert_message(m) for m in messages]
        kwargs: dict = {
            "model": self.model,
            "messages": converted,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = self._convert_tools(tools)

        # Log message roles being sent (helps trace tool-call conversation flow)
        msg_roles = [f"{m['role']}{'(tool_calls)' if m.get('tool_calls') else ''}" for m in converted]
        logger.info(
            "provider.chat_request",
            model=self.model,
            message_roles=msg_roles,
            tool_count=len(tools) if tools else 0,
        )

        try:
            response = await self.client.chat.completions.create(**kwargs)
        except openai.APIStatusError as exc:
            logger.error("provider.api_error", model=self.model, status_code=exc.status_code, error=str(exc))
            raise ProviderError(f"OpenAI-compatible API error: {exc}", status_code=exc.status_code) from exc
        except (openai.APIConnectionError, openai.APITimeoutError) as exc:
            logger.error("provider.api_error", model=self.model, error_type=type(exc).__name__, error=str(exc))
            raise ProviderError(f"OpenAI-compatible connection/timeout error: {exc}") from exc
        except openai.APIError as exc:
            logger.error("provider.api_error", model=self.model, error=str(exc))
            raise ProviderError(f"OpenAI-compatible API error: {exc}") from exc
        except Exception as exc:
            logger.error(
                "provider.unexpected_error",
                model=self.model,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            raise

        result = self._to_llm_response(response)
        logger.info(
            "provider.chat_response",
            model=self.model,
            has_tool_calls=bool(result.tool_calls),
            stop_reason=result.stop_reason,
            text_length=len(result.text),
        )
        return result

    @staticmethod
    def _convert_message(msg: dict) -> dict:
        """Convert unified message format to OpenAI format.

        The unified format uses ``tool_use_id`` (Anthropic convention).
        OpenAI expects ``tool_call_id`` for tool-result messages.
        """
        if msg["role"] == "tool":
            return {
                "role": "tool",
                "tool_call_id": msg["tool_use_id"],
                "content": msg["content"],
            }
        return msg

    def _convert_tools(self, tools: list[dict]) -> list[dict]:
        """Convert unified tool schema to OpenAI function-calling format."""
        return [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["input_schema"],
                },
            }
            for t in tools
        ]

    def _to_llm_response(self, response) -> LLMResponse:
        """Convert OpenAI response to unified LLMResponse."""
        choice = response.choices[0]
        message = choice.message

        tool_calls: list[ToolCall] | None = None
        if message.tool_calls:
            tool_calls = [
                ToolCall(
                    id=tc.id,
                    name=tc.function.name,
                    arguments=json.loads(tc.function.arguments),
                )
                for tc in message.tool_calls
            ]

        stop_reason = "tool_use" if tool_calls else "stop"
        if choice.finish_reason == "length":
            stop_reason = "length"

        text = message.content or ""
        # Qwen3-max (and other thinking-mode models) sometimes write the final
        # explanation in `reasoning_content` and leave `content` empty when no
        # tool calls remain.  Fall back to reasoning_content so the caller
        # always receives a non-empty text for final-turn responses.
        if not text and tool_calls is None:
            reasoning: str | None = getattr(message, "reasoning_content", None)
            if reasoning is None:
                reasoning = (getattr(message, "model_extra", None) or {}).get(
                    "reasoning_content"
                )
            if reasoning:
                text = str(reasoning)

        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            usage=TokenUsage(
                input_tokens=response.usage.prompt_tokens,
                output_tokens=response.usage.completion_tokens,
            ),
            stop_reason=stop_reason,
            raw=response.model_dump(),
        )

    def count_tokens(self, messages: list[dict]) -> int:
        total_chars = sum(len(str(m.get("content", ""))) for m in messages)
        return int(total_chars / 3)

    @property
    def context_window(self) -> int:
        return self._info["context_window"]

    @property
    def max_output_tokens(self) -> int:
        return self._info.get("max_output", 4096)
