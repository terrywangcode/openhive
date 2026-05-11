# Contributing to OpenHive

Thanks for contributing to OpenHive.

## Before you start

- Read `AGENTS.md` for repo-wide rules and architecture constraints
- Check `LESSONS.md` for environment and testing pitfalls
- Read the nearest scoped `AGENTS.md` before editing code in a subdirectory

## Development basics

- Backend work: run commands from `server/`
- Frontend work: run commands from `web/`
- Shared API contract changes must keep `packages/shared/`, server, and web in sync
- Repo-facing text must be English

Common commands:

```bash
make test
make lint
cd web && npm test
cd web && npm run build
```

## Bug fixes

- Add a regression test when practical
- Keep fixes as small as possible
- Avoid mixing bug fixes with broad refactors

## Release maintenance

OpenHive uses a maintenance-branch workflow for shipped versions.

- `main` is for the next version
- `release/v0.1` is for `v0.1.x` patches
- forward-port fixes with `git cherry-pick -x`
- do not merge `main` back into the release branch

See [`docs/release-workflow.md`](docs/release-workflow.md) for the full patch,
hotfix, backport, and forward-port process.

## Branches, PRs, and commits

OpenHive uses short-lived topic branches and simple typed PR/commit titles.

- do not develop directly on `main`
- start normal work from `main`
- start shipped-version fixes from `release/v0.1`
- use `feat:`, `fix:`, `hotfix:`, `chore:`, `docs:`, `refactor:`, or `test:` in PR and commit titles

See [`docs/contribution-workflow.md`](docs/contribution-workflow.md) for the full
branch naming, PR title, and commit message conventions.

## Documentation

Useful docs:

- setup: [`docs/getting-started.md`](docs/getting-started.md)
- operations: [`docs/operations.md`](docs/operations.md)
- maintainer workflow: [`docs/maintainer-workflow.md`](docs/maintainer-workflow.md)
- triage labels: [`docs/triage-labels.md`](docs/triage-labels.md)
- layout: [`docs/project-layout.md`](docs/project-layout.md)
- contributor workflow: [`docs/contribution-workflow.md`](docs/contribution-workflow.md)
- hotfix SOP: [`docs/hotfix-sop.md`](docs/hotfix-sop.md)
- preview release scope: [`docs/preview-release-checklist.md`](docs/preview-release-checklist.md)
- release branches and hotfixes: [`docs/release-workflow.md`](docs/release-workflow.md)

## Security Reports

Do not open a public issue for a suspected vulnerability. Follow
[`SECURITY.md`](SECURITY.md) so maintainers can triage credential, sandbox,
scope-isolation, or auth issues privately before details are published.
