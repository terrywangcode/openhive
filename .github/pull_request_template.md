## What

Describe the change clearly and concretely.

## Why

Explain why this change is needed.

## Validation

- [ ] `make lint`
- [ ] `make test`
- [ ] `cd web && npm test`
- [ ] `cd web && npm run build`
- [ ] Other relevant checks:

## Notes

- Branch source:
  - [ ] `main`
  - [ ] `release/v0.1`
- Change type:
  - [ ] `feat`
  - [ ] `fix`
  - [ ] `hotfix`
  - [ ] `chore`
  - [ ] `docs`
  - [ ] `refactor`
  - [ ] `test`
- Release handling:
  - [ ] release-only
  - [ ] needs-forward-port
  - [ ] needs-backport
  - [ ] n/a

## Kubernetes scope check

Complete this section only if this PR changes Kubernetes deployment, runtime, or packaging behavior.

- Focus outcome improved:
  - [ ] official template usability
  - [ ] internal dogfooding quality
  - [ ] trust and governance foundations
  - [ ] first-run deployment credibility
  - [ ] design-partner adoption
- Real blocked scenario:
- Control-plane value added beyond infrastructure surface area:
- Local preview impact:
- Runtime-critical, or packaging/polish:

## Checklist

- [ ] PR title follows `<type>: <summary>`
- [ ] Scope is limited to one clear purpose
- [ ] Shared API changes keep server, web, and `packages/shared/` in sync
- [ ] Regression coverage added when practical
- [ ] If this is K8s-related, it does not turn OpenHive into a thin cloud launcher
- [ ] If this is K8s-related, it does not push K8s-specific complexity into core runtime layers
- [ ] If this is K8s-related, it does not make the local preview path worse
- [ ] If this is K8s-related, it stays on the real runtime path rather than premature packaging polish
