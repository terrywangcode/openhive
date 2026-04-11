# OpenHive

[English](README.md) | 简体中文

**通用业务自动化多智能体平台**

OpenHive 是一个面向受治理 Agent 系统的自托管平台预览版。每个项目由一个 **Keeper** 智能体管理，它可以创建驻守在群聊中的 **Scout** 助手，同时 **Forager** 流水线在后台运行自动化数据处理工作流。当前仓库内置了飞书作为基线消息集成，但产品定位并不限定在单一 IM。

平台开箱即用地提供了完整的舆情监测用例，但运行时完全场景无关；你可以替换成自己的 Skills 和 Plugins 来构建任何业务工作流。

---

## 核心概念

```
Hive（平台网关）
 ├── Keeper   — 每个项目一个，项目的 PM 智能体（Claude Sonnet）
 ├── Scout    — 每个群聊一个，群助手（Claude Haiku）
 └── Forager  — 自动化后台流水线（分类 / 预警 / 日报）
```

| 名称 | 角色 |
|------|------|
| **Hive** | 平台网关 — 路由消息、管理凭证、运行调度器 |
| **Keeper** | 项目管理智能体；创建 Scout、部署 Forager、处理反馈 |
| **Scout** | 群聊助手；查询数据、收集反馈、运行 Skills |
| **Forager** | 7×24 数据处理流水线（情感分类器 → 预警 → 日报） |
| **Skill** | 无状态能力单元，作为子进程执行（stdin/stdout JSON） |
| **Plugin** | 业务特定扩展，注入到 Keeper（Evolution、Deployment、Notification） |

---

## 架构

