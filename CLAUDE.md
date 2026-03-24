# OpenHive — Development Constraints

## Project Overview
OpenHive is a general-purpose business Agent platform. The core runtime is
scenario-agnostic; all business logic is pluggable via Plugin/Skill extensions.
Sentiment monitoring is the first use case.

## Monorepo Layout
- `server/` — Python backend (FastAPI + HiveAgent runtime)
- `web/` — Next.js frontend (Dashboard, starts Week 5)
- `packages/shared/` — Shared API type definitions
- `docs/` — Public technical docs (English)
- `internal-docs/` — Internal design docs (Chinese, not in git)

Week 1–4: focus on `server/`. Week 5+: start `web/`.

## Required Reading (priority order)
1. `internal-docs/architecture.md` — Architecture, naming, scope isolation (THE authoritative spec, part 1)
2. `internal-docs/module-specs.md` — Module specs and interface definitions (part 2)
3. `internal-docs/dev-plan.md` — Week by Week plan, testing, constraints (part 3)
4. `internal-docs/config-security-deploy.md` — Config, security, deployment (part 4)
5. `internal-docs/agent-loop-design.md` — Agent loop implementation details
6. `internal-docs/requirements-background.md` — Business context and pain points
7. `internal-docs/iteration-roadmap.md` — Post-MVP iteration plan (v1.1 → v2.0 → v3.0)
8. `internal-docs/ui-ux-design.md` — Feishu interaction spec, Dashboard design (read at Week 5)
9. `internal-docs/scaffold-design.md` — Scaffold design reference

## Language Rules

### Code & Repo (MUST be English)
- All code comments, docstrings, variable names — English
- All CLAUDE.md, AGENTS.md, SKILL.md — English
- All commit messages — English (`feat(agent): add unified runtime`)
- All README, CONTRIBUTING, docs/ — English (with zh-CN translations)
- All log messages — English (`logger.info("agent.heartbeat", ...)`)
- All PR titles, issue titles, branch names — English

### Internal Docs (Chinese OK)
- `internal-docs/` — Chinese design documents (not committed to git)
- Internal Feishu/wiki discussions — Chinese
- User-facing Feishu bot messages (Gateway Bot, Keeper, Scout) — Chinese
  (these are runtime messages for Chinese users, not code)

---

## Core Philosophy

- **Correctness over cleverness.** Explicit and readable beats concise and opaque.
- **Fail loudly.** Raise exceptions early. Never silently swallow errors or return `None` to signal failure.
- **Illegal states must be unrepresentable.** Use types and validators to make invalid data structurally impossible.
- **Minimize surface area.** Only build what the current task requires. No speculative abstractions, no future-proofing.
- **The API contract is sacred.** A breaking change to `packages/shared/` requires updating both server and web in the same PR.

---

## Architecture Red Lines (non-negotiable)

### 1. Unified Agent Runtime
- `HiveAgent` is the ONLY agent class. Keeper/Scout/Queen are all instances of it.
- Differences are injected via `AgentConfig` (system_prompt / memory / tools / llm / skills).
- **NEVER** create separate agent classes or agent loops for Keeper or Scout.

### 2. Scope Isolation
- ALL database operations MUST go through `ScopedDB`, which auto-injects project_id/group_id filters.
- **NEVER** write raw SQL without scope filtering.
- `AgentScope` is set at agent creation time and is immutable at runtime.

### 3. Core Has No Business Logic
- Code under `hive/` (Core) MUST NOT reference any business terms (sentiment, false_alarm, brake, etc.).
- Test: "Would this logic still apply in an e-commerce scenario?" Yes → Core. No → Plugin or Skill.
- `ExternalContentWrapper.wrap()` receives `task_description` from the caller (Skill/Plugin). Core never hardcodes it.

### 4. Secret Safety
- Real secrets exist ONLY in Gateway process memory.
- `config.yaml` stores only placeholders: `${ENV_VAR_NAME}`.
- Agents obtain credentials via `CredentialProxy`, never hold API keys directly.
- **NEVER** write secrets to logs, LLM prompts, or git commits.

