# Plugin Module

## What This Directory Is
Plugins extend Keeper's business capabilities. They have lifecycle, can register hooks, can hold state.
Plugins are business-specific — Core knows nothing about plugin internals.

## Key Files
- `base.py` — EvolutionPlugin / DeploymentPlugin / NotificationPlugin ABCs
- `evolution/sentiment.py` — Sentiment monitoring evolution logic (business code, MAY use domain terms)
- `deployment/docker.py` — Docker deployment implementation
- `notification/feishu.py` — Feishu notification implementation

## Red Lines
- Plugin ABCs in base.py belong to Core layer (scenario-agnostic).
- Plugin implementations (e.g., sentiment.py) belong to business layer and MAY contain domain terms.
- Plugins MUST NOT operate DB directly. Use Keeper's ScopedDB or ChangeApplier.
