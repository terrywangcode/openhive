# Database Module

## What This Directory Is
Database layer. SQLAlchemy ORM + ScopedDB + Alembic migrations.

## Key Files
- `models.py` — SQLAlchemy ORM models for all tables
- `scoped.py` — ScopedDB: enforced scope filtering (project_id / group_id)
- `queries.py` — Common query functions
- `migrations/` — Alembic migration scripts

## Red Lines
- **ALL DB operations MUST go through ScopedDB.** No raw queries bypassing scope filters.
- ScopedDB allows unfiltered reads for `__platform__` scope (Queen), but read-only.
- Table schemas MUST NOT contain business-specific enum values (feedback_type/severity are VARCHAR, not constrained).
- Every schema change MUST create an Alembic migration. Never modify production DB manually.

## Table List
projects / agents / groups / scout_tasks / feedback_queue /
agent_changes / agent_metrics / platform_authorized_users / invite_codes
