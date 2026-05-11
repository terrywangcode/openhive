# OpenHive Pre-Public Repository Checklist

Use this checklist immediately before changing the GitHub repository from
private to public.

The goal is not to make OpenHive production-GA. The goal is to make the public
preview honest, safe to inspect, and easy for a new contributor to clone and
run.

## Required Gates

- [ ] Confirm the public commit is the intended commit:
  - `git status -sb`
  - `git log --oneline -n 5`
  - GitHub Actions is green for the same commit that will become public
- [ ] Run a full-history secret scan:
  - `gitleaks detect --source . --no-git=false`
  - or an equivalent full-history scanner such as TruffleHog
- [ ] Rotate any credential that appears in Git history, Actions logs,
  artifacts, screenshots, or copied support output.
- [ ] Inspect recent GitHub Actions logs and unexpired artifacts, especially
  failed Playwright reports.
- [ ] Confirm `SECURITY.md`, `CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`,
  `LICENSE`, issue templates, and the PR template are present.
- [ ] Confirm the README and getting-started clone URLs point at the real
  repository owner.
- [ ] Run the repo validation path:
  - `python3 scripts/validate.py quick`
  - for release announcements, also run the release profile described in
    `docs/preview-release-checklist.md`
- [ ] Re-run public-context validation:
  - `python3 scripts/update_public_surfaces.py scan`
  - `python3 scripts/validate_public_context.py`

## GitHub Settings To Apply After The Visibility Flip

Some repository security settings may be unavailable or uninspectable while the
repository is private on a free personal account. Apply these immediately after
the public flip if they are not already configured.

- Enable or confirm secret scanning alerts for the public repository.
- Enable private vulnerability reporting if available.
- Enable Dependabot alerts and keep weekly dependency updates.
- Protect `main` with required pull requests.
- Require the CI checks from `.github/workflows/ci.yml` before merge.
- Disable force pushes and branch deletion on `main`.
- Decide whether GitHub Discussions should be enabled for public Q&A.
- Keep wiki disabled unless there is a maintainer-owned plan for it.

## Non-Blocking Preview Items

These should stay documented, but they do not block a public preview:

- fully hardened sandbox operator workflow
- provider-neutral sandbox execution beyond the current documented paths
- production-grade Kubernetes orchestration
- multi-IM support beyond current baseline integrations
- 1.0 GA readiness gates

## Evidence Log

When the checklist is run, record the result in the release or launch issue:

```text
Commit:
Validation:
Secret scan:
Actions artifact audit:
GitHub settings:
Known deferred preview limitations:
```
