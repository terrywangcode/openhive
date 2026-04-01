# OpenHive

[![CI](https://github.com/TerryWongCode/openhive/actions/workflows/ci.yml/badge.svg)](https://github.com/TerryWongCode/openhive/actions/workflows/ci.yml)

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
│  Feishu WebSocket (lark-oapi SDK)  →  Message Router  →  Auth Checker       │
│  Gateway Bot (project creation, no LLM)                                      │
│  Dashboard Auth (username/password)  ·  Credential Proxy  ·  APScheduler    │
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

┌──────────────────── Web Dashboard (Next.js) ────────────────────────────────┐
│  /projects      — overview, keeper status, pending feedback counts           │
│  /projects/[id] — detail: agents, trend chart, scouts, changes, feedback    │
│  /audit         — full change history with inline diff viewer                │
│  /admin         — user management, invite codes                              │
└─────────────────────────────────────────────────────────────────────────────┘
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
- **Feishu (Lark) integration** — official `lark-oapi` SDK with WebSocket long connection, DM and group chat
- **Interactive card notifications** — alert cards (negative spike), daily report cards, approval cards with action buttons
- **Card action handling** — PM clicks "mark handled" / "approve" / "reject" directly inside Feishu
- **Multi-channel Feishu support** — multiple Feishu apps per project; one channel designated as Keeper DM
- **Template-driven project creation** — `GatewayBot` offers pre-built templates (e.g. Sentiment Monitoring); PM picks a number or selects Custom; `GET /api/templates` exposes the same list in the Dashboard
- **Multi-turn project creation** — `GatewayBot` guides PMs through template → name → keywords → confirm without LLM
- **Invite-code admission** — whitelist + one-time invite codes for PM onboarding
- **Layered memory** — MEMORY.md + role files + time-decayed date logs + GLOBAL.md budget system
- **Memory compaction** — LLM-powered MEMORY.md compression with automatic backup/restore
- **Tool transparency** — critical Keeper operations auto-notify the PM before and after execution
- **Config-driven scheduler** — cron schedules live in `config.yaml`; `HEARTBEAT.md` is PM-editable without code changes
- **Skill pipeline** — serial subprocess execution with `stage_results` chaining and timeout guards
- **Feedback loop** — Scout writes to `feedback_queue` → Keeper analyses → `ChangeProposal` → PM approves via card
- **Skill version isolation** — each project pins its own skill version; upgrades are opt-in and non-disruptive
- **Prompt shadow testing** — Forager runs both production and shadow prompts in parallel, diffs outputs, stores results for PM review via Dashboard
- **Soft delete** — projects, groups, and agents are logically deleted (deleted_at) rather than hard-removed, preserving audit trails
- **Rate limiting** — sliding-window per-user rate limiter on Gateway and Dashboard API
- **Docker Forager** — pipeline-skills run as Docker containers with drain-on-restart support
- **Web Dashboard** — Next.js app with project overview, trend charts (ECharts), audit log with diff viewer, admin panel, prompt-test review
- **Dashboard auth** — username/password login with scrypt-hashed passwords; HMAC-signed session cookies; admin bootstrapped from env vars
- **Multiple LLM providers** — Anthropic Claude, OpenAI, DeepSeek, Qwen, Ollama (OpenAI-compatible)

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend language | Python 3.12+ |
| API server | FastAPI + uvicorn |
| LLM | Anthropic Claude (Sonnet 4.6 / Haiku 4.5) |
| Database | PostgreSQL 16 + asyncpg |
| ORM | SQLAlchemy 2.0 (async) |
| Feishu SDK | lark-oapi (WebSocket long connection) |
| Scheduler | APScheduler |
| Container | Docker (Forager pipelines) |
| Config | Pydantic Settings + YAML |
| Logging | structlog |
| Package manager | uv |
| Frontend | Next.js 16 + React 19 + TypeScript |
| UI styles | Tailwind CSS v4 |
| Server state | TanStack Query v5 |
| Charts | ECharts 6 |
| Frontend tests | Vitest + Testing Library |

---

## Quick Start

See **[docs/getting-started.md](docs/getting-started.md)** for the full setup guide with troubleshooting.

### Prerequisites

- Python 3.12+, Node.js 18+
- [uv](https://docs.astral.sh/uv/) (`pip install uv`)
- Docker (pgvector-backed PostgreSQL + Forager pipelines)
- (Optional) A [Feishu Open Platform](https://open.feishu.cn) app — only needed for bot messaging

### 1. Clone and configure

```bash
git clone https://github.com/your-org/openhive.git
cd openhive
cp .env.example .env   # then edit with your values
```

Key `.env` variables:

```dotenv
DATABASE_URL=postgresql+asyncpg://hive:password@localhost:5432/hive
ANTHROPIC_API_KEY=sk-ant-...
DASHBOARD_SESSION_SECRET=change-me-in-production

# Admin account (auto-created on first boot)
HIVE_ADMIN_USERNAME=admin
HIVE_ADMIN_PASSWORD=change-me

# Feishu (optional — only for bot messaging)
FEISHU_APP_ID=cli_xxx
FEISHU_APP_SECRET=xxx
FEISHU_VERIFICATION_TOKEN=xxx
FEISHU_ENCRYPT_KEY=xxx
```

### 2. Start PostgreSQL

```bash
docker compose up -d postgres
```

The bundled `docker-compose.yml` uses `pgvector/pgvector:pg16`, so the local
database supports the `vector` extension required by hybrid memory search.

### 3. Install and migrate

```bash
cd server && uv sync --all-extras && uv run alembic upgrade head
```

Alembic honors `DATABASE_URL`, so you can point migrations at an alternate
database instance when needed:

```bash
cd server && DATABASE_URL=postgresql+asyncpg://hive:password@localhost:5432/hive uv run alembic upgrade head
```

### 4. Run the backend

```bash
make run        # starts http://localhost:8080
curl http://localhost:8080/healthz   # {"status":"ok"}
```

### 5. Run the Dashboard

```bash
cd web && npm install && npm run dev   # http://localhost:3000
```

API calls are proxied to `:8080` via Next.js rewrites — no CORS configuration needed in development.

### 6. Log in to the Dashboard

Open `http://localhost:3000` — you'll be redirected to the login page.
Log in with the admin credentials set in `.env` (`HIVE_ADMIN_USERNAME` / `HIVE_ADMIN_PASSWORD`).

Once logged in, go to **Admin** to create PM user accounts (username + password).

### 7. Run tests

```bash
make test          # 591 backend unit tests (no server required)
cd web && npm test # frontend component tests
make test-e2e      # API smoke tests (requires a live backend server)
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
│   │   │   ├── feishu.py         # FeishuClient (lark-oapi SDK) — send text + cards
│   │   │   ├── feishu_ws.py      # WebSocket long-connection event dispatcher
│   │   │   ├── feishu_cards.py   # Interactive card builders (alert, daily report, approval)
│   │   │   ├── card_handlers.py  # Card button action handlers
│   │   │   ├── password.py       # scrypt password hashing + verification
│   │   │   ├── middleware.py     # Dashboard session token encode/decode + FastAPI dependency
│   │   │   ├── router.py         # Message routing
│   │   │   ├── bot.py            # GatewayBot (project creation, no LLM)
│   │   │   ├── auth.py           # AuthChecker (whitelist + invite codes)
│   │   │   ├── scheduler.py      # Config-driven cron scheduler
│   │   │   ├── template_service.py  # load_templates / apply_template
│   │   │   ├── project_service.py   # create_project (shared by bot + API)
│   │   │   ├── credential_proxy.py
│   │   │   └── api/              # Dashboard REST API
│   │   │       ├── projects.py   # /api/projects + /api/templates (public)
│   │   │       ├── admin.py      # GET/POST /api/admin/users, invite-codes
│   │   │       └── auth.py       # POST /api/auth/login, GET /api/auth/me, POST /api/auth/logout
│   │   ├── pool/                 # Agent lifecycle management
│   │   ├── plugins/              # Business-specific extensions
│   │   ├── skills/               # Skill execution engine
│   │   ├── forager/              # Pipeline engine
│   │   ├── security/             # Content wrapping + credential resolution
│   │   └── db/                   # ScopedDB + SQLAlchemy models + Alembic
│   ├── templates/                # Project templates (YAML, one per use-case)
│   │   └── sentiment-monitoring.yaml
│   ├── skills/                   # Skill library (subprocess scripts)
│   │   ├── core/                 # pre-processor, router, post-processor
│   │   ├── classifiers/          # intent-classifier-hybrid
│   │   ├── detectors/            # feedback-detector-sentiment
│   │   ├── handlers/             # data-query-basic
│   │   └── pipeline-skills/      # sentiment-classifier, alert-sender-feishu, report-generator-daily
│   ├── projects/                 # Runtime project data (gitignored except config templates)
│   └── tests/                    # 591 unit tests (pytest + pytest-asyncio)
├── web/
│   └── src/
│       ├── app/
│       │   ├── login/            # Username/password login page
│       │   ├── projects/         # Project overview + detail pages
│       │   ├── audit/            # Audit log page with diff viewer and filters
│       │   └── admin/            # User + invite code management
│       ├── components/
│       │   ├── navbar.tsx        # Client navbar with user menu + logout
│       │   ├── project-card.tsx  # Project summary card
│       │   ├── agent-status.tsx  # Agent status badge + card
│       │   ├── trend-chart.tsx   # ECharts line chart + range selector
│       │   ├── change-diff.tsx   # Expandable inline diff viewer
│       │   └── pagination.tsx    # Reusable pagination component
│       ├── lib/
│       │   ├── api.ts            # Typed API client (projectsApi, adminApi, authApi)
│       │   ├── auth-context.tsx  # AuthProvider + useAuth() hook
│       │   └── providers.tsx     # TanStack QueryClientProvider + AuthProvider
│       ├── middleware.ts         # Next.js middleware (auth redirect)
│       └── types/
│           └── api.ts            # TypeScript API types (synced with packages/shared/)
├── packages/
│   └── shared/
│       ├── api_types.py          # Pydantic models — source of truth for API contract
│       └── api_types.ts          # TypeScript types (manually synced with api_types.py)
├── docs/
│   ├── getting-started.md        # Full setup guide with troubleshooting
│   └── e2e-test-checklist.md     # Manual end-to-end pipeline checklist
├── docker-compose.yml
├── Dockerfile.gateway
├── Makefile
└── .env.example
```

---

## How It Works

### PM onboarding

```
Admin creates PM account in Dashboard (/admin)
   ↓
PM logs into Dashboard with username/password
   ↓
PM opens Feishu → sends message to Hive Bot
   ↓
AuthChecker: is PM's Feishu ID bound to a platform user?
   No  → "Enter your invite code"
   Yes ↓
GatewayBot: does PM have a project?
   No  → multi-turn create flow (template → name → keywords → confirm)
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
Keeper sends approval card to PM → PM clicks Approve/Reject in Feishu
   ↓ WebSocket card_action event → handle_change_approval()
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

Install via Keeper:
> PM: "Install my-skill into the internal group"
> Keeper: Skill 'my-skill' installed into group oc_xxx.

---

## Writing a Custom Plugin

```python
from hive.plugins.base import EvolutionPlugin, ChangeProposal

class MyEvolutionPlugin(EvolutionPlugin):
    async def on_feedback_event(self, project_id, feedbacks):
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
| `DASHBOARD_SESSION_SECRET` | HMAC key for Dashboard session tokens | `change-me-in-production` |
| `HIVE_ADMIN_USERNAME` | Bootstrap admin username | `admin` |
| `HIVE_ADMIN_PASSWORD` | Bootstrap admin password (required for auto-creation) | — |
| `HIVE_ADMIN_FEISHU_USER_ID` | Optional Feishu ID for admin bot binding | — |
| `HIVE_WORKSPACE` | Project data directory | `/data/hive` |
| `HIVE_MAX_ACTIVE_AGENTS` | Max concurrent agents | `20` |
| `FEISHU_APP_ID` | Feishu app ID (optional — for bot messaging) | — |
| `FEISHU_APP_SECRET` | Feishu app secret | — |
| `FEISHU_VERIFICATION_TOKEN` | Feishu verification token | — |
| `FEISHU_ENCRYPT_KEY` | Feishu encrypt key (for WebSocket event subscription) | — |

### Project config (`projects/{id}/config.yaml`)

```yaml
project:
  id: my_project
  name: "My Project"
  status: active

pm_user_id: "alice"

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
    run_forager: true
    prompt: "Check pipeline results."
```

---

## Make Targets

```bash
make run          # Start the backend (hot-reload, :8080)
make dev-web      # Start the Dashboard dev server (:3000)
make test         # Backend unit tests (no server required)
make test-e2e     # API smoke tests (requires a live backend server)
make lint         # ruff (backend) + eslint (frontend)
make format       # ruff format
make migrate      # alembic upgrade head
make db           # Start pgvector-backed PostgreSQL via docker compose
make db-stop      # Stop PostgreSQL
make install      # uv sync --all-extras + npm install
make build-web    # Production build of the Dashboard
```

---

## Roadmap

| Phase | Status | Description |
|-------|--------|-------------|
| Week 1–4 | Done | Core runtime, Gateway, DB, Security, Keeper/Scout tools, Forager pipeline |
| Week 5–6 | Done | Web Dashboard, Feishu interactive cards, audit log, e2e test suite |
| W14 | Done | Multi-channel Feishu support, Dashboard channel config UI |
| W15 | Done | Soft delete, rate limiting, Dashboard auth hardening |
| W16 | Done | Prompt shadow testing (Forager + Dashboard review) |
| W17 | Done | Scout management UI, channel-scout linking |
| W18 | Done | Queen heartbeat, platform health endpoint |
| W19 | Done | Multilingual injection detection, memory sanitization |
| W20 | Done | Skill version isolation, prompt shadow test review in Dashboard |
| W21 | Done | Project template mechanism — 5-minute onboarding (#50), lint clean |
| v2.0 | In Progress | Queen agent, K8s NetworkPolicy, and follow-on platform work after shipped OPA policy runtime and PgVector hybrid memory search |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

All code, comments, commit messages, and documentation must be in English.
User-facing messages sent to Feishu (runtime) may be in Chinese.

---

## License

MIT — see [LICENSE](LICENSE).