```
┌──────────────────── Hive Gateway（常驻，无 LLM）─────────────────────────┐
│  飞书 WebSocket（lark-oapi SDK）→  消息路由  →  授权检查                  │
│  Gateway Bot（项目创建，无 LLM）                                         │
│  仪表盘鉴权（用户名/密码）·  凭证代理  ·  APScheduler                    │
└──────────────────────────┬──────────────────────────────────────────────┘
                           │  按需唤醒
              ┌────────────┼────────────┐
              ▼            ▼            ▼
        HiveAgent      HiveAgent    HiveAgent     ← 统一运行时
        Keeper         Scout        Scout         ← 配置区分角色
        (Sonnet)       (Haiku)      (Haiku)

              ↕ stdout/stdin JSON 子进程
        ┌─────────────────────────────────────┐
        │  Skills / Pipeline-Skills           │
        │  预处理器 → 分类器 →                 │
        │  路由器 → 处理器 → 后处理器          │
        └─────────────────────────────────────┘

┌──────────────────── Web 仪表盘（Next.js）──────────────────────────────────┐
│  /projects      — 总览：keeper 状态、待处理反馈数量                         │
│  /projects/[id] — 详情：智能体、趋势图、Scout、变更记录、反馈               │
│  /audit         — 完整变更历史，内联 diff 查看器                            │
│  /admin         — 用户管理、邀请码                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

**核心设计原则：**

- **一套运行时 + N 套配置** — `HiveAgent` 是唯一的智能体类；Keeper/Scout/Queen 是不同配置的实例。
- **Scope 隔离** — 所有数据库操作通过 `ScopedDB`，自动强制执行 `project_id`/`group_id` 边界。
- **Skills 是子进程** — 每个 Skill 作为沙箱 Python 脚本运行；无直接数据库访问，无共享状态。
- **Gateway 无 LLM** — 平台入口点仅使用规则匹配；路由不消耗 LLM tokens。
- **密钥永不到达智能体** — `CredentialProxy` 签发一次性 token；智能体从不直接持有 API 密钥。

---

## 特性

- **统一智能体循环** — 单个 `HiveAgent` 类通过 `AgentConfig` 注入处理所有角色
- **飞书（Lark）集成** — 官方 `lark-oapi` SDK，WebSocket 长连接，私聊和群聊
- **互动卡片通知** — 预警卡片（负面激增）、日报卡片、审批卡片（含操作按钮）
- **卡片动作处理** — PM 直接在飞书中点击"已处理"/"批准"/"拒绝"
- **多轮项目创建** — `GatewayBot` 引导 PM 完成项目设置，无需 LLM
- **邀请码准入** — 白名单 + 一次性邀请码用于 PM 入驻
- **分层记忆** — MEMORY.md + 角色文件 + 时间衰减日期日志 + GLOBAL.md 预算系统
- **记忆压缩** — LLM 驱动的 MEMORY.md 压缩，自动备份/恢复
- **工具透明化** — Keeper 关键操作在执行前后自动通知 PM
- **配置驱动调度器** — cron 调度存在 `config.yaml`；`HEARTBEAT.md` 可编辑无需改代码
- **Skill 流水线** — 串行子进程执行，`stage_results` 链式传递，超时保护
- **反馈闭环** — Scout 写入 `feedback_queue` → Keeper 分析 → `ChangeProposal` → PM 通过卡片审批
- **Docker Forager** — pipeline-skills 作为 Docker 容器运行，支持重启时 drain
- **Web 仪表盘** — Next.js 应用，含项目总览、趋势图（ECharts）、带 diff 查看器的审计日志、管理面板
- **仪表盘鉴权** — 用户名/密码登录，scrypt 密码哈希；HMAC 签名的 session cookie；管理员通过环境变量自动创建
- **多 LLM 提供商** — Anthropic Claude、OpenAI、DeepSeek、Qwen、Ollama（OpenAI 兼容）

---

## 技术栈

| 层次 | 技术 |
|------|------|
| 后端语言 | Python 3.12+ |
| API 服务器 | FastAPI + uvicorn |
| LLM | Anthropic Claude（Sonnet 4.6 / Haiku 4.5） |
| 数据库 | PostgreSQL 16 + asyncpg |
| ORM | SQLAlchemy 2.0（async） |
| 飞书 SDK | lark-oapi（WebSocket 长连接） |
| 调度器 | APScheduler |
| 容器 | Docker（Forager 流水线） |
| 配置 | Pydantic Settings + YAML |
| 日志 | structlog |
| 包管理器 | uv |
| 前端 | Next.js 16 + React 19 + TypeScript |
| UI 样式 | Tailwind CSS v4 |
| 服务端状态 | TanStack Query v5 |
| 图表 | ECharts 6 |
| 前端测试 | Vitest + Testing Library |

---

## 快速开始

完整设置指南（含故障排查）参见 **[docs/getting-started.md](docs/getting-started.md)**。

### 前置要求

- Python 3.12+、Node.js 18+
- [uv](https://docs.astral.sh/uv/)（`pip install uv`）
- Docker（PostgreSQL + Forager 流水线）
- （可选）[飞书开放平台](https://open.feishu.cn)应用 — 仅 Bot 消息功能需要

### 1. 克隆并配置

```bash
git clone https://github.com/your-org/openhive.git
cd openhive
cp .env.example .env   # 然后编辑填入实际值
```

`.env` 关键变量：

```dotenv
DATABASE_URL=postgresql+asyncpg://hive:password@localhost:5432/hive
ANTHROPIC_API_KEY=sk-ant-...
DASHBOARD_SESSION_SECRET=生产环境请修改此值

# 管理员账号（首次启动时自动创建）
HIVE_ADMIN_USERNAME=admin
HIVE_ADMIN_PASSWORD=请修改此密码

# 飞书（可选 — 仅 Bot 消息功能需要）
FEISHU_APP_ID=cli_xxx
FEISHU_APP_SECRET=xxx
FEISHU_VERIFICATION_TOKEN=xxx
FEISHU_ENCRYPT_KEY=xxx
```

### 2. 启动 PostgreSQL

```bash
docker compose up -d postgres
```

### 3. 安装依赖并迁移数据库

```bash
cd server && uv sync --all-extras && uv run alembic upgrade head
```

### 4. 运行后端

```bash
make run        # http://localhost:8080
curl http://localhost:8080/healthz   # {"status":"ok"}
```

### 5. 运行仪表盘

```bash
cd web && npm install && npm run dev   # http://localhost:3000
```

仪表盘的 API 请求通过 Next.js rewrites 代理到 `:8080`，开发环境无需配置 CORS。

### 6. 登录仪表盘

打开 `http://localhost:3000`，会自动跳转到登录页面。
使用 `.env` 中设置的管理员凭证（`HIVE_ADMIN_USERNAME` / `HIVE_ADMIN_PASSWORD`）登录。

