# OpenHive Structural Spec Prompts

This file provides copy-paste prompts for turning rough OpenHive requirements
into structured implementation specs, issue drafts, and incremental work plans.

If you are using Codex in this repository, prefer the repo-local workflow file:

- `codex-skills/openhive-structural-spec/SKILL.md`

Note: this is a checked-in repo workflow file, not a current Codex CLI
`$openhive-structural-spec` shortcut. Open the file directly and ask Codex to
follow it.

## Quick Prompts

### Turn rough requirements into a full structural spec

```text
Open codex-skills/openhive-structural-spec/SKILL.md and use it.
Turn the following rough requirements into an OpenHive structural spec.
Classify the work into initiative, epic, story, enabler, bug, spike, and task
where appropriate. Include acceptance criteria, validation plan, definition of
done, proof levels, risks, and recommended delivery order.
```

### Turn backlog notes into an incremental spec

```text
Open codex-skills/openhive-structural-spec/SKILL.md and use it.
Read the existing backlog notes, reconcile them against current code, tests,
docs, git state, and local protocol files, then produce only the incremental
remaining worklist. Do not reopen items already done, duplicate, or
superseded.
```

### Convert a rough bug report into an issue-ready spec

```text
Open codex-skills/openhive-structural-spec/SKILL.md and use it.
Turn this rough bug report into an OpenHive-ready issue spec. Separate expected
vs actual behavior, likely root cause, regression-test need, acceptance
criteria, proof level, and the smallest validation path that would prove the
fix.
```

### Break a broad initiative into epics and delivery slices

```text
Open codex-skills/openhive-structural-spec/SKILL.md and use it.
Break this initiative into the smallest credible OpenHive epics, then split
each epic into stories, enablers, bugs, spikes, and concrete tasks. Identify
which slices are parallel-safe only if they have disjoint write scopes, and
which slices must stay serial.
```

### Build an OH-Codex-Protocol execution package

```text
Open codex-skills/openhive-structural-spec/SKILL.md and use it.
Shape this work into an OH-Codex-Protocol-compatible execution package. Include
the current truth, remaining gaps, proof requirements, lane boundaries, stop
conditions, and the next exact actions without replanning completed work.
```

### Write acceptance criteria and proof taxonomy only

```text
Open codex-skills/openhive-structural-spec/SKILL.md and use it.
Do not redesign the whole feature. Only write OpenHive-grade acceptance
criteria, definition of done, validation plan, and proof caveats. Separate
source-only, tested, live-proven, and blocked-by-environment outcomes.
```

### Create a maintainer-ready GitHub issue draft

```text
Open codex-skills/openhive-structural-spec/SKILL.md and use it.
Turn this requirement into a maintainer-ready GitHub issue draft with title,
problem, why it matters now, narrow scope, non-goals, acceptance criteria,
validation target, and proof caveats. Reuse existing backlog terminology when
possible.
```

## When To Use It

Use this workflow when you want requirement shaping that is:

- grounded in `AGENTS.md`, `LESSONS.md`, and current repo truth
- explicit about OpenHive proof levels and environment-gated work
- careful about backlog reconciliation and issue de-duplication
- aligned with `OH-Codex-Protocol` for long-running or resumable work
- structured enough to hand directly to implementation or issue tracking