### 5. AgentPool Abstraction
- All agent lifecycle operations go through the `AgentPool` abstract interface.
- MVP uses `LocalAgentPool`, but code MUST NOT depend on `LocalAgentPool` directly.
  Upper-layer code only uses the `AgentPool` type.

### 6. Gateway Bot is LLM-Free
- `gateway/bot.py` uses rule matching + template replies only.
- **NEVER** call LLM APIs in the Gateway Bot.

### 7. Authorization Check
- All private messages must pass through `AuthChecker` first.
- Unauthorized user messages MUST NOT reach any Agent or Gateway Bot create flow.

---

## Coding Standards

### Python (server/)

**Type strictness:**
- Python 3.12+, type hints everywhere. Target: pyright strict with zero errors.
- No `Any` unless wrapping an untyped third-party library — isolate behind a typed facade.
- No bare `dict` or `list` crossing function boundaries — use `TypedDict`, `dataclass`, or `BaseModel`.
- Prefer `X | None` over `Optional[X]`.
- Domain IDs use `NewType` for type safety:
```python
from typing import NewType
ProjectId = NewType("ProjectId", str)
AgentId = NewType("AgentId", str)
```

**Data validation:**
- Pydantic v2 at every external boundary (HTTP requests, DB reads, config files, env vars).
- Internal domain objects use `dataclass` or plain typed classes — not Pydantic.
- Never mutate a Pydantic model after construction. Use `model_copy(update=...)`.

**Error handling:**
```python
# Define once in hive/errors.py, reuse everywhere
class HiveError(Exception): ...
class NotFoundError(HiveError): ...
class AuthorizationError(HiveError): ...
class ConfigError(HiveError): ...
class ProviderError(HiveError): ...

# Raise typed exceptions — never return None to signal failure
def get_project(project_id: str) -> Project:
    project = await db.query("projects", id=project_id)
    if project is None:
        raise NotFoundError(f"Project {project_id} not found")
    return project
```

**Async:**
- async/await preferred, no threading
- structlog for structured logging (no bare `print` or `logging.info` with format strings)

