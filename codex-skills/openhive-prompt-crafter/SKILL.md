---
name: openhive-prompt-crafter
description: "Craft copy-paste prompts for Codex grounded in OpenHive repo-local skills, issue drafts, structural specs, and protocol files. Use when the user says things like 'refer to codex-skills/.../SKILL.md create prompt to have codex work on this task', 'based on this skill write a prompt for Codex', or 'make a prompt so Codex can execute this workstream autonomously', especially when the prompt should make Codex choose the next reachable slice intelligently and repeat an implement-validate-commit-close loop until blocked or the workstream is done."
---

# OpenHive Prompt Crafter

Use this skill when the user does not want direct implementation yet. Instead,
they want a strong prompt that a later Codex run can execute.

This skill is for prompt crafting, not normal issue shaping and not code
implementation.

## When To Use

Use for requests like:

- "refer to `codex-skills/.../SKILL.md` create prompt to have codex work on this task"
- "refer to `codex-skills/.../SKILL.md` and create a prompt"
- "based on this skill, write a copy-paste prompt for Codex"
- "write a copy-paste prompt for Codex to work on this task"
- "make Codex proceed autonomously"
- "make Codex keep implementing until blocked"
- "turn this issue/spec/skill into an execution prompt"

Do not use when the user wants you to directly implement the work right now.

## Read Order

Before writing the prompt, read in this order:

1. `AGENTS.md`
2. `LESSONS.md`
3. nearest scoped `AGENTS.md` for the area implied by the task
4. the target repo-local skill file the user named
5. the smallest additional source-of-truth docs needed for the task

Typical supporting docs:

- `docs/ARCHITECTURE.md`
- `docs/runtime-contracts.md`
- `docs/current-status.md`
- `docs/ISSUE-DRAFTS.md`
- one specific `docs/issue-drafts/*.md` or `.artifacts/*.md` file if the task
  belongs to an active workstream

## Goal

Produce a prompt that makes a future Codex run:

- start from the right source-of-truth files
- preserve OpenHive architecture rules
- choose the next reachable task without asking routine questions
- implement narrow slices instead of broad rewrites
- validate each slice before moving on
- commit completed slices
- continue the loop until blocked or the reachable backlog is done

## Prompt Construction Rules

### 1. Ground the prompt in repo truth

Do not write a generic "be autonomous" prompt from first principles.

Instead, explicitly anchor the prompt to:

- the target `codex-skills/.../SKILL.md`
- the relevant issue draft, spec, or protocol file
- the core repo architecture and validation docs

### 2. Encode autonomy without removing judgment

The prompt should tell Codex:

- do not ask routine design questions
- make conservative repo-aligned choices
- request harness escalation directly when needed
- only stop when truly blocked
- if one slice is blocked, move to the next reachable slice

Do not tell Codex to ignore architecture, tests, or safety boundaries.

### 3. Prefer a loop, not a one-shot instruction

For implementation workstreams, the prompt should usually include a repeated
loop:

1. pick next reachable slice
2. inspect code and tests
3. implement the smallest complete change
4. validate
5. commit
6. close or log the slice
7. continue

### 4. Reuse existing repo governance

When the task is about runtime evolution, skills, review, or approval, the
prompt should bias Codex toward:

- existing governance and proposal/apply paths
- existing validation profiles
- existing `.artifacts/` protocol files
- existing docs terminology

Do not encourage Codex to invent a parallel workflow when a repo-local one
already exists.

### 5. Make the stop condition explicit

Always tell Codex when to stop. Use one of:

- "until blocked or all reachable slices are done"
- "until the specified issue is closed"
- "until the workstream reaches a natural proof boundary"

## Output Shape

Default output is:

- one short intro sentence
- one copy-paste prompt in a fenced code block

Prefer a prompt with these sections when the task is implementation-oriented:

- mission
- source of truth
- files to read
- architecture constraints
- work selection policy
- implement-validate-commit-close loop
- validation discipline
- issue/ledger closing behavior
- stop conditions

## Workstream-Specific Guidance

### If the source is a repo-local skill

Extract:

- what kind of tasks the skill covers
- required read order
- repo-specific invariants
- preferred validation path
- any review or issue-shaping workflow encoded by that skill

Then convert those into imperative instructions for the future Codex run.

When the user's phrasing is loose or ungrammatical, preserve the intent rather
than correcting the wording literally. For example, all of these should map to
the same behavior:

- "refer to `codex-skills/x/SKILL.md` create prompt to have codex work on this task"
- "use this skill and make a prompt for codex"
- "read this skill and tell codex to do the task"
- "make a prompt from this repo skill"

### If the source is an issue draft or structural spec

Extract:

- dependency order
- acceptance criteria
- narrow slices
- proof level expectations
- docs or validation updates required

Then make Codex walk those slices in dependency order.

### If the user asks for "strong autonomy"

Add all of these:

- do not stop after the first successful task
- commit each completed slice immediately
- keep a concise `.artifacts/` progress ledger when no real issue exists
- move to the next reachable slice automatically

## Templates

For a reusable skeleton, read `references/prompt-template.md`.

Use the template when the request is broad or when the prompt needs a repeated
execution loop.

## Output Rules

- Keep the surrounding explanation short.
- The prompt itself should be explicit and operational.
- Use repo paths, not vague references.
- Do not claim missing files exist; only reference files you actually checked.
- If the user asked for a stronger variant, increase autonomy and loop
  persistence rather than adding generic verbosity.
- Prefer wording in the final prompt that sounds natural when copied directly
  into a fresh Codex run, even if the original user request was terse.
