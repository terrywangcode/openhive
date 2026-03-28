"""OpenAI-compatible provider (OpenAI, DeepSeek, Qwen, Ollama, Azure, Groq, etc.)."""

import json

import openai

from hive.agent.providers import MODEL_REGISTRY
from hive.agent.providers.base import LLMProvider, LLMResponse, TokenUsage, ToolCall
from hive.errors import ProviderError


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
        kwargs: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = self._convert_tools(tools)

        try:
            response = await self.client.chat.completions.create(**kwargs)
        except openai.APIError as exc:
            raise ProviderError(f"OpenAI-compatible API error: {exc}") from exc

        return self._to_llm_response(response)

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

        return LLMResponse(
            text=message.content or "",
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
