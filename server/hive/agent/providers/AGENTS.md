# LLM Provider Module

## What This Directory Is
Multi-LLM provider adapter layer. Two provider classes cover 95% of models.

## Key Files
- `base.py` — LLMProvider ABC + LLMResponse / TokenUsage / ToolCall data structures
- `anthropic.py` — AnthropicProvider (Claude family)
- `openai_compat.py` — OpenAICompatibleProvider (OpenAI/DeepSeek/Qwen/Ollama/Azure/Groq)
- `__init__.py` — PROVIDER_REGISTRY + MODEL_REGISTRY + create_provider() factory

## Design Docs
See the maintainer-only `agent-loop-design.md` design doc in the private
companion docs repo for provider abstractions, and
`llm-configuration-management.md` there for managed AI-settings resolution.

## Red Lines
- All providers MUST return the unified `LLMResponse` format. Never handle provider differences at call sites.
- `MODEL_REGISTRY` is static capability metadata. It carries provider/context/base_url hints, not live pricing.
- `create_provider()` must accept either a model string or an `LLMConfig`; explicit `LLMConfig.provider` wins over registry autodetection.
- Providers never hold API keys. Keys come from the runtime/factory layer rather than being hardcoded in provider instances.
- `count_tokens()` is an estimate. Use ~3 chars/token for mixed CJK/English text.
