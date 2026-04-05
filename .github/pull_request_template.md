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

## Checklist

- [ ] PR title follows `<type>: <summary>`
- [ ] Scope is limited to one clear purpose
- [ ] Shared API changes keep server, web, and `packages/shared/` in sync
- [ ] Regression coverage added when practical
