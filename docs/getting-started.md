# Getting Started with OpenHive

## Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.12+ | Backend runtime |
| Node.js | 18+ | Frontend |
| Docker | 20+ | PostgreSQL |
| uv | latest | Python package manager (`pip install uv`) |
| Feishu App | — | Bot credentials (for Feishu features) |

---

## 1. Clone & Configure

```bash
git clone https://github.com/your-org/openhive.git
cd openhive
```

Copy the example environment file:

```bash
cp .env.example .env
```

Edit `.env` with your values:

```dotenv
# Database (matches docker-compose.yml)
DATABASE_URL=postgresql+asyncpg://hive:password@localhost:5432/hive
DB_PASSWORD=password

# Feishu App credentials
FEISHU_APP_ID=cli_xxxxxxxx
FEISHU_APP_SECRET=your_secret
FEISHU_VERIFICATION_TOKEN=your_verification_token

# LLM (at least one required)
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...

# Dashboard session signing key (change in production)
DASHBOARD_SESSION_SECRET=change-me-in-production

# First admin user
HIVE_ADMIN_FEISHU_USER_ID=ou_your_feishu_user_id
```

---

## 2. Start PostgreSQL

```bash
docker compose up -d postgres
```

---

## 3. Install & Migrate (Backend)

```bash
cd server
uv sync --all-extras
uv run alembic upgrade head
```

---

## 4. Run the Server

```bash
# From repo root:
make run
# or
cd server && uv run uvicorn hive.main:app --reload --port 8080
```

Server starts at `http://localhost:8080`. Verify:

```bash
curl http://localhost:8080/healthz
# {"status":"ok"}
```

---

## 5. Run the Dashboard (Frontend)

```bash
cd web
npm install
npm run dev
```

Dashboard opens at `http://localhost:3000`.

> API calls are proxied to `:8080` via Next.js rewrites — no CORS issues.

---

## 6. First-Time Admin Setup

### Generate a session token

```bash
cd server
python3 -c "
import sys; sys.path.insert(0, '..')
from hive.gateway.middleware import encode_session_token
import os
secret = os.environ.get('DASHBOARD_SESSION_SECRET', 'change-me-in-production')
print(encode_session_token('YOUR_FEISHU_USER_ID', 'admin', secret))
"
```

Use the token in a browser cookie (`session_token`) to access the Dashboard at `http://localhost:3000`.

### Seed the first admin user

```bash
cd server
uv run python - <<'EOF'
import asyncio, os, sys
sys.path.insert(0, '..')
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from hive.db.models import PlatformAuthorizedUser
from datetime import datetime

async def main():
    engine = create_async_engine(os.environ['DATABASE_URL'])
    async with AsyncSession(engine) as session:
        user = PlatformAuthorizedUser(
            feishu_user_id=os.environ['HIVE_ADMIN_FEISHU_USER_ID'],
            role='admin',
        )
        session.add(user)
        await session.commit()
    await engine.dispose()
    print('Admin user created.')

asyncio.run(main())
EOF
```

---

## 7. Create Your First Project (via Feishu)

1. Open Feishu and find the **Hive 平台助手** bot.
2. Send: `创建项目 [项目名称]`
3. The bot creates the project and assigns you as PM.
4. Refresh the Dashboard — the project appears in the list.

---

## 8. Running Tests

```bash
# Unit tests (no server needed — recommended for development)
cd server && uv run python -m pytest tests/ --ignore=tests/integration --ignore=tests/test_e2e -q

# E2E smoke tests (requires running server + DB)
export TEST_ADMIN_TOKEN="<token from step 6>"
cd server && uv run python -m pytest tests/test_e2e/ -v

# Frontend component tests (vitest)
cd web && npm test
# or for a single run:
cd web && npx vitest run
```

After setup, visit the **Audit Log** tab in the Dashboard to see a timeline of Keeper tool
executions (create Scout, install skill, deploy forager, update config) with expandable diffs.

---

## 9. Backup

The `docker-compose.yml` includes a `backup` service that runs `scripts/backup.sh` daily at **02:15**. It backs up:
- PostgreSQL database (`pg_dump → gzip`)
- `projects/` directory (MEMORY.md, config.yaml, date logs, registries)

Backups are written to the `backups` Docker volume (or `$HIVE_BACKUP_DIR` on the host).

To run a one-off backup manually:
```bash
DB_PASSWORD=<your_password> ./scripts/backup.sh /path/to/backup/dir
```

Retention: last 7 days of each type. Older files are deleted automatically.

---

## 10. Feishu Webhook Setup

1. In Feishu Open Platform, set the **Event Subscription** URL to:
   `https://your-domain.com/webhook/feishu`
2. Enable events: `im.message.receive_v1`
3. Set the **Card Callback** URL to:
   `https://your-domain.com/webhook/feishu/card`
4. Copy the verification token into `.env` as `FEISHU_VERIFICATION_TOKEN`.

For local development, use [ngrok](https://ngrok.com):
```bash
ngrok http 8080
```

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `ModuleNotFoundError: No module named 'packages'` | Run from `server/` dir; `conftest.py` adds repo root |
| `401 Not authenticated` on Dashboard | Session token missing or expired — regenerate |
| Feishu webhook returns 401 | Verification token mismatch in `.env` |
| `asyncpg.exceptions.ConnectionDoesNotExistError` | PostgreSQL not running — `docker compose up -d postgres` |