登录后，进入 **Admin** 页面可创建 PM 用户账号（用户名 + 密码）。

### 7. 运行测试

```bash
make test          # 335 个后端单元测试（无需启动服务器）
cd web && npm test # 41 个前端组件测试
make test-e2e      # API 冒烟测试（需先执行 make run）
```

---

## 项目结构

```
openhive/
├── server/
│   ├── hive/
│   │   ├── main.py               # FastAPI 入口点（uvicorn hive.main:app）
│   │   ├── config.py             # Pydantic Settings
│   │   ├── errors.py             # 类型化异常层次结构
│   │   ├── agent/                # 统一智能体运行时
│   │   │   ├── runtime.py        # HiveAgent — 单一智能体循环
│   │   │   ├── config.py         # AgentConfig + 工厂函数
│   │   │   ├── memory.py         # 分层记忆，LLM 压缩
│   │   │   ├── context.py        # 上下文窗口管理器
│   │   │   ├── llm.py            # LLMClient
│   │   │   ├── providers/        # Anthropic + OpenAI 兼容提供商
│   │   │   └── tools/            # ToolRegistry + Keeper/Scout 工具
│   │   ├── gateway/              # 平台网关（无 LLM）
│   │   │   ├── feishu.py         # FeishuClient（lark-oapi SDK）— 发送文本 + 卡片
│   │   │   ├── feishu_ws.py      # WebSocket 长连接事件分发器
│   │   │   ├── feishu_cards.py   # 互动卡片构建器（预警、日报、审批）
│   │   │   ├── card_handlers.py  # 卡片按钮动作处理器
│   │   │   ├── password.py       # scrypt 密码哈希 + 验证
│   │   │   ├── middleware.py     # 仪表盘 session token 编解码 + FastAPI 依赖
│   │   │   ├── router.py         # 消息路由
│   │   │   ├── bot.py            # GatewayBot（项目创建，无 LLM）
│   │   │   ├── auth.py           # AuthChecker（白名单 + 邀请码）
│   │   │   ├── scheduler.py      # 配置驱动 cron 调度器
│   │   │   ├── credential_proxy.py
│   │   │   └── api/              # 仪表盘 REST API
│   │   │       ├── projects.py   # GET /api/projects/{id}、metrics、changes、feedback
│   │   │       ├── admin.py      # GET/POST /api/admin/users、invite-codes
│   │   │       └── auth.py       # POST /api/auth/login、GET /api/auth/me、POST /api/auth/logout
│   │   ├── pool/                 # 智能体生命周期管理
│   │   ├── plugins/              # 业务特定扩展
│   │   ├── skills/               # Skill 执行引擎
│   │   ├── forager/              # 流水线引擎
│   │   ├── security/             # 内容包装 + 凭证解析
│   │   └── db/                   # ScopedDB + SQLAlchemy 模型 + Alembic
│   ├── skills/                   # Skill 库（子进程脚本）
│   │   ├── core/                 # pre-processor、router、post-processor
│   │   ├── classifiers/          # intent-classifier-hybrid
│   │   ├── detectors/            # feedback-detector-sentiment
│   │   ├── handlers/             # data-query-basic
│   │   └── pipeline-skills/      # sentiment-classifier、alert-sender-feishu、report-generator-daily
│   ├── projects/                 # 运行时项目数据（除配置模板外 gitignore）
│   └── tests/                    # 335 个单元测试（pytest + pytest-asyncio）
├── web/
│   └── src/
│       ├── app/
│       │   ├── login/            # 用户名/密码登录页
│       │   ├── projects/         # 项目总览 + 详情页
│       │   ├── audit/            # 审计日志页，含 diff 查看器和筛选器
│       │   └── admin/            # 用户 + 邀请码管理
│       ├── components/
│       │   ├── navbar.tsx        # 客户端导航栏，含用户菜单 + 退出登录
│       │   ├── project-card.tsx  # 项目摘要卡片
│       │   ├── agent-status.tsx  # 智能体状态徽章 + 卡片
│       │   ├── trend-chart.tsx   # ECharts 折线图 + 时间范围选择器
│       │   ├── change-diff.tsx   # 可展开的内联 diff 查看器
│       │   └── pagination.tsx    # 通用分页组件
│       ├── lib/
│       │   ├── api.ts            # 类型化 API 客户端（projectsApi、adminApi、authApi）
│       │   ├── auth-context.tsx  # AuthProvider + useAuth() hook
│       │   └── providers.tsx     # TanStack QueryClientProvider + AuthProvider
│       ├── middleware.ts         # Next.js 中间件（鉴权重定向）
│       └── types/
│           └── api.ts            # TypeScript API 类型（与 packages/shared/ 同步）
├── packages/
│   └── shared/
│       ├── api_types.py          # Pydantic 模型 — API 契约的唯一来源
│       └── api_types.ts          # TypeScript 类型（与 api_types.py 手动同步）
├── docs/
│   ├── getting-started.md        # 完整设置指南（含故障排查）
│   └── e2e-test-checklist.md     # 手动端到端流水线检查单
├── docker-compose.yml
├── Dockerfile.gateway
├── Makefile
└── .env.example
```

