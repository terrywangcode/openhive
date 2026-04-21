# Plugin Module

## What This Directory Is
Plugins extend Keeper's business capabilities. They have lifecycle, can register hooks, and can hold state.
Plugins are business-specific — Core knows nothing about plugin internals.

## Key Files
- `base.py` — EvolutionPlugin / DeploymentPlugin / NotificationPlugin ABCs
- `deployment/docker.py` — Docker deployment implementation
- `notification/feishu.py` — Feishu notification implementation
- `evolution/factory.py` — project-scoped evolution plugin selection boundary

## Red Lines
- Plugin ABCs in base.py belong to Core layer (scenario-agnostic).
- Concrete business plugin implementations belong outside generic core/runtime packages.
- The public repo must not reintroduce built-in vertical-specific plugin implementations.
- Plugins MUST NOT operate DB directly. Use Keeper's ScopedDB or ChangeApplier.