### TypeScript (web/)
- Next.js 14+ App Router, TypeScript `"strict": true` with zero errors
- No `any` — use `unknown` when type is truly unknown, then narrow before use
- No `as` type assertions except against generated API types (add comment explaining why)
- shadcn/ui for base components (don't reinvent)
- ECharts for charts (trend, distribution)
- All API calls via `lib/api.ts`, unified fetch + error handling
- API types imported from `packages/shared/`, never manually defined
- Server state via TanStack Query, never duplicate in `useState`

### Testing

**Backend:**
- Write tests first, one test file per source file
  `server/hive/agent/runtime.py` → `server/tests/test_agent/test_runtime.py`
- Mock external dependencies (LLM API, Feishu API, DB) — no real network calls
- No mocking of code you own — only mock external I/O
- Use `pytest.mark.parametrize` instead of copy-pasting test functions
- Isolation tests are critical: verify cross-project/cross-group queries blocked by ScopedDB

**Bug fix workflow:**
```
1. Write a test that reproduces the bug → confirm it fails
2. Commit the test → "test: reproduce #<issue>"
3. Fix the bug
4. Confirm the test now passes
5. Commit the fix → "fix: xxx, closes #<issue>"
```
Never fix a bug without a regression test.

**Frontend:**
- vitest for key components (not mandatory full coverage in MVP)
- Test behavior, not implementation — don't assert on internal state

### Git
- Commit format: `feat(agent): add unified runtime` / `fix(web): project list loading`
- Scopes: `agent` / `gateway` / `pool` / `db` / `security` / `web` / `shared`
- One commit per feature, no monolithic commits
- Never commit `.env` or `server/projects/*/MEMORY.md` (runtime-generated data)

### Cross-Stack Conventions
- **Dates:** Backend stores and transmits UTC ISO 8601 strings. Frontend converts to local time only at the display layer.
- **IDs:** Backend uses string IDs. Frontend treats all IDs as `string`.
- **Auth:** Use `HttpOnly` cookies for Dashboard auth. Never store tokens in `localStorage`.

---

## Banned Patterns & Footguns

```python
# ── Python ─────────────────────────────────────────────────────

except Exception: pass
# BANNED: silent swallow — bug disappears, root cause never found

except Exception as e: return None
# BANNED: failure masquerades as a valid empty value

def handler(**kwargs): ...
# BANNED: untyped variadic — pyright cannot check callers

return {"id": 1, "name": "Alice"}
# BANNED: bare dict instead of typed model — schema drift undetectable

_cache = {}  # module-level mutable
# BANNED: mutable global state — breaks under test parallelism

def get_data(as_dict: bool = False) -> User | dict: ...
# BANNED: polymorphic return type — callers must branch, type checker weakened
```

```typescript
// ── TypeScript ────────────────────────────────────────────────

const handler = (data: any) => { ... }
// BANNED: any parameter — disables type checking downstream

fetch('/api/').then(r => r.json())
// BANNED: raw fetch in component — no error handling, no type safety

const [data, setData] = useState(null)  // storing server data
// BANNED: server state in useState — use TanStack Query

localStorage.setItem('token', jwt)
// BANNED: token in localStorage — readable by any XSS script
```

---

## Workflow

### Use Plan Mode for non-trivial tasks
Any feature touching 3+ files → `EnterPlanMode` → explore → design → get approval → implement.

### Pre-generation checklist
Before outputting any code, verify:

**Backend:**
- [ ] All parameters and return types explicitly annotated
- [ ] No bare `dict` / `list` / `Any` crossing function boundaries
- [ ] New exceptions inherit from `HiveError`
- [ ] No silent exception swallowing
- [ ] Domain logic has unit test coverage
- [ ] ScopedDB is used for all DB operations

**Frontend:**
- [ ] No implicit `any`; TypeScript strict passes
- [ ] No raw `fetch` inside components
- [ ] Loading, error, and empty states all rendered
- [ ] No business logic in presentational components

**Both:**
- [ ] Commit message follows Conventional Commits format
- [ ] No `TODO` without context (describe what and why)
- [ ] No `console.log` / `print()` debug statements
- [ ] No commented-out code
- [ ] No `# noqa` / `# type: ignore` / `// @ts-ignore` to bypass checks — fix the root cause

---

## Naming Convention
- Hive = The platform (Platform Gateway)
- Queen = Super Agent (Phase 2, platform-level monitoring)
- Keeper = PM Agent (one per project, manages everything)
- Scout = Group assistant (has its own role, memory, skills; created by Keeper)
- Forager = Pipeline service (7×24 automated data processing)
- Skill = Stateless capability unit

## Development Order
Follow `internal-docs/dev-plan.md` Section 21 (Week by Week plan) strictly.
Currently at Week 5. Report completion of each file for review.

## LESSONS.md — Institutional Memory
Maintain `LESSONS.md` at repo root. When you encounter a non-obvious problem
and confirm the fix, add a one-liner under the appropriate category.
- **Do add**: environment quirks, library gotchas, patterns that failed → what worked
- **Don't add**: obvious things, speculative fixes, session-specific notes
- **Format**: `- **<keyword>**: <problem> → <solution>` (one line, grep-friendly)
- Read this file at the start of every task to avoid repeating past mistakes.

## When You Are Unsure
**Verify in code. Do not guess.** If you cannot verify a claim by reading actual source, say so.

Stop and ask before proceeding when uncertain about:
1. **Scope** — "Should this handle the case where X?"
2. **Ownership** — "Is this Core, Plugin, or Skill logic?"
3. **API contract impact** — "Does this change require updating `packages/shared/`?"
4. **Error behavior** — "Exception, error response, or silent fallback?"
5. **Commit boundary** — "Should this be one commit or split into test + implementation?"