---

## 工作原理

### PM 入驻

```
管理员在仪表盘（/admin）创建 PM 账号
   ↓
PM 使用用户名/密码登录仪表盘
   ↓
PM 打开飞书 → 向 Hive Bot 发送消息
   ↓
AuthChecker：PM 的飞书 ID 是否绑定了平台用户？
   否  → "请输入邀请码"
   是 ↓
GatewayBot：PM 有项目吗？
   否  → 多轮创建流程（名称 → 关键词 → 确认）
   是 → 路由到 Keeper
   ↓
Keeper 初始化 → 向 PM 发送介绍私信
```

### 群聊消息流程

```
群消息到达
   ↓ pre-processor（规范化，去除 @提及）
   ↓ intent-classifier-hybrid（规则 → LLM 兜底）
   ↓ router（根据意图选择处理器）
   ↓ handler（data-query-basic 或 feedback-detector-sentiment）
   ↓ post-processor（格式化回复）
   → Scout 向群发送回复
```

### 反馈闭环

```
Scout.write_feedback() → feedback_queue 表
   ↓（cron：每天 18:00）
Keeper 唤醒 → query_data（未处理反馈）
   ↓
SentimentEvolutionPlugin.on_feedback_event()
   → ChangeProposal 列表（漏判率、误判率、高严重性）
   ↓
Keeper 向 PM 发送审批卡片 → PM 在飞书中点击批准/拒绝
   ↓ WebSocket card_action 事件 → handle_change_approval()
```

---

## 编写自定义 Skill

每个 Skill 是一个通过 stdin/stdout 通信的独立 Python 脚本：

```python
# skills/my-skill/scripts/run.py
import json, sys

def main():
    data = json.loads(sys.stdin.read())
    # data: {"message": str, "context": dict, "config": dict, "stage_results": dict}
    result = {"reply": f"已处理：{data['message']}", "error": None}
    print(json.dumps(result))

if __name__ == "__main__":
    main()
```

在旁边添加 `SKILL.md`：

```yaml
---
name: my-skill
version: 1.0.0
description: 我的自定义 skill
skill_type: handler
trigger_intent: "query"
compatible_group_types:
  - internal
  - client
---
```

通过 Keeper 安装：
> PM："将 my-skill 安装到内部群"
> Keeper：Skill 'my-skill' 已安装到群 oc_xxx。

---

## 编写自定义 Plugin

