# OpenHive

**A general-purpose multi-agent platform for business automation.**

OpenHive lets you deploy AI agents that collaborate through a messaging platform (Feishu/Lark). A **Keeper** agent manages each project, spawning **Scout** assistants that live inside group chats, while **Forager** pipelines run automated data-processing workflows in the background — all without writing a single line of agent logic.

The platform ships a complete sentiment-monitoring use case out of the box, but the runtime is fully scenario-agnostic; swap in your own Skills and Plugins to build any business workflow.

---

## Key Concepts

```
Hive (platform gateway)
 ├── Keeper   — one per project, the project's PM agent (Claude Sonnet)
 ├── Scout    — one per group chat, the group assistant (Claude Haiku)
 └── Forager  — automated background pipeline (classify / alert / report)
```

| Name | Role |
|------|------|
| **Hive** | Platform gateway — routes messages, manages credentials, runs the scheduler |
| **Keeper** | Project manager agent; creates Scouts, deploys Foragers, processes feedback |
| **Scout** | Group chat assistant; queries data, collects feedback, runs Skills |
| **Forager** | 7×24 data-processing pipeline (sentiment classifier → alert → daily report) |
| **Skill** | Stateless capability unit executed as a subprocess (stdin/stdout JSON) |
| **Plugin** | Business-specific extension injected into Keeper (Evolution, Deployment, Notification) |

---

## Architecture

```
┌──────────────────── Hive Gateway (always on, LLM-free) ─────────────────────┐
│  Feishu Webhook  →  Message Router  →  Auth Checker                         │
│  Gateway Bot (project creation, no LLM)                                      │
│  Credential Proxy  ·  APScheduler  ·  AgentPool                             │
└──────────────────────────┬──────────────────────────────────────────────────┘
                           │  wake on demand
              ┌────────────┼────────────┐
              ▼            ▼            ▼
        HiveAgent      HiveAgent    HiveAgent     ← unified runtime
        Keeper         Scout        Scout         ← config differentiates roles
        (Sonnet)       (Haiku)      (Haiku)

              ↕ stdout/stdin JSON subprocess
        ┌─────────────────────────────────────┐
        │  Skills / Pipeline-Skills           │
        │  pre-processor → classifier →       │
        │  router → handler → post-processor  │
        └─────────────────────────────────────┘
```

**Core design principles:**

- **One runtime, N configs** — `HiveAgent` is the only agent class; Keeper/Scout/Queen are instances configured differently.
- **Scope isolation** — all DB operations go through `ScopedDB`, which enforces `project_id`/`group_id` boundaries automatically.
- **Skills are subprocesses** — each Skill runs as a sandboxed Python script; no direct DB access, no shared state.
- **Gateway is LLM-free** — the platform entry point uses rule matching only; no LLM tokens are spent on routing.
- **Secrets never reach agents** — the `CredentialProxy` issues one-time tokens; agents never hold API keys directly.

---

## Features

- **Unified agent loop** — a single `HiveAgent` class handles all roles via `AgentConfig` injection
- **Feishu (Lark) integration** — HMAC-verified webhook, message parsing, DM and group chat
- **Multi-turn project creation** — `GatewayBot` guides PMs through project setup without LLM
- **Invite-code admission** — whitelist + one-time invite codes for PM onboarding
- **Layered memory** — MEMORY.md + role files + time-decayed date logs + GLOBAL.md budget system
- **Memory compaction** — LLM-powered MEMORY.md compression with automatic backup/restore
- **Tool transparency** — critical Keeper operations auto-notify the PM before and after execution
- **Config-driven scheduler** — cron schedules live in `config.yaml`; `HEARTBEAT.md` is editable without code changes
- **Skill pipeline** — serial subprocess execution with `stage_results` chaining and timeout guards
- **Feedback loop** — Scout writes to `feedback_queue` → Keeper analyses → `ChangeProposal` → PM approves
- **Docker Forager** — pipeline-skills run as Docker containers with drain-on-restart support
- **Multiple LLM providers** — Anthropic Claude, OpenAI, DeepSeek, Qwen, Ollama (OpenAI-compatible)

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Language | Python 3.12+ |
| API server | FastAPI + uvicorn |
| LLM | Anthropic Claude (Sonnet 4.6 / Haiku 4.5) |
| Database | PostgreSQL 16 + asyncpg |
| ORM | SQLAlchemy 2.0 (async) |
| Scheduler | APScheduler |
| Container | Docker (Forager pipelines) |
| Config | Pydantic Settings + YAML |
| Logging | structlog |
| Package manager | uv |

---

## Quick Start

### Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) package manager
- Docker (for PostgreSQL and Forager pipelines)
- A [Feishu Open Platform](https://open.feishu.cn) app (for production; not needed for local testing)

### 1. Clone and install

```bash
git clone https://github.com/your-org/openhive.git
cd openhive

# Install server dependencies
cd server
uv sync --all-extras
```

### 2. Configure environment

```bash
# Copy the example .env to the repo root
cp .env.example .env
```

Edit `.env` — at minimum set:

```bash
# Database (matches docker-compose.yml)
DB_PASSWORD=hive
DATABASE_URL=postgresql+asyncpg://hive:hive@localhost:5432/hive

# LLM
ANTHROPIC_API_KEY=sk-ant-...

# Feishu (leave as placeholders for local testing without Feishu)
FEISHU_APP_ID=cli_xxx
FEISHU_APP_SECRET=xxx
FEISHU_VERIFICATION_TOKEN=xxx
```

### 3. Start PostgreSQL

```bash
docker compose up -d postgres
```

### 4. Run the server

```bash
make run
# → cd server && uv run uvicorn hive.main:app --reload --port 8080
```

Verify it's up:

```bash
curl http://localhost:8080/healthz
# {"status":"ok"}
```

The server logs `main.db_ready` and `scheduler.started` on successful startup.

### 5. Run tests

```bash
make test
# 283 tests, all passing
```

---

## Project Layout

```
openhive/
├── server/
│   ├── hive/
│   │   ├── main.py               # FastAPI entry point (uvicorn hive.main:app)
│   │   ├── config.py             # Pydantic Settings
│   │   ├── errors.py             # Typed exception hierarchy
│   │   ├── agent/                # Unified agent runtime
│   │   │   ├── runtime.py        # HiveAgent — single agent loop
│   │   │   ├── config.py         # AgentConfig + factory functions
│   │   │   ├── memory.py         # Layered memory with LLM compaction
│   │   │   ├── context.py        # Context window manager
│   │   │   ├── llm.py            # LLMClient
│   │   │   ├── providers/        # Anthropic + OpenAI-compatible providers
│   │   │   └── tools/            # ToolRegistry + Keeper/Scout tools
│   │   ├── gateway/              # Platform gateway (LLM-free)
│   │   │   ├── feishu.py         # Webhook verification + message parsing
│   │   │   ├── router.py         # Message routing
│   │   │   ├── bot.py            # GatewayBot (project creation, no LLM)
│   │   │   ├── auth.py           # AuthChecker (whitelist + invite codes)
│   │   │   ├── scheduler.py      # Config-driven cron scheduler
│   │   │   └── credential_proxy.py  # Per-agent credential access control
│   │   ├── pool/                 # Agent lifecycle management
│   │   ├── plugins/              # Business-specific extensions
│   │   │   ├── base.py           # EvolutionPlugin / DeploymentPlugin / NotificationPlugin ABCs
│   │   │   ├── evolution/        # SentimentEvolutionPlugin
│   │   │   ├── deployment/       # DockerDeploymentPlugin
│   │   │   └── notification/     # FeishuNotificationPlugin
│   │   ├── skills/               # Skill execution engine
│   │   │   ├── registry.py       # SKILL.md loader
│   │   │   └── pipeline.py       # Serial subprocess executor
│   │   ├── forager/              # Pipeline engine
│   │   │   ├── runner.py         # ForagerRunner (single pipeline execution)
│   │   │   └── manager.py        # ForagerManager (history + status)
│   │   ├── security/             # Content wrapping + credential resolution
│   │   └── db/                   # ScopedDB + SQLAlchemy models + Alembic
│   ├── skills/                   # Skill library (subprocess scripts)
│   │   ├── core/                 # pre-processor, router, post-processor
│   │   ├── classifiers/          # intent-classifier-hybrid
│   │   ├── detectors/            # feedback-detector-sentiment
│   │   ├── handlers/             # data-query-basic
│   │   └── pipeline-skills/      # sentiment-classifier, alert-sender-feishu, report-generator-daily
│   ├── projects/                 # Runtime project data (gitignored except config templates)
│   │   ├── GLOBAL.md             # Cross-project knowledge loaded by all Keepers
│   │   └── xiaomi_auto/          # Example project config
│   └── tests/                    # 283 tests (pytest + pytest-asyncio)
├── docker-compose.yml
├── Dockerfile.gateway
├── Makefile
└── .env.example
```

---

## How It Works

### PM onboarding

```
PM opens Feishu → sends message to Hive Bot
   ↓
AuthChecker: is PM whitelisted?
   No  → "Enter your invite code"
   Yes ↓
GatewayBot: does PM have a project?
   No  → multi-turn create flow (name → keywords → confirm)
   Yes → route to Keeper
   ↓
Keeper initialised → sends intro DM to PM
```

### Group chat message flow

```
Group message arrives
   ↓ pre-processor (normalise, strip @mentions)
   ↓ intent-classifier-hybrid (rules → LLM fallback)
   ↓ router (select handler from intent)
   ↓ handler (data-query-basic or feedback-detector-sentiment)
   ↓ post-processor (format reply)
   → Scout sends reply to group
```

### Feedback loop

```
Scout.write_feedback() → feedback_queue table
   ↓ (cron: 18:00 daily)
Keeper wakes up → query_data (unprocessed feedback)
   ↓
SentimentEvolutionPlugin.on_feedback_event()
   → ChangeProposal list (miss rate, FP rate, high-severity)
   ↓
Keeper notifies PM → PM approves via approve_change tool
   ↓ git commit → Pipeline restart if needed
```

---

## Writing a Custom Skill

Each Skill is a standalone Python script communicating over stdin/stdout:

```python
# skills/my-skill/scripts/run.py
import json, sys

def main():
    data = json.loads(sys.stdin.read())
    # data: {"message": str, "context": dict, "config": dict, "stage_results": dict}

    result = {"reply": f"Processed: {data['message']}", "error": None}
    print(json.dumps(result))

if __name__ == "__main__":
    main()
```

Add a `SKILL.md` alongside it:

```yaml
---
name: my-skill
version: 1.0.0
description: My custom skill
skill_type: handler
trigger_intent: "query"
compatible_group_types:
  - internal
  - client
---
```

Install it into a Scout via Keeper:
> PM: "Install my-skill into the internal group"
> Keeper: ✅ Skill 'my-skill' installed into group oc_xxx.

---

## Writing a Custom Plugin

```python
from hive.plugins.base import EvolutionPlugin, ChangeProposal

class MyEvolutionPlugin(EvolutionPlugin):
    async def on_feedback_event(self, project_id, feedbacks):
        # Analyse feedbacks, return proposals
        return [ChangeProposal(
            change_type="config_update",
            description="Adjust threshold",
            diff_content="threshold: 0.7 → 0.65",
            risk_level="low",
            auto_apply=False,
        )]

    async def run_shadow_test(self, project_id, proposal):
        return {"passed": True, "report": "Looks good."}
```

---

## Configuration Reference

### Environment variables (`.env`)

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL async URL | `postgresql+asyncpg://hive:password@localhost:5432/hive` |
| `ANTHROPIC_API_KEY` | Anthropic API key | — |
| `FEISHU_APP_ID` | Feishu app ID | — |
| `FEISHU_APP_SECRET` | Feishu app secret | — |
| `FEISHU_VERIFICATION_TOKEN` | Webhook verification token | — |
| `HIVE_WORKSPACE` | Project data directory | `/data/hive` |
| `HIVE_MAX_ACTIVE_AGENTS` | Max concurrent agents | `20` |
| `HIVE_ADMIN_FEISHU_USER_ID` | Bootstrap admin user | — |

### Project config (`projects/{id}/config.yaml`)

```yaml
project:
  id: my_project
  name: "My Project"
  status: active

pm_feishu_user_id: "ou_xxx"

keeper_identity:
  name: "Bee"
  vibe: "professional, concise, data-driven"

schedules:
  heartbeat:
    cron: "0 * * * *"
    prompt_file: HEARTBEAT.md     # PM-editable checklist
  process_feedback:
    cron: "0 18 * * *"
    prompt: "Process the feedback queue."
  pipeline:
    cron: "0 * * * *"
    run_forager: true             # triggers Forager before Keeper
    prompt: "Check pipeline results."
```

---

## Make Targets

```bash
make run          # Start the server (hot-reload)
make test         # Run all tests
make lint         # ruff check
make format       # ruff format
make migrate      # alembic upgrade head
make db           # Start PostgreSQL via docker compose
make db-stop      # Stop PostgreSQL
make install      # uv sync --all-extras
```

---

## Roadmap

| Phase | Status | Description |
|-------|--------|-------------|
| Week 1 | ✅ Done | Core runtime, Gateway, DB, Security |
| Week 2 | ✅ Done | Keeper tools, Scheduler, Plugins |
| Week 3 | ✅ Done | Scout tools, Skill engine, 6 skills |
| Week 4 | ✅ Done | Forager pipeline, Feedback loop |
| Week 5 | Planned | Web Dashboard (Next.js) |
| Phase 2 | Planned | Queen agent, Vector memory, K8s deployment |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

All code, comments, commit messages, and documentation must be in English.
User-facing messages sent to Feishu (runtime) may be in Chinese.

---

## License

MIT — see [LICENSE](LICENSE).
