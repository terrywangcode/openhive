# Browser Execution Model Spike

This design note closes `OH-BGAP-02`.

It answers one question:

- what is the smallest truthful browser architecture OpenHive can add without
  pretending that the current local HTML reader is already a browser

## Current Truth

- Scout and Keeper already have benchmarked local HTML inspection through the
  builtin `document-reader-html` skill.
- That skill is read-only and stateless. It extracts local file content through
  `server/skills/_shared/document_readers.py`.
- Scout and Keeper do not currently expose a browser session, navigation,
  interaction, cookie, or page-wait surface in `server/hive/agent/tools/`.
- The current sandbox-backed path is for governed dev tasks and artifact
  workflows, not for stateful page interaction during a Keeper or Scout turn.

Files inspected for this spike:

- `server/skills/handlers/document-reader-html/SKILL.md`
- `server/skills/_shared/document_readers.py`
- `server/hive/agent/tools/registry.py`
- `server/hive/agent/tools/keeper_tools.py`
- `scripts/evals/materialize_runtime_builtin_skills.py`

## Why The Existing HTML Skill Is Not Enough

The builtin HTML reader proves one truthful surface:

- read a local `.html` file and summarize its visible structure

It does not prove browser behavior such as:

- navigation across pages
- waiting for dynamic state changes
- interacting with forms, buttons, or dialogs
- preserving session state across multiple page actions
- capturing the browser-visible DOM after script execution

Calling that skill "browser automation" would overclaim product truth.

## Decision

The browser MVP should be a governed first-class tool surface backed by a
browser runtime, not a stateless skill subprocess.

Reasoning:

- browser sessions are stateful across turns
- selectors, cookies, screenshots, and navigation history need lifecycle
  control that the current skill contract does not provide
- audit, cleanup, and credential rules belong in runtime governance, not in an
  arbitrary skill script
- the same contract should be reusable by both Keeper and Scout once policy
  allows it

## Preferred Execution Boundary

Use a sandbox-backed browser runtime with explicit session handles.

Recommended shape:

1. `server/hive/agent/tools/` exposes the browser tool contract
2. a sandbox/browser runtime owns the actual browser process
3. Scout and Keeper only receive typed browser results, never direct browser
   process access
4. the runtime enforces origin allowlists, session TTLs, and action auditing

Why sandbox-backed first:

- it keeps browser execution outside the long-running gateway process
- it matches OpenHive's existing pattern for governed side-effectful execution
- it gives a clear place to contain downloads, cookies, and cleanup
- it avoids forcing browser binaries into the stateless skill model

## MVP Tool Contract

The smallest useful contract is a session-oriented tool family:

### `browser_open_session`

Input:

- `start_url` or `fixture_id`
- `allowed_origins`
- `headless` fixed to `true` for the MVP

Output:

- `session_id`
- `current_url`
- `page_title`
- `origin`

### `browser_navigate`

Input:

- `session_id`
- `url`

Output:

- `current_url`
- `page_title`
- `navigation_status`

### `browser_extract`

Input:

- `session_id`
- `mode`: `visible_text`, `links`, `forms`, or `dom_snapshot`
- optional `selector`
- optional `max_items`

Output:

- `current_url`
- `page_title`
- typed extraction payload for the selected mode

### `browser_interact`

Input:

- `session_id`
- `action`: `click`, `fill`, `select`, or `press`
- `selector`
- optional `value`

Output:

- `current_url`
- `page_title`
- `interaction_status`
- optional `result_summary`

### `browser_close_session`

Input:

- `session_id`

Output:

- `closed: true`

Screenshot support is useful, but it can stay out of the first benchmarked MVP
if structured extraction already proves truthful interaction.

## Governance Rules

- Browser tools are opt-in by agent role. Do not expose them through the
  default Keeper or Scout surface until policy is explicit.
- Every action must emit an audit record with session id, action name, target
  origin, and redacted selector metadata where needed.
- Credential injection must flow through existing gateway-controlled secret
  mediation. The browser runtime must not receive raw provider secrets by
  default.
- Session teardown must happen on explicit close, on turn failure, and on TTL
  expiry.
- Downloads, file uploads, and clipboard access are out of scope for the MVP.

## Deterministic Benchmark Proof Path

The first benchmark proof should use deterministic local pages, not arbitrary
internet sites.

Recommended proof lane:

- seed one local multi-page fixture app under `.artifacts/` or a benchmark
  fixture directory
- serve it through a repo-native local HTTP fixture host
- benchmark navigation, extraction, and one bounded interaction path
- keep the claim scoped to local browser automation until broader policy
  approval exists

This creates a truthful distinction:

- local HTML reader: reads a static file
- browser MVP: drives a real browser session across pages

## Implementation Map

- tools: new browser tools under `server/hive/agent/tools/`
- runtime: new browser runtime support under `server/hive/` or the sandbox
  backend
- policy: role and capability gating in runtime policy and tool registration
- evals: add browser fixtures and a benchmark slice only after the tool is real

## Explicitly Out Of Scope

- unrestricted internet browsing
- remote site automation without an origin policy
- background tabs or multi-window flows
- browser downloads and uploads
- using the current HTML reader as benchmark proof for this ticket

## Exit Decision

- Approve a sandbox-backed governed browser MVP.
- Defer benchmark authoring until the runtime surface exists.
- Keep `OH-BGAP-03` blocked on the runtime/tool implementation, not on more
  browser ideation.