```python
from hive.plugins.base import EvolutionPlugin, ChangeProposal

class MyEvolutionPlugin(EvolutionPlugin):
    async def on_feedback_event(self, project_id, feedbacks):
        return [ChangeProposal(
            change_type="config_update",
            description="调整阈值",
            diff_content="threshold: 0.7 → 0.65",
            risk_level="low",
            auto_apply=False,
        )]

    async def run_shadow_test(self, project_id, proposal):
        return {"passed": True, "report": "看起来不错。"}
```

---

## 配置参考

### 环境变量（`.env`）

| 变量 | 描述 | 默认值 |
|------|------|--------|
| `DATABASE_URL` | PostgreSQL async URL | `postgresql+asyncpg://hive:password@localhost:5432/hive` |
| `ANTHROPIC_API_KEY` | Anthropic API 密钥 | — |
| `DASHBOARD_SESSION_SECRET` | 仪表盘 session token 的 HMAC 签名密钥 | `change-me-in-production` |
| `HIVE_ADMIN_USERNAME` | 引导管理员用户名 | `admin` |
| `HIVE_ADMIN_PASSWORD` | 引导管理员密码（自动创建时必填） | — |
| `HIVE_ADMIN_FEISHU_USER_ID` | 管理员飞书用户 ID（可选，用于 Bot 绑定） | — |
| `HIVE_WORKSPACE` | 项目数据目录 | `/data/hive` |
| `HIVE_MAX_ACTIVE_AGENTS` | 最大并发智能体数 | `20` |
| `FEISHU_APP_ID` | 飞书应用 ID（可选 — 仅 Bot 消息需要） | — |
| `FEISHU_APP_SECRET` | 飞书应用密钥 | — |
| `FEISHU_VERIFICATION_TOKEN` | 飞书验证 token | — |
| `FEISHU_ENCRYPT_KEY` | 飞书加密密钥（用于 WebSocket 事件订阅） | — |

### 项目配置（`projects/{id}/config.yaml`）

```yaml
project:
  id: my_project
  name: "我的项目"
  status: active

pm_user_id: "alice"

keeper_identity:
  name: "小蜂"
  vibe: "专业、简洁、数据驱动"

schedules:
  heartbeat:
    cron: "0 * * * *"
    prompt_file: HEARTBEAT.md     # PM 可编辑清单
  process_feedback:
    cron: "0 18 * * *"
    prompt: "处理反馈队列。"
  pipeline:
    cron: "0 * * * *"
    run_forager: true
    prompt: "检查流水线结果。"
```

---

## Make 命令

```bash
make run          # 启动后端（热重载，:8080）
make dev-web      # 启动仪表盘开发服务器（:3000）
make test         # 后端单元测试（无需启动服务器）
make test-e2e     # API 冒烟测试（需先执行 make run）
make lint         # ruff（后端）+ eslint（前端）
make format       # ruff format
make migrate      # alembic upgrade head
make db           # 通过 docker compose 启动 PostgreSQL
make db-stop      # 停止 PostgreSQL
make install      # uv sync --all-extras + npm install
make build-web    # 仪表盘生产构建
```

---

## 路线图

| 阶段 | 状态 | 描述 |
|------|------|------|
| Week 1 | 完成 | 核心运行时、Gateway、DB、Security |
| Week 2 | 完成 | Keeper 工具、Scheduler、Plugins |
| Week 3 | 完成 | Scout 工具、Skill 引擎、6 个 skills |
| Week 4 | 完成 | Forager 流水线、反馈闭环 |
| Week 5 | 完成 | Web 仪表盘 — 项目总览、趋势图、管理面板 |
| Week 6 | 完成 | 飞书互动卡片、审计日志、端到端测试套件 |
| Phase 2 | 计划中 | Queen 智能体、向量记忆、K8s 部署 |

---

## 贡献

参见 [CONTRIBUTING.md](CONTRIBUTING.md)。

所有代码、注释、提交消息和文档必须使用英文。
发送到飞书的用户可见消息（运行时）可以使用中文。

---

## 许可证

MIT — 参见 [LICENSE](LICENSE)。
