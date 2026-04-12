# OpenHive Hotfix SOP

This SOP covers the common case where you are already developing on a feature
branch and a shipped `0.9.x` preview bug must be fixed immediately.

Use this together with:

- [`docs/contribution-workflow.md`](contribution-workflow.md) for branch naming and PR conventions
- [`docs/release-workflow.md`](release-workflow.md) for release-branch policy and patch rules

## Scenario

You are currently working on a normal development branch such as:

```bash
git branch --show-current
# feat/some-feature
```

Then a bug is reported in the shipped `0.9.x` preview release.

The rule is:

- do not fix it on your in-progress feature branch
- do not merge `release/0.9-preview` back into `main`
- fix it on the release line first
- forward-port the fix back to `main`

## Recommended flow: use a separate worktree

This is the safest option because it does not disturb your current development
state.

### 1. Check your current branch and local changes

```bash
git status
git branch --show-current
```

Do not clean up or move your current work unless you actually need to.

### 2. Fetch the latest remote state

```bash
git fetch origin
```

### 3. Create a dedicated hotfix worktree from `origin/release/0.9-preview`

```bash
git worktree add ../openhive-hotfix-0.9.1-preview -b hotfix/0.9.1-preview-login-timeout origin/release/0.9-preview
```

Adjust both of these for the real fix:

- directory name: `../openhive-hotfix-0.9.1-preview`
- branch name: `hotfix/0.9.1-preview-login-timeout`

### 4. Move into the hotfix worktree

```bash
cd ../openhive-hotfix-0.9.1-preview
git status
git branch --show-current
```

Expected branch:

```bash
hotfix/0.9.1-preview-login-timeout
```

### 5. Reproduce the bug and make the smallest safe fix

Prefer:

- a regression test when practical
- the narrowest possible code change
- no unrelated cleanup, refactor, or new feature work

Example backend checks:

```bash
cd server
uv run ruff check hive/ tests/
uv run pytest tests/ -v --tb=short -m "not integration"
```

Example frontend checks:

```bash
cd web
npm test
npm run build
```

Use the smallest validation set that matches the changed area.

### 6. Commit the hotfix

```bash
git add .
git commit -m "hotfix: fix preview login timeout"
```

### 7. Push the hotfix branch

```bash
git push -u origin hotfix/0.9.1-preview-login-timeout
```

### 8. Open a PR to `release/0.9-preview`

Use:

- source branch: `hotfix/0.9.1-preview-login-timeout`
- target branch: `release/0.9-preview`

Suggested PR title:

```text
hotfix: fix preview login timeout
```

In the PR notes, make it obvious that the fix still needs a forward-port to
`main`.

### 9. After merge, tag the patch release

Once the PR is merged:

```bash
git checkout release/0.9-preview
git pull origin release/0.9-preview
git tag -a 0.9.1-preview -m "Release 0.9.1-preview"
git push origin 0.9.1-preview
```

Then publish the GitHub release for `0.9.1-preview`.

### 10. Forward-port the fix to `main`

Do not merge the full release branch into `main`.

Instead:

```bash
git checkout main
git pull origin main
git cherry-pick -x <hotfix_commit_sha>
```

Example:

```bash
git cherry-pick -x abc1234
```

The `-x` flag records the source commit for traceability.

### 11. Push the forward-port

If your team allows direct pushes to `main`:

```bash
git push origin main
```

If you want a normal review flow instead:

```bash
git checkout -b fix/forward-port-0.9.1-preview-login-timeout
git push -u origin fix/forward-port-0.9.1-preview-login-timeout
```

Suggested PR title:

```text
fix: forward-port 0.9.1-preview login timeout hotfix
```

### 12. Return to your original development branch

Go back to your original repo directory and continue normal work:

```bash
cd ../openhive
git status
git branch --show-current
```

Your feature branch should still be intact.

## Fallback flow: no worktree

Only use this if you do not want a separate worktree.

If your current branch has uncommitted work, stash it first:

```bash
git status
git stash push -u -m "wip before preview hotfix"
```

Then run:

```bash
git fetch origin
git checkout -b hotfix/0.9.1-preview-login-timeout origin/release/0.9-preview
```

Fix, test, commit, and push:

```bash
git add .
git commit -m "hotfix: fix preview login timeout"
git push -u origin hotfix/0.9.1-preview-login-timeout
```

After the release work is done, return to your original branch:

```bash
git checkout feat/some-feature
git stash list
git stash pop
```

The worktree flow is still preferred because it keeps release work isolated.

## If `cherry-pick` to `main` conflicts

Check the conflict:

```bash
git status
```

Resolve files, then continue:

```bash
git add <resolved_files>
git cherry-pick --continue
```

If the release-branch patch does not fit the `main` code anymore:

```bash
git cherry-pick --abort
```

Then create a normal fix branch from `main` and re-implement the same fix in a
way that matches current `main` architecture.

## Minimal command cheat sheet

```bash
# 1) cut hotfix from release line
git fetch origin
git checkout -b hotfix/0.9.1-preview-xxx origin/release/0.9-preview

# 2) fix, validate, commit, push
git add .
git commit -m "hotfix: fix preview xxx"
git push -u origin hotfix/0.9.1-preview-xxx

# 3) after merge, tag the patch release
git checkout release/0.9-preview
git pull origin release/0.9-preview
git tag -a 0.9.1-preview -m "Release 0.9.1-preview"
git push origin 0.9.1-preview

# 4) forward-port the fix to main
git checkout main
git pull origin main
git cherry-pick -x <hotfix_commit_sha>
git push origin main
```
