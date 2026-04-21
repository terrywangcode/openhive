# Skills Engine Module

## What This Directory Is
Skill execution engine (shared layer). Loads SKILL.md metadata and runs skill scripts.

## Key Files
- `registry.py` — SkillRegistry: load SKILL.md + execute scripts
- `pipeline.py` — SkillPipeline: serial execution engine

## Red Lines
- Skills are executed as subprocesses via stdin/stdout. Never import skill scripts directly.
- SkillRegistry is shared by both Scout (group skills) and Pipeline (pipeline skills).
