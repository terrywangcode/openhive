# Gateway Module

## What This Directory Is
Hive Platform Gateway — the only long-running process. Contains NO LLM inference logic.

## Key Files
- `app.py` — FastAPI app, registers all routes
- `feishu.py` — Feishu webhook signature verification + message parsing
- `router.py` — Message routing: auth check → Gateway Bot / Keeper / Scout
- `bot.py` — Gateway Bot: invite admission, activation reminders, navigation, help (rule-based, no LLM)
- `auth.py` — AuthChecker: allowlist + invite codes
- `scheduler.py` — HiveScheduler: config-driven cron (supports prompt_file)
- `credential_proxy.py` — CredentialProxy: secret proxy + per-agent permission control

## Red Lines
- Gateway **NEVER calls LLM**. All LLM calls happen in HiveAgent.
- Gateway Bot (bot.py) **NEVER uses LLM** — rule matching + template replies only.
- All Feishu webhook requests MUST validate `X-Lark-Signature`.
- Unauthorized user messages MUST be blocked in router.py before reaching any Agent or Bot flow.
- CredentialProxy controls credential access at agent_id granularity.
- Scheduler never hardcodes cron times — reads from config.yaml. Supports `prompt_file` field.
