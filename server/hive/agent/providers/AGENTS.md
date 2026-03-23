# LLM Provider Module

## What This Directory Is
Multi-LLM provider adapter layer. Two provider classes cover 95% of models.

## Key Files
- `base.py` — LLMProvider ABC + LLMResponse / TokenUsage / ToolCall data structures
- `anthropic.py` — AnthropicProvider (Claude family)
- `openai_compat.py` — OpenAICompatibleProvider (OpenAI/DeepSeek/Qwen/Ollama/Azure/Groq)
- `__init__.py` — PROVIDER_REGISTRY + MODEL_REGISTRY + create_provider() factory

## Design Docs
See `internal-docs/agent-loop-design.md` Chapter 2.

## Red Lines
- All providers MUST return the unified `LLMResponse` format. Never handle provider differences at call sites.
- `MODEL_REGISTRY` is static config. Adding a model = adding one dict entry, no code changes.
- Providers never hold API keys. Keys come from `create_provider(model, credential_proxy)`.
- `count_tokens()` is an estimate. Use ~3 chars/token for mixed CJK/English text.
