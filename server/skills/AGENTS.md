# Skill Library

## What This Directory Is
Skill scripts. Each skill is an independent Python script communicating via stdin/stdout.

## Directory Layout
Each skill is a directory:
```
skill-name/
├── SKILL.md        # Metadata + usage instructions (YAML frontmatter)
└── scripts/
    └── run.py      # Entry script
```

## Execution Protocol
- stdin: JSON input `{"message": "...", "context": {...}, "config": {...}, "stage_results": {}}`
- stdout: JSON output `{"result": "...", "error": null}`
- Exit code: 0 = success, non-zero = failure

## Red Lines
- Skill scripts MUST be **stateless**. No global variables, no file writes, no DB connections.
- Skill scripts NEVER hold credentials directly. Use KEEPER_PROXY_URL env var when needed.
- Every skill MUST have a SKILL.md (with name, version, description, config_schema).
- Skills under core/ (pre-processor, router, post-processor) cannot be uninstalled.
