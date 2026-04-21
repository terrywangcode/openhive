# OpenHive

[![CI](https://github.com/TerryWongCode/openhive/actions/workflows/ci.yml/badge.svg)](https://github.com/TerryWongCode/openhive/actions/workflows/ci.yml)

[English](README.md) | 简体中文

**一个面向受治理 Agent 系统的开源控制平面。**

OpenHive 帮助团队在生产环境中创建、运行并治理 Agent 系统。每个项目由一个
**Keeper** Agent 管理，**Scout** 助手运行在群聊中，**Pipeline** 任务则在后台执
行定时工作流。

平台运行时本身与业务场景无关：系统行为来自模板、技能、插件、能力包与策略，
而不是写死在核心代码中的垂直业务逻辑。OpenHive 的设计重点是安全执行、审批边
界、可审计性、可信扩展，以及面向多 Agent 场景的控制平面式运营能力。

当前仓库提供的是一个自托管的平台预览版，内含一个打包好的通用 starter 模板和
基线 Feishu 集成。但这个预览形态只是通用平台上的一个落地工作负载。更长期的
产品方向还包括：

- **内部安全 Agent** — 编程、研究、文档与内部运营
- **研究与监控工作流** — 周期性分析、告警与报告
- **面向客户与运营的 Agent 编队** — 在同一个控制平面下管理多类相关 Agent

当前的 `0.9.x External Preview` 目标是一个**自托管平台预览版**：单仓库、单数
据库、单仪表盘，并提供基于源码的本地安装路径，让你从 clone 到登录再到创建第
一个项目，无需额外基础设施。Feishu 目前只是默认的消息集成基线，而不是产品定
义本身。

当前支持的预览安装模式是 **`preview_local`**：

- PostgreSQL 通过 `docker compose` 运行
- 后端通过 `uv` 从源码运行
- 仪表盘通过 `npm` 从源码运行

安装模式矩阵以及未来安装器流程的归属边界，见
[`docs/installation-modes.md`](docs/installation-modes.md)。

---

## 核心概念

```
Hive（平台网关）
 ├── Keeper   — 每个项目一个，项目的 PM Agent（Claude Sonnet）
 ├── Scout    — 每个群聊一个，群助手（Claude Haiku）
 └── Pipeline — 用于分类 / 告警 / 报告等工作流的后台任务
```

| 名称 | 角色 |
|------|------|
| **Hive** | 平台网关 —— 路由消息、管理凭证、运行调度器 |
| **Keeper** | 项目管理 Agent；创建 Scout、部署 pipeline 任务、处理反馈 |
| **Scout** | 群聊助手；查询数据、收集反馈、运行 Skills |
| **Pipeline** | 后台执行通道，负责定时分析、告警、报告及其他自动化任务 |
| **Skill** | 无状态能力单元，以子进程方式执行（stdin/stdout JSON） |
| **Plugin** | 为平台增加能力的扩展，例如连接器、策略包或部署目标 |

---

## 架构

```
┌──────────────────── Hive Gateway（常驻，无 LLM）─────────────────────────┐
│  飞书 WebSocket（lark-oapi SDK） → 消息路由 → 授权检查                   │
│  Gateway Bot（项目创建，无 LLM）                                         │
│  仪表盘鉴权（用户名/密码） · 凭证代理 · APScheduler                      │
└──────────────────────────┬──────────────────────────────────────────────┘
                           │  按需唤醒
              ┌────────────┼────────────┐
              ▼            ▼            ▼
        HiveAgent      HiveAgent    HiveAgent     ← 统一运行时
        Keeper         Scout        Scout         ← 通过配置区分角色
        (Sonnet)       (Haiku)      (Haiku)

              ↕ stdout/stdin JSON 子进程
        ┌─────────────────────────────────────┐
        │  Skills / Pipeline-Skills           │
        │  预处理器 → 分类器 →                │
        │  路由器 → 处理器 → 后处理器         │
        └─────────────────────────────────────┘

┌──────────────────── Web 仪表盘（Next.js）──────────────────────────────────┐
│  /projects      — 总览、keeper 状态、待处理工作项数量                     │
│  /projects/[id] — 详情：agents、趋势图、scouts、变更、工作项              │
│  /audit         — 完整变更历史与内联 diff 查看器                          │
│  /admin         — 用户管理、邀请码                                        │
└─────────────────────────────────────────────────────────────────────────┘
```

**核心设计原则：**

- **一套运行时，N 套配置** —— `HiveAgent` 是唯一的 Agent 类；Keeper / Scout / Queen 只是不同配置的实例。
- **Scope 隔离** —— 所有数据库操作都通过 `ScopedDB`，自动强制执行 `project_id` / `group_id` 边界。
- **Skills 是子进程** —— 每个 Skill 作为沙箱 Python 脚本运行；无直接数据库访问、无共享状态。
- **Gateway 无 LLM** —— 平台入口点只做规则匹配；路由过程不消耗 LLM token。
- **密钥由 Gateway 统一管理** —— OpenHive 已经集中处理 secret 解析、加密频道存储，以及基于 relay 的 sandbox 模型访问；但当前进程内 `LocalAgentPool` 路径还没有完全实现“仅 Gateway 持有 Agent LLM 密钥”的最终边界。
- **治理优先于扩张** —— 审批、审计、发布、回滚与可信扩展，比单纯增加 Agent 数量更重要。

---

## 特性

- **统一 Agent 循环** —— 单个 `HiveAgent` 类通过 `AgentConfig` 注入处理全部角色
- **Feishu（Lark）集成** —— 官方 `lark-oapi` SDK，WebSocket 长连接，支持私聊与群聊
- **交互式卡片通知** —— 包括审批卡片，以及由插件拥有的业务操作卡片
- **卡片动作处理** —— PM 可直接在 Feishu 中点击“已处理 / 批准 / 拒绝”
- **多 Feishu Channel 支持** —— 每个项目可配置多个 Feishu app，并指定一个 Keeper 私聊通道
- **模板驱动项目创建** —— `GatewayBot` 提供预置模板（例如 Starter Workspace）；PM 可以按编号选择或切换为 Custom；`GET /api/templates` 也向仪表盘暴露同一份模板列表
- **多轮项目创建** —— `GatewayBot` 在无 LLM 的前提下引导 PM 完成 模板 → 名称 → 关键词 → 确认 流程
- **邀请码准入** —— 白名单 + 一次性邀请码用于 PM 入驻
- **分层记忆** —— MEMORY.md + 角色文件 + 带时间衰减的日期日志 + GLOBAL.md 预算系统
- **记忆压缩** —— 基于 LLM 的 MEMORY.md 压缩，带自动备份 / 恢复
- **工具透明化** —— Keeper 的关键操作在执行前后都会通知 PM
- **配置驱动调度器** —— cron 调度定义在 `config.yaml` 中；`HEARTBEAT.md` 可由 PM 直接编辑而不改代码
- **Skill 流水线** —— 串行子进程执行，支持 `stage_results` 传递和超时保护
- **反馈闭环** —— Scout 写入 `feedback_queue` → Keeper 分析 → `ChangeProposal` → PM 通过卡片审批
- **Skill 版本隔离** —— 每个项目独立锁定 Skill 版本；升级为显式选择，不会被动打断运行
- **Prompt 影子测试** —— Pipeline 并行运行生产与 shadow prompt，比较输出差异，并把结果存到仪表盘供 PM 审核
- **软删除** —— 项目、群组和 Agent 通过 `deleted_at` 逻辑删除，而不是物理删除，保留审计轨迹
- **限流** —— Gateway 与 Dashboard API 具备按用户的滑动窗口限流
- **Docker pipeline runtime** —— pipeline-skills 以 Docker 容器方式运行，支持重启前 drain
- **Web 仪表盘** —— Next.js 应用，包含项目总览、趋势图（ECharts）、带 diff 查看器的审计日志、管理面板和 prompt-test review
- **仪表盘鉴权** —— 用户名 / 密码登录，密码使用 scrypt 哈希，session 使用 HMAC 签名，管理员可从环境变量自举
- **多 LLM 提供商** —— Anthropic Claude、OpenAI、DeepSeek、Qwen、Ollama（OpenAI-compatible）

---

## 预览版范围

- **支持路径** —— `preview_local`：本地 Docker PostgreSQL + 源码运行后端与仪表盘
- **核心运维流程** —— 登录 Dashboard，创建项目，查看 sessions / runs / traces，管理 channels 和 Scouts
- **可选集成** —— 当提供 app 凭证时，可启用 Feishu Bot 消息与 channel 绑定
- **实验性运行面** —— 受治理的 workspace-task sandbox 已经存在于后端和 K8s 基线中，你也可以通过 `make run-sandbox` 在本地运行 `http://127.0.0.1:8091`；但它目前仍是实验性的运维流程，而不是预览版默认要求
- **当前信任边界限制** —— `preview_local` 仍然通过进程内 `LocalAgentPool` 运行 Keeper 和 Scout，因此“供应商密钥仅驻留在 Gateway”的边界目前只在 relay-backed sandbox 路径上完全成立，默认的进程内 Agent 路径尚未完全达到该目标
- **明确延后项** —— 完整 hardened 的 sandbox 产品化、超出当前 `codex` 路径的 provider-neutral sandbox backend、多 IM 扩展，以及 v2 容器编排工作

发布门槛与显式延后项见
**[`docs/preview-release-checklist.md`](docs/preview-release-checklist.md)**。
当前预览路径与未来打包型 `docker_quickstart` 的差异见
**[`docs/installation-modes.md`](docs/installation-modes.md)**。

---

## 技术栈

| 层次 | 技术 |
|------|------|
| 后端语言 | Python 3.12+ |
| API 服务器 | FastAPI + uvicorn |
| LLM | Anthropic Claude（Sonnet 4.6 / Haiku 4.5） |
| 数据库 | PostgreSQL 16 + asyncpg |
| ORM | SQLAlchemy 2.0（async） |
| Feishu SDK | lark-oapi（WebSocket 长连接） |
| 调度器 | APScheduler |
| 容器 | Docker（pipelines） |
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

完整安装指南与故障排查见
**[docs/getting-started.md](docs/getting-started.md)**。
该文档描述的是受支持的 `preview_local` 路径，而不是打包式的
`docker_quickstart`。
未来由安装器托管的 `.env` 边界规划见
**[`docs/env-ownership.md`](docs/env-ownership.md)**。

### 前置要求

- Python 3.12+、Node.js 18+
- [uv](https://docs.astral.sh/uv/)（`pip install uv`）
- Docker（用于 pgvector-backed PostgreSQL 与 pipelines）
- （可选）一个 [Feishu Open Platform](https://open.feishu.cn) 应用 —— 仅在需要 Bot 消息时使用

### 1. 克隆并初始化

```bash
git clone https://github.com/your-org/openhive.git
cd openhive
cd server
uv sync --all-extras
uv run openhive setup
```

`openhive setup` 现在是推荐的 preview-local 入口。它会创建托管的
`.env`、写入 `.openhive/install-state.json`、启动本地 Docker PostgreSQL、
执行迁移，并打印后续启动后端 / 仪表盘所需命令。

当前 `preview_local` 流程固定使用本地端口：`5432`（PostgreSQL）、
`8080`（API）、`3000`（dashboard dev server）；自定义端口标志暂时不属于受支持的安装契约。

安装器 CLI 的语言解析优先级为：

1. `--lang`
2. `.openhive/install-state.json` 中持久化的安装偏好
3. `OPENHIVE_LANG`
4. 系统 locale
5. 英文兜底

初始化完成后：

```bash
cd ..
make run
cd web
npm install
npm run dev
```

只读的安装器辅助命令：

```bash
cd server
uv run openhive status
uv run openhive doctor
```

面向已有 `preview_local` 安装的生命周期命令：

```bash
cd server
uv run openhive update --yes
uv run openhive uninstall --yes
uv run openhive purge --confirm "PURGE OPENHIVE"
```

- `openhive update` 会保留 operator 自己管理的仓库文件、刷新安装器元数据，并在未显式传入 `--skip-migrate` 时执行待处理迁移
- `openhive uninstall` 会停止受管理的 preview-local 服务，并将安装标记为 inactive，同时保留项目数据和配置备份
- `openhive purge` 是破坏性路径；它会在完成 typed confirmation 后，仅删除受管理的本地 preview-local 资源，不会触碰外部 PostgreSQL 资源
- 对尚未实现运行时归属模型的 deferred install modes，这些生命周期命令会 fail closed

### 1A. 手动贡献者回退路径

```bash
cp .env.example .env   # 然后按需填写实际值
```

未来安装器流程应只管理文档中明确属于 OpenHive 的那部分配置，同时保留与 OpenHive 无关的 operator 自有 key；详见
[`docs/env-ownership.md`](docs/env-ownership.md)。

### 2. 手动启动 PostgreSQL

```bash
docker compose up -d postgres
```

仓库自带的 `docker-compose.yml` 使用 `pgvector/pgvector:pg16`，因此本地数据库支持混合记忆检索所需的 `vector` 扩展。

### 3. 手动安装依赖并迁移

```bash
cd server
uv sync --all-extras
uv run alembic upgrade head
```

### 4. 运行后端

```bash
make run        # 启动 http://localhost:8080
curl http://localhost:8080/healthz   # {"status":"ok"}
```

### 5. 可选：运行 sandbox

如果你想在本地体验 Keeper 驱动的 dev-task 工作流，请在第二个终端里启动 sandbox：

```bash
make run-sandbox   # 启动 http://localhost:8091
curl http://localhost:8091/healthz   # {"status":"ok","role":"sandbox"}
```

这条 sandbox 路径今天已经可用，但在 `preview_local` 中仍属于实验性的运维流程，而不是预览版默认要求。

### 6. 运行 Dashboard

```bash
cd web && npm install && npm run dev   # http://localhost:3000
```

API 请求通过 Next.js rewrites 代理到 `:8080`，并且生产构建不会依赖远程字体拉取。

### 7. 登录 Dashboard

打开 `http://localhost:3000`，系统会自动跳转到登录页。
使用 `.env` 中设置的管理员凭证（`HIVE_ADMIN_USERNAME` / `HIVE_ADMIN_PASSWORD`）登录。

登录后，进入 **Admin** 页面即可创建 PM 用户账号（用户名 + 密码）。

### 8. 创建第一个项目

在 Dashboard 中打开 **Projects**，点击 **New Project**。

- 选择模板
- 设置项目名称和关键词
- 保存项目，并确认它出现在列表中

如果你还希望接入实时 Feishu 路由，请在核心 Dashboard 流程跑通后，前往项目 **Settings** 页面添加 Feishu channel。

### 9. 运行测试

```bash
make test          # 后端单元测试（无需启动服务器）
cd web && npm test # 前端组件测试
make test-e2e      # API 冒烟测试（需要活着的后端服务）
```

---

## 项目结构

仓库目录地图现在统一放在
**[docs/project-layout.md](docs/project-layout.md)**。

当你需要快速了解这些目录层级时，请使用它：

- `server/hive/` 下的后端运行时与 Gateway 代码
- `web/src/` 下的 Dashboard 页面与组件
- `packages/shared/` 下的共享 API 契约
- `docs/` 下的公开文档；维护者私有说明与知识库位于当前公开仓库之外的 companion repo 中

---

## 工作原理

### PM 入驻

```
管理员在 Dashboard (/admin) 创建 PM 账号
   ↓
PM 使用用户名 / 密码登录 Dashboard
   ↓
PM 打开 Feishu → 向 Hive Bot 发送消息
   ↓
AuthChecker：PM 的 Feishu ID 是否已绑定平台用户？
   否  → “请输入邀请码”
   是 ↓
GatewayBot：PM 是否已经有项目？
   否  → 多轮创建流程（模板 → 名称 → 关键词 → 确认）
   是 → 路由到 Keeper
   ↓
Keeper 初始化 → 向 PM 发送介绍私信
```

### 群聊消息流

```
群消息到达
   ↓ pre-processor（标准化，去除 @mentions）
   ↓ intent-classifier-hybrid（规则 → LLM 兜底）
   ↓ router（按意图选择 handler）
   ↓ handler（从已安装 skill 的能力中解析得到）
   ↓ post-processor（格式化回复）
   → Scout 向群发送回复
```

### 反馈闭环

```
Scout.write_feedback() → feedback_queue 表
   ↓（cron：每天 18:00）
Keeper 唤醒 → query_data（未处理反馈）
   ↓
已配置的 evolution plugin 处理反馈事件
   → ChangeProposal 列表（项目范围内的调整）
   ↓
Keeper 向 PM 发送审批卡片 → PM 在 Feishu 中点击 Approve / Reject
   ↓ WebSocket card_action 事件 → handle_change_approval()
```

---

## 编写自定义 Skill

每个 Skill 都是一个通过 stdin/stdout 通信的独立 Python 脚本：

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

然后在旁边添加一个 `SKILL.md`：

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
> PM：“把 my-skill 安装到 internal group”
> Keeper：Skill `my-skill` 已安装到群 `oc_xxx`。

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
        return {"passed": True, "report": "Looks good."}
```

---

## 配置参考

### 环境变量（`.env`）

| 变量 | 描述 | 默认值 |
|------|------|--------|
| `DATABASE_URL` | PostgreSQL 异步连接 URL | `postgresql+asyncpg://hive:password@localhost:5432/hive` |
| `DB_PASSWORD` | 本地 PostgreSQL 容器使用的密码（供 `docker compose` 使用） | `password` |
| `ANTHROPIC_API_KEY` | Anthropic API key | — |
| `DASHBOARD_SESSION_SECRET` | Dashboard session token 的 HMAC key | `change-me-in-production` |
| `HIVE_ADMIN_USERNAME` | 初始管理员用户名 | `admin` |
| `HIVE_ADMIN_PASSWORD` | 初始管理员密码（自动创建时必填） | — |
| `HIVE_ADMIN_FEISHU_USER_ID` | 可选的管理员 Feishu ID，用于 bot 绑定 | — |
| `HIVE_WORKSPACE` | 项目数据根目录（源码运行默认是 `server`，compose gateway 中为 `/data`） | `server` |
| `HIVE_SANDBOX_URL` | Keeper dev-task 工作流使用的可选本地 sandbox API 地址 | `http://127.0.0.1:8091` |
| `HIVE_INTERNAL_SECRET` | preview-local relay 与 sandbox 流程使用的内部共享 secret | — |
| `HIVE_MAX_ACTIVE_AGENTS` | 最大并发 Agent 数量 | `20` |
| `FEISHU_APP_ID` | Feishu app ID（可选 —— 用于 bot 消息） | — |
| `FEISHU_APP_SECRET` | Feishu app secret | — |
| `FEISHU_VERIFICATION_TOKEN` | Feishu verification token | — |
| `FEISHU_ENCRYPT_KEY` | Feishu encrypt key（用于 WebSocket 事件订阅） | — |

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
    run_pipeline: true
    prompt: "检查 pipeline 结果。"
```

`pm_user_id` 是 PM 在平台中的用户名。用于 Keeper pairing 的 Feishu 账户会单独存放在 `project_pm_bindings.feishu_user_id` 中。

---

## Make Targets

```bash
make run          # 启动后端（热重载，:8080）
make dev-web      # 启动 Dashboard 开发服务器（:3000）
make test         # 后端单元测试（无需启动服务器）
make test-e2e     # API 冒烟测试（需要活着的后端）
make lint         # ruff（后端）+ eslint（前端）
make format       # ruff format
make migrate      # alembic upgrade head
make db           # 通过 docker compose 启动 pgvector-backed PostgreSQL
make db-stop      # 停止 PostgreSQL
make install      # uv sync --all-extras + npm install
make build-web    # Dashboard 生产构建
```

---

## 路线图

| 阶段 | 状态 | 描述 |
|------|------|------|
| Week 1–4 | 完成 | 核心运行时、Gateway、DB、Security、Keeper / Scout tools、pipeline |
| Week 5–6 | 完成 | Web Dashboard、Feishu 交互卡片、审计日志、e2e 测试套件 |
| W14 | 完成 | 多 Feishu Channel 支持、Dashboard channel 配置 UI |
| W15 | 完成 | 软删除、限流、Dashboard auth 加固 |
| W16 | 完成 | Prompt shadow testing（Pipeline + Dashboard review） |
| W17 | 完成 | Scout 管理 UI、channel-scout 关联 |
| W18 | 完成 | Queen heartbeat、平台健康检查端点 |
| W19 | 完成 | 多语言注入检测、记忆脱敏 |
| W20 | 完成 | Skill 版本隔离、Dashboard 中的 prompt shadow test 审核 |
| W21 | 完成 | 项目模板机制 —— 5 分钟 onboarding（#50），lint clean |
| v2.0 | 进行中 | Queen agent、K8s NetworkPolicy，以及在已落地 OPA policy runtime 和 PgVector hybrid memory search 之后的后续平台工作 |

---

## 贡献

参见 [CONTRIBUTING.md](CONTRIBUTING.md)。

对于已发布版本的维护和热修复，还请参见
[docs/release-workflow.md](docs/release-workflow.md)。

所有代码、注释、提交消息和文档必须使用英文。
运行时发送到 Feishu 的用户可见消息可以使用中文。

---

## 许可证

MIT —— 见 [LICENSE](LICENSE)。
